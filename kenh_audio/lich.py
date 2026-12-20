"""Tính giờ đăng kế tiếp cho video YouTube hẹn giờ."""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import cau_hinh as _ch

TRE_TOI_THIEU = timedelta(hours=2)


def _file_lich(cfg: dict) -> Path:
    return _ch.duong_dan(cfg, cfg["chung"]["thu_muc_du_lieu"]) / "lich_dang.json"


def _doc_lich(cfg: dict) -> list[dict]:
    p = _file_lich(cfg)
    if not p.exists():
        return []
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return d if isinstance(d, list) else []


def _phan_tich(s: str) -> datetime | None:
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except (ValueError, AttributeError):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _cac_gio(cfg: dict) -> list[tuple[int, int]]:
    ds = []
    for g in cfg["youtube"].get("gio_dang") or ["20:00"]:
        h, m = str(g).split(":")
        ds.append((int(h), int(m)))
    return sorted(set(ds))


def gio_dang_ke_tiep(cfg: dict, bay_gio: datetime | None = None) -> datetime:
    """Khung giờ kế tiếp (aware, UTC): sau bây giờ + 2 giờ và sau slot cuối đã xếp."""
    tz = ZoneInfo(cfg["youtube"].get("mui_gio", "Asia/Ho_Chi_Minh"))
    now = (bay_gio or datetime.now(timezone.utc)).astimezone(timezone.utc)
    moc = now + TRE_TOI_THIEU
    for muc in _doc_lich(cfg):
        dt = _phan_tich(muc.get("gio", "")) if isinstance(muc, dict) else None
        if dt and dt > moc:
            moc = dt
    gio = _cac_gio(cfg)
    ngay = (moc.astimezone(tz) - timedelta(days=1)).date()
    for i in range(0, 400):
        d = ngay + timedelta(days=i)
        for h, m in gio:
            ung_vien = datetime(d.year, d.month, d.day, h, m, tzinfo=tz).astimezone(timezone.utc)
            if ung_vien > moc:
                return ung_vien
    raise RuntimeError("Không tìm được khung giờ đăng, kiểm tra youtube.gio_dang.")


def ghi_nhan(cfg: dict, dt: datetime, video_id: str, tieu_de: str) -> None:
    """Ghi slot đã xếp vào du_lieu/lich_dang.json (ghi tạm rồi os.replace)."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    ds = _doc_lich(cfg)
    ds.append({
        "gio": dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "video_id": video_id,
        "tieu_de": tieu_de,
    })
    p = _file_lich(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tam = tempfile.mkstemp(dir=p.parent, prefix=".lich_dang.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(ds, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tam, p)
    except BaseException:
        if os.path.exists(tam):
            os.unlink(tam)
        raise
