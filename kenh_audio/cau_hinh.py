"""Đọc cau_hinh.toml."""
from __future__ import annotations

import tomllib
from pathlib import Path

GOC = Path(__file__).resolve().parent.parent  # thư mục repo


def doc(duong_dan: str | Path | None = None) -> dict:
    p = Path(duong_dan) if duong_dan else Path(__file__).with_name("cau_hinh.toml")
    with open(p, "rb") as f:
        cfg = tomllib.load(f)
    cfg["_goc"] = str(GOC)
    return cfg


def duong_dan(cfg: dict, tuong_doi: str | Path) -> Path:
    p = Path(tuong_doi)
    return p if p.is_absolute() else Path(cfg.get("_goc", GOC)) / p
