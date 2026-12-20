"""Đọc cau_hinh.toml."""
from __future__ import annotations

import tomllib
from pathlib import Path

GOC = Path(__file__).resolve().parent.parent  # thư mục repo


def _gop(goc: dict, rieng: dict) -> dict:
    for k, v in rieng.items():
        if isinstance(v, dict) and isinstance(goc.get(k), dict):
            _gop(goc[k], v)
        else:
            goc[k] = v
    return goc


def doc(duong_dan: str | Path | None = None) -> dict:
    """Đọc cấu hình mặc định, rồi đè bằng du_lieu/cau_hinh_rieng.toml (chỗ anh tự chỉnh, không bị git ghi đè)."""
    p = Path(duong_dan) if duong_dan else Path(__file__).with_name("cau_hinh.toml")
    with open(p, "rb") as f:
        cfg = tomllib.load(f)
    rieng = GOC / cfg.get("chung", {}).get("thu_muc_du_lieu", "du_lieu") / "cau_hinh_rieng.toml"
    if not duong_dan and rieng.exists():
        with open(rieng, "rb") as f:
            _gop(cfg, tomllib.load(f))
    cfg["_goc"] = str(GOC)
    return cfg


def duong_dan(cfg: dict, tuong_doi: str | Path) -> Path:
    p = Path(tuong_doi)
    return p if p.is_absolute() else Path(cfg.get("_goc", GOC)) / p
