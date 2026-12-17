"""Registry kênh: mã kênh -> gói Python của kênh.

Mỗi gói kênh (ví dụ `kenh_tin_khoa_hoc`) cần:
  - `cau_hinh.toml` (đè mac_dinh.toml; có [kenh] ma, ten, ngon_ngu ...)
  - ở mức gói (trong __init__.py) hoặc mô-đun `<goi>.kenh` có các hàm:
        san_tin(cfg)                 # săn tin + làm tin, chạy bởi timer "san-tin" (giữ khoá ưu tiên nếu bật)
        dung_nen(cfg)                # dựng video nền, chạy bởi timer "dung-nen" (đã hạ ưu tiên)
        lam_thu(cfg, thu_muc) -> Path | None   # làm thử 1 video, KHÔNG đăng
Thêm kênh mới: thêm một dòng vào KENH bên dưới, hoặc gọi `dang_ky(ma, goi, mo_ta)` lúc nạp.
"""
from __future__ import annotations

import importlib
import importlib.util

KENH: dict[str, dict] = {
    "tin_cong_nghe": {"goi": "kenh_tin_cong_nghe", "mo_ta": "Tin AI và công nghệ (tiếng Anh)"},
    "tin_khoa_hoc": {"goi": "kenh_tin_khoa_hoc", "mo_ta": "Tin khoa học (tiếng Anh)"},
    "lich_su": {"goi": "kenh_lich_su", "mo_ta": "Lịch sử thế giới (tiếng Anh)"},
    "tin_viet": {"goi": "kenh_tin_viet", "mo_ta": "Tin Việt (tiếng Việt)"},
}


def dang_ky(ma: str, goi: str, mo_ta: str = "") -> None:
    KENH[ma] = {"goi": goi, "mo_ta": mo_ta or ma}


def danh_sach() -> list[tuple[str, str, str]]:
    """[(ma, goi, mo_ta)]"""
    return [(m, v["goi"], v.get("mo_ta", "")) for m, v in KENH.items()]


def lay_goi(ma: str) -> str:
    if ma not in KENH:
        raise KeyError(f"Chưa đăng ký kênh '{ma}'. Có: {', '.join(KENH)}")
    return KENH[ma]["goi"]


def da_cai(ma: str) -> bool:
    """Gói của kênh đã có (import được) chưa."""
    try:
        return importlib.util.find_spec(lay_goi(ma)) is not None
    except (ImportError, ValueError):
        return False


def nap(ma: str):
    """Nạp mô-đun kênh (ưu tiên `<goi>.kenh` nếu có)."""
    goi = lay_goi(ma)
    try:
        return importlib.import_module(goi + ".kenh")
    except ModuleNotFoundError as e:
        if e.name != goi + ".kenh":
            raise
    return importlib.import_module(goi)


def doc_cau_hinh(ma: str) -> dict:
    from . import cau_hinh
    return cau_hinh.doc(lay_goi(ma))
