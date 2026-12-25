"""Ollama: bật `ollama serve` khi cần, tắt khi không kênh nào còn dùng; gọi /api/generate (có JSON mode).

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
from pathlib import Path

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


DON_VI = "kenh-ollama"            # Ollama do các kênh bật chạy thành một đơn vị systemd riêng, không thuộc việc nào


def _khoa_file(ten: str) -> int:
    from . import khoa
    return os.open(khoa.thu_muc() / f"ollama.{ten}.lock", os.O_RDWR | os.O_CREAT, 0o666)


def _co_systemd_run() -> bool:
    if not shutil.which("systemd-run"):
        return False
    kq = subprocess.run(["systemctl", "--user", "is-system-running"], capture_output=True, text=True)
    return kq.stdout.strip() in ("running", "degraded", "starting")


def _dau() -> Path:
    from . import khoa
    return khoa.thu_muc() / "ollama.cua_kenh"          # có file này = Ollama đang chạy là do các kênh bật


def _bat(url: str) -> None:
    """Bật `ollama serve` ngoài nhóm tiến trình của việc hiện tại (systemd-run), để việc này xong
    thì Ollama không chết theo khi kênh khác còn đang dùng."""
    env = {"OLLAMA_KEEP_ALIVE": "10m", "OLLAMA_NUM_PARALLEL": "1", "OLLAMA_MAX_LOADED_MODELS": "1"}
    tien_trinh = None
    chay_systemd = False
    if _co_systemd_run():
        subprocess.run(["systemctl", "--user", "reset-failed", DON_VI + ".service"], capture_output=True)
        kq = subprocess.run(["systemd-run", "--user", f"--unit={DON_VI}", "--collect", "-p", "KillMode=mixed",
                             *[f"--setenv={k}={v}" for k, v in env.items()], shutil.which("ollama"), "serve"],
                            capture_output=True, text=True, check=False)
        chay_systemd = kq.returncode == 0
        if chay_systemd:
            _dau().write_text("systemd")
        else:
            log.warning("systemd-run không bật được Ollama (%s), bật trực tiếp", (kq.stderr or "").strip()[:200])
    if not chay_systemd:
        tien_trinh = subprocess.Popen(["ollama", "serve"], env=dict(os.environ, **env),
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        _dau().write_text(str(tien_trinh.pid))
    for _ in range(120):
        if dang_chay(url):
            return
        time.sleep(1)
    raise RuntimeError("Ollama không khởi động được sau 120 giây")


def _tat() -> None:
    """Tắt Ollama do các kênh bật (theo file dấu); Ollama hệ thống thì không đụng."""
    dau = _dau()
    if not dau.exists():
        return
    log.info("Không kênh nào còn dùng Ollama: tắt để trả RAM")
    ghi = dau.read_text().strip()
    if ghi == "systemd":
        subprocess.run(["systemctl", "--user", "stop", DON_VI + ".service"], capture_output=True)
    elif ghi.isdigit():
        import signal
        with contextlib.suppress(OSError):
            os.kill(int(ghi), signal.SIGTERM)
    dau.unlink(missing_ok=True)


@contextlib.contextmanager
def ollama(cfg: dict):
    """`with ollama(cfg) as url:` — trong khối này Ollama sẵn sàng.

    Nhiều kênh chạy song song dùng chung một Ollama: mỗi kênh giữ khoá chia sẻ "dung" suốt khối.
    Ra khỏi khối, kênh nào thấy không còn ai giữ khoá đó (lấy được khoá độc quyền) thì mới tắt
    Ollama, và chỉ tắt Ollama do các kênh bật (không đụng Ollama hệ thống)."""
    import fcntl
    oc = cfg["ollama"]
    url = oc["url"].rstrip("/")
    if che_do_gia():
        yield url
        return
    if not dang_chay(url) and not shutil.which("ollama"):
        raise RuntimeError("Chưa cài Ollama. Xem HUONG_DAN.md (curl -fsSL https://ollama.com/install.sh | sh).")
    dung, bat = _khoa_file("dung"), _khoa_file("bat")
    try:
        fcntl.flock(dung, fcntl.LOCK_SH)              # chờ nếu có kênh đang tắt Ollama
        fcntl.flock(bat, fcntl.LOCK_EX)
        try:
            if dang_chay(url):
                log.info("Ollama đã chạy sẵn, dùng chung")
            else:
                log.info("Bật Ollama")
                _bat(url)
        finally:
            fcntl.flock(bat, fcntl.LOCK_UN)
        _dam_bao_model(url, oc["model"])
        yield url
    finally:
        fcntl.flock(dung, fcntl.LOCK_UN)
        if oc.get("tu_bat_tat", True):
            try:
                fcntl.flock(dung, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                log.info("Kênh khác còn dùng Ollama, để nguyên")
            else:
                try:
                    _tat()
                finally:
                    fcntl.flock(dung, fcntl.LOCK_UN)
        os.close(dung); os.close(bat)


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
