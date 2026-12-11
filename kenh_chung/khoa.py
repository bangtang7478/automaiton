"""Khoá file (fcntl) cho việc ưu tiên: kênh tin chạy thì việc nền (dựng video dài) phải nhường.

    with khoa.uu_tien("tin_khoa_hoc"):   # săn tin / làm tin: giữ khoá ưu tiên
        ...
    khoa.nhuong_uu_tien()                # việc nền: chờ đến khi không còn khoá ưu tiên nào
    khoa.ha_uu_tien_tien_trinh()         # nice 19 + ionice idle cho tiến trình hiện tại

Thư mục khoá: biến KENH_KHOA_DIR hoặc /tmp/kenh_chung_khoa.
"""
from __future__ import annotations

import contextlib
import fcntl
import logging
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

log = logging.getLogger("kenh_chung.khoa")

_dang_giu: dict[str, int] = {}  # tên -> fd (trong tiến trình này)


def thu_muc() -> Path:
    p = Path(os.environ.get("KENH_KHOA_DIR") or "/tmp/kenh_chung_khoa")
    p.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        os.chmod(p, 0o777)
    return p


def _ten_an_toan(ten: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", ten)


def _file(ten: str) -> Path:
    return thu_muc() / f"uu_tien.{_ten_an_toan(ten)}.lock"


@contextlib.contextmanager
def uu_tien(ten: str, cho: bool = True):
    """Giữ khoá ưu tiên tên `ten` (chặn nhau cùng tên; các kênh khác tên chạy song song).
    `cho=False`: không chờ, ném BlockingIOError nếu đang có tiến trình khác giữ."""
    fd = os.open(_file(ten), os.O_RDWR | os.O_CREAT, 0o666)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | (0 if cho else fcntl.LOCK_NB))
    except BlockingIOError:
        os.close(fd)
        raise
    _dang_giu[ten] = fd
    log.debug("Giữ khoá ưu tiên %s", ten)
    try:
        yield
    finally:
        _dang_giu.pop(ten, None)
        with contextlib.suppress(OSError):
            fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def ten_dang_giu() -> list[str]:
    """Tên các khoá ưu tiên đang được giữ (bởi bất kỳ tiến trình nào)."""
    kq = []
    for f in sorted(thu_muc().glob("uu_tien.*.lock")):
        ten = f.name[len("uu_tien."):-len(".lock")]
        fd = os.open(f, os.O_RDWR)
        try:
            fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
            fcntl.flock(fd, fcntl.LOCK_UN)
        except BlockingIOError:
            kq.append(ten)
        finally:
            os.close(fd)
    return kq


def co_uu_tien_khac() -> bool:
    """Có khoá ưu tiên nào đang giữ bởi tiến trình KHÁC (không tính của chính tiến trình này)."""
    own = {_ten_an_toan(t) for t in _dang_giu}
    return any(t not in own for t in ten_dang_giu())


def nhuong_uu_tien(toi_da_cho: float | None = None, chu_ky: float = 5.0) -> bool:
    """Việc nền gọi giữa các bước: chờ đến khi không còn khoá ưu tiên nào (của tiến trình khác).
    Trả về True nếu đã rảnh, False nếu hết `toi_da_cho` giây mà vẫn bận."""
    bat_dau = time.monotonic()
    da_bao = False
    while co_uu_tien_khac():
        if not da_bao:
            log.info("Đang nhường cho việc ưu tiên: %s", ", ".join(ten_dang_giu()))
            da_bao = True
        if toi_da_cho is not None and time.monotonic() - bat_dau >= toi_da_cho:
            return False
        time.sleep(chu_ky)
    return True


def ha_uu_tien_tien_trinh() -> dict:
    """Hạ ưu tiên tiến trình hiện tại: os.nice(19) và ionice lớp idle (nếu có lệnh ionice)."""
    kq = {"nice": None, "ionice": False}
    try:
        hien_tai = os.nice(0)
        kq["nice"] = os.nice(19 - hien_tai) if hien_tai < 19 else hien_tai
    except OSError as e:
        log.warning("Không đặt được nice: %s", e)
    if shutil.which("ionice"):
        r = subprocess.run(["ionice", "-c3", "-p", str(os.getpid())], capture_output=True)
        kq["ionice"] = r.returncode == 0
    return kq
