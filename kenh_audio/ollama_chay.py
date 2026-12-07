"""Bật `ollama serve` khi cần viết truyện, xong thì tắt để trả RAM cho bước dựng video."""
from __future__ import annotations

import contextlib
import logging
import os
import shutil
import subprocess
import time

import requests

log = logging.getLogger(__name__)


def _dang_chay(url: str) -> bool:
    try:
        return requests.get(f"{url}/api/tags", timeout=3).ok
    except requests.RequestException:
        return False


def _dam_bao_model(url: str, model: str) -> None:
    co = [m.get("name", "") for m in requests.get(f"{url}/api/tags", timeout=10).json().get("models", [])]
    if any(n == model or n == f"{model}:latest" for n in co):
        return
    log.info("Chưa có model %s, đang tải về (lần đầu sẽ lâu)...", model)
    with requests.post(f"{url}/api/pull", json={"name": model}, stream=True, timeout=None) as r:
        r.raise_for_status()
        for _ in r.iter_lines():
            pass
    log.info("Đã tải xong model %s", model)


@contextlib.contextmanager
def ollama(cfg: dict):
    """Dùng: `with ollama(cfg): ...` — trong khối này Ollama sẵn sàng ở cfg['ollama']['url']."""
    oc = cfg["ollama"]
    url = oc["url"].rstrip("/")
    tien_trinh = None
    if _dang_chay(url):
        log.info("Ollama đã chạy sẵn, dùng luôn")
    else:
        if not shutil.which("ollama"):
            raise RuntimeError("Chưa cài Ollama. Chạy: bash kenh_audio/cai_dat.sh")
        log.info("Bật Ollama")
        env = dict(os.environ, OLLAMA_KEEP_ALIVE="30m", OLLAMA_NUM_PARALLEL="1")
        tien_trinh = subprocess.Popen(["ollama", "serve"], env=env,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(120):
            if _dang_chay(url):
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
            log.info("Tắt Ollama để giải phóng RAM")
            tien_trinh.terminate()
            try:
                tien_trinh.wait(30)
            except subprocess.TimeoutExpired:
                tien_trinh.kill()
