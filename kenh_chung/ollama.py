"""Ollama: bật `ollama serve` khi cần, tắt khi xong; gọi /api/generate (có JSON mode).

Test không cần Ollama: đặt KENH_LLM_GIA=1. Khi đó `ollama(cfg)` không bật gì và `sinh*` trả về
phản hồi giả: lần lượt từ hàng đợi `dat_phan_hoi_gia([...])`, hoặc biến KENH_LLM_GIA_TRA (chuỗi/JSON),
hoặc mặc định {"gia": true} / "(văn bản giả)".
"""
from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import shutil
import subprocess
import time

import requests

log = logging.getLogger("kenh_chung.ollama")

_phan_hoi_gia: list = []


def che_do_gia() -> bool:
    return os.environ.get("KENH_LLM_GIA", "") not in ("", "0", "false")


def dat_phan_hoi_gia(ds) -> None:
    """Đặt hàng đợi phản hồi giả (mỗi phần tử: chuỗi, dict, hoặc hàm f(prompt)->chuỗi/dict). Hết thì dùng mặc định."""
    _phan_hoi_gia.clear()
    _phan_hoi_gia.extend(ds if isinstance(ds, (list, tuple)) else [ds])


def _gia(prompt: str, json_mode: bool):
    if _phan_hoi_gia:
        p = _phan_hoi_gia.pop(0)
        return p(prompt) if callable(p) else p
    e = os.environ.get("KENH_LLM_GIA_TRA")
    if e:
        return json.loads(e) if json_mode else e
    return {"gia": True} if json_mode else "(văn bản giả)"


def dang_chay(url: str) -> bool:
    try:
        return requests.get(f"{url}/api/tags", timeout=3).ok
    except requests.RequestException:
        return False


def _dam_bao_model(url: str, model: str) -> None:
    co = [m.get("name", "") for m in requests.get(f"{url}/api/tags", timeout=10).json().get("models", [])]
    if any(n == model or n == f"{model}:latest" for n in co):
        return
    log.info("Chưa có model %s, đang tải (lần đầu sẽ lâu)...", model)
    with requests.post(f"{url}/api/pull", json={"name": model}, stream=True, timeout=None) as r:
        r.raise_for_status()
        for _ in r.iter_lines():
            pass


@contextlib.contextmanager
def ollama(cfg: dict):
    """`with ollama(cfg) as url:` — trong khối này Ollama sẵn sàng; thoát khối thì tắt (nếu do mình bật
    và cfg["ollama"]["tu_bat_tat"])."""
    oc = cfg["ollama"]
    url = oc["url"].rstrip("/")
    if che_do_gia():
        yield url
        return
    tien_trinh = None
    if dang_chay(url):
        log.info("Ollama đã chạy sẵn, dùng luôn")
    else:
        if not shutil.which("ollama"):
            raise RuntimeError("Chưa cài Ollama. Xem HUONG_DAN.md (curl -fsSL https://ollama.com/install.sh | sh).")
        log.info("Bật Ollama")
        env = dict(os.environ, OLLAMA_KEEP_ALIVE="30m", OLLAMA_NUM_PARALLEL="1")
        tien_trinh = subprocess.Popen(["ollama", "serve"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(120):
            if dang_chay(url):
                break
            time.sleep(1)
        else:
            tien_trinh.terminate()
            raise RuntimeError("Ollama không khởi động được sau 120 giây")
    try:
        _dam_bao_model(url, oc["model"])
        yield url
    finally:
        if tien_trinh and oc.get("tu_bat_tat", True):
            log.info("Tắt Ollama để trả RAM")
            tien_trinh.terminate()
            try:
                tien_trinh.wait(30)
            except subprocess.TimeoutExpired:
                tien_trinh.kill()


def sinh(cfg: dict, prompt: str, he_thong: str | None = None, *, json_mode: bool = False,
         nhiet_do: float | None = None, toi_da_token: int | None = None, luoc_do: dict | None = None) -> str | dict:
    """Gọi /api/generate. `json_mode=True` thì trả về dict đã parse (ném ValueError nếu không phải JSON).
    Phải gọi trong `with ollama(cfg):`."""
    if che_do_gia():
        return _gia(prompt, json_mode)
    oc = cfg["ollama"]
    body = {"model": oc["model"], "prompt": prompt, "stream": False,
            "options": {"temperature": nhiet_do if nhiet_do is not None else oc.get("nhiet_do", 0.4),
                        "num_ctx": oc.get("so_ngu_canh", 8192)}}
    if toi_da_token:
        body["options"]["num_predict"] = toi_da_token
    if he_thong:
        body["system"] = he_thong
    if json_mode:
        body["format"] = luoc_do or "json"            # lược đồ JSON buộc mô hình trả đủ trường, đủ số phần tử
    for lan in range(3):
        try:
            r = requests.post(oc["url"].rstrip("/") + "/api/generate", json=body, timeout=oc.get("thoi_gian_cho_giay", 900))
            r.raise_for_status()
            break
        except (requests.ConnectionError, requests.HTTPError) as e:
            ma = getattr(getattr(e, "response", None), "status_code", 500) or 500
            if lan == 2 or ma < 500:
                raise
            # tiến trình mô hình bị hệ điều hành dừng (thiếu RAM): Ollama tự nạp lại ở lần gọi sau
            log.warning("Ollama lỗi (%s), thử lại sau %d giây", e, 10 * (lan + 1))
            time.sleep(10 * (lan + 1))
    txt = r.json().get("response", "")
    return parse_json(txt) if json_mode else txt


def parse_json(txt: str) -> dict:
    """Parse JSON từ phản hồi LLM (chịu được rào ```json ... ``` hoặc chữ thừa quanh JSON)."""
    t = txt.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    try:
        return json.loads(t)
    except ValueError:
        m = re.search(r"\{.*\}", t, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except ValueError:
                pass
    raise ValueError("Phản hồi không phải JSON: " + txt[:200])


def sinh_json(cfg: dict, prompt: str, he_thong: str | None = None, *, so_lan_thu: int = 3, **kw) -> dict:
    """Như `sinh(json_mode=True)` nhưng thử lại khi JSON hỏng."""
    loi = None
    for _ in range(so_lan_thu):
        try:
            return sinh(cfg, prompt, he_thong, json_mode=True, **kw)
        except ValueError as e:
            loi = e
    raise ValueError(f"LLM trả JSON hỏng {so_lan_thu} lần: {loi}")
