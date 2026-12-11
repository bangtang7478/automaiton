"""Đọc RSS/Atom (feedparser), lọc trong N giờ qua, chuẩn hoá tin và lấy nội dung bài làm văn bản nguồn.

Tin chuẩn: {"tieu_de","url","tom_tat","ngay" (ISO UTC),"nguon"}.
"""
from __future__ import annotations

import calendar
import html
import logging
import re
from datetime import datetime, timedelta, timezone

import feedparser
import requests

log = logging.getLogger("kenh_chung.rss")


def _ua(cfg: dict | None) -> dict:
    email = (cfg or {}).get("chung", {}).get("email_lien_he", "lien-he@example.com")
    return {"User-Agent": f"KenhChungBot/1.0 ({email})"}


def lam_sach_html(s: str) -> str:
    s = re.sub(r"(?is)<(script|style).*?</\1>", " ", s or "")
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def _ngay(e) -> datetime | None:
    for k in ("published_parsed", "updated_parsed", "created_parsed"):
        t = e.get(k)
        if t:
            return datetime.fromtimestamp(calendar.timegm(t), timezone.utc)
    return None


def phan_tich_feed(noi_dung: str | bytes, nguon: str = "", gio: float | None = 24,
                   bay_gio: datetime | None = None) -> list[dict]:
    """Parse nội dung feed; chỉ giữ tin có ngày đăng trong `gio` giờ qua (None = không lọc). Tin không có ngày bị bỏ."""
    d = feedparser.parse(noi_dung)
    bay_gio = bay_gio or datetime.now(timezone.utc)
    ten = nguon or (d.feed.get("title") if d.feed else "") or ""
    kq = []
    for e in d.entries:
        ngay = _ngay(e)
        if ngay is None or (gio is not None and (bay_gio - ngay > timedelta(hours=gio) or ngay > bay_gio + timedelta(hours=1))):
            continue
        url = e.get("link") or ""
        tieu_de = lam_sach_html(e.get("title", ""))
        if not url or not tieu_de:
            continue
        kq.append({"tieu_de": tieu_de, "url": url, "tom_tat": lam_sach_html(e.get("summary", "")),
                   "ngay": ngay.strftime("%Y-%m-%dT%H:%M:%SZ"), "nguon": ten})
    kq.sort(key=lambda x: x["ngay"], reverse=True)
    return kq


def doc_rss(url: str, gio: float | None = 24, nguon: str = "", cfg: dict | None = None,
            bay_gio: datetime | None = None) -> list[dict]:
    """Tải feed `url` rồi `phan_tich_feed`."""
    r = requests.get(url, headers=_ua(cfg), timeout=30)
    r.raise_for_status()
    return phan_tich_feed(r.content, nguon, gio, bay_gio)


def doc_nhieu_nguon(nguon: list[dict], gio: float | None = 24, cfg: dict | None = None) -> list[dict]:
    """`nguon`: [{"ten":..., "rss":...}]. Lỗi một nguồn chỉ ghi log. Trả về tin mới nhất trước."""
    kq = []
    for n in nguon:
        try:
            kq += doc_rss(n["rss"], gio, n.get("ten", ""), cfg)
        except Exception as e:  # noqa: BLE001
            log.warning("Nguồn %s lỗi: %s", n.get("ten") or n.get("rss"), e)
    kq.sort(key=lambda x: x["ngay"], reverse=True)
    return kq


def noi_dung_bai(url: str, cfg: dict | None = None, html_san: str | None = None, toi_da_ky_tu: int = 12000) -> str:
    """Lấy nội dung chính của bài (trafilatura; dự phòng bóc thẻ HTML) làm văn bản nguồn cho kiểm định."""
    if html_san is None:
        r = requests.get(url, headers=_ua(cfg), timeout=30)
        r.raise_for_status()
        html_san = r.text
    txt = None
    try:
        import trafilatura
        txt = trafilatura.extract(html_san, include_comments=False, include_tables=False, favor_recall=True)
    except Exception as e:  # noqa: BLE001
        log.warning("trafilatura lỗi (%s), dùng bóc thẻ đơn giản", e)
    if not txt:
        txt = lam_sach_html(html_san)
    return txt[:toi_da_ky_tu]
