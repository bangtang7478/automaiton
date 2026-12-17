"""Danh sách tập theo dòng thời gian (danh_sach_tap.txt): số | tiêu đề | trang Wikipedia [; trang phụ ...]."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

DUONG = Path(__file__).with_name("danh_sach_tap.txt")
TAP_HIEN_DAI = 104            # từ tập này: giọng trung lập, không hình bạo lực


@lru_cache(maxsize=1)
def danh_sach() -> dict[int, dict]:
    kq = {}
    for dong in DUONG.read_text("utf-8").splitlines():
        phan = [x.strip() for x in dong.split("|")]
        if len(phan) == 3 and phan[0].isdigit():
            kq[int(phan[0])] = {"so": int(phan[0]), "tieu_de": phan[1], "trang": [x.strip() for x in phan[2].split(";") if x.strip()]}
    for dong in DUONG.with_name("hinh_tap.txt").read_text("utf-8").splitlines():     # cụm tìm ảnh chọn tay cho từng tập
        so, _, cum = dong.partition("|")
        if so.strip().isdigit() and int(so) in kq:
            kq[int(so)]["tim_anh"] = [x.strip() for x in cum.split(";") if x.strip()]
    return kq


def lay(so: int) -> dict | None:
    """Tập số `so` kèm tiêu đề tập sau (để câu kết nối sang); None nếu đã hết danh sách."""
    ds = danh_sach()
    if so not in ds:
        return None
    return dict(ds[so], ke_tiep=ds.get(so + 1, {}).get("tieu_de", ""), hien_dai=so >= TAP_HIEN_DAI)
