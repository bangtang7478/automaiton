"""Đọc cấu hình: mặc định chung + `<goi_kenh>/cau_hinh.toml` + `du_lieu/<ma>/cau_hinh_rieng.toml`.

Thư mục gốc repo lấy từ biến môi trường KENH_GOC (dùng khi test) hoặc tự suy ra.
"""
from __future__ import annotations

import importlib.util
import os
import tomllib
from pathlib import Path

MAC_DINH = Path(__file__).with_name("mac_dinh.toml")


def goc() -> Path:
    """Thư mục gốc repo (chứa du_lieu/, dau_ra/)."""
    return Path(os.environ.get("KENH_GOC") or Path(__file__).resolve().parent.parent)


def _gop(nen: dict, de: dict) -> dict:
    for k, v in de.items():
        if isinstance(v, dict) and isinstance(nen.get(k), dict) and k != "phat_am":
            _gop(nen[k], v)
        else:
            nen[k] = v
    return nen


def _doc_toml(p: Path) -> dict:
    with open(p, "rb") as f:
        return tomllib.load(f)


def _tim_toml_goi(goi_kenh: str) -> Path:
    """Tìm <goi_kenh>/cau_hinh.toml: trong repo trước, rồi trong đường dẫn import."""
    p = goc() / goi_kenh / "cau_hinh.toml"
    if p.exists():
        return p
    try:
        spec = importlib.util.find_spec(goi_kenh)
    except (ImportError, ValueError):
        spec = None
    if spec and spec.submodule_search_locations:
        for d in spec.submodule_search_locations:
            q = Path(d) / "cau_hinh.toml"
            if q.exists():
                return q
    raise FileNotFoundError(f"Không thấy {goi_kenh}/cau_hinh.toml")


def doc(goi_kenh: str | Path) -> dict:
    """Đọc cấu hình kênh. `goi_kenh` là tên gói ("kenh_tin_khoa_hoc") hoặc đường dẫn tới file .toml.

    Trả về dict có thêm khoá: `_goc` (repo), `_goi` (tên gói hoặc ""), `_toml` (đường dẫn file kênh).
    """
    s = str(goi_kenh)
    if s.endswith(".toml"):
        p, goi = Path(s), ""
    else:
        p, goi = _tim_toml_goi(s), s
    cfg = _doc_toml(MAC_DINH)
    _gop(cfg, _doc_toml(p))
    cfg["_goc"] = str(goc())
    cfg["_goi"] = goi
    cfg["_toml"] = str(p)
    rieng = duong_du_lieu(cfg) / "cau_hinh_rieng.toml"
    if rieng.exists():
        _gop(cfg, _doc_toml(rieng))
    return cfg


def mac_dinh() -> dict:
    """Cấu hình mặc định chung (khi chưa có kênh cụ thể, ví dụ lúc test)."""
    cfg = _doc_toml(MAC_DINH)
    cfg["_goc"] = str(goc())
    cfg["_goi"] = ""
    cfg["_toml"] = str(MAC_DINH)
    return cfg


def ma_kenh(cfg: dict) -> str:
    return cfg["kenh"]["ma"]


def duong_du_lieu(cfg: dict) -> Path:
    """du_lieu/<ma>/ (tự tạo)."""
    p = Path(cfg["_goc"]) / cfg["chung"]["thu_muc_du_lieu"] / ma_kenh(cfg)
    p.mkdir(parents=True, exist_ok=True)
    return p


def duong_dau_ra(cfg: dict) -> Path:
    """dau_ra/<ma>/ (tự tạo)."""
    p = Path(cfg["_goc"]) / cfg["chung"]["thu_muc_ra"] / ma_kenh(cfg)
    p.mkdir(parents=True, exist_ok=True)
    return p


def duong_dan(cfg: dict, tuong_doi: str | Path) -> Path:
    """Đường dẫn tương đối tính từ gốc repo."""
    p = Path(tuong_doi)
    return p if p.is_absolute() else Path(cfg["_goc"]) / p


def duong_client_secret(cfg: dict) -> Path:
    v = cfg["youtube"].get("client_secret") or ""
    return duong_dan(cfg, v) if v else duong_du_lieu(cfg) / "client_secret.json"


def duong_token(cfg: dict) -> Path:
    v = cfg["youtube"].get("token") or ""
    return duong_dan(cfg, v) if v else duong_du_lieu(cfg) / "token.json"


def thu_muc_mo_hinh() -> Path:
    """Nơi để model Kokoro (biến KENH_MODEL_DIR hoặc <repo>/models)."""
    p = Path(os.environ.get("KENH_MODEL_DIR") or goc() / "models")
    p.mkdir(parents=True, exist_ok=True)
    return p


_FONT_UNG_VIEN = [
    str(Path(__file__).with_name("phong_chu") / "BeVietnamPro-ExtraBold.ttf"),   # kèm theo gói (giấy phép OFL)
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    "/Library/Fonts/Arial Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
]


def duong_font(cfg: dict | None = None) -> str:
    """Đường dẫn font đậm có dấu tiếng Việt (cấu hình `video.font`, mặc định Be Vietnam Pro kèm theo gói)."""
    if cfg:
        f = cfg.get("video", {}).get("font") or ""
        if f and duong_dan(cfg, f).exists():
            return str(duong_dan(cfg, f))
    for f in _FONT_UNG_VIEN:
        if Path(f).exists():
            return f
    raise FileNotFoundError("Không thấy font. Cài: sudo apt install fonts-dejavu")
