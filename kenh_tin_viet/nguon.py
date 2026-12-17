"""Nguồn tin của kênh Tin Việt: danh sách feed, đọc RSS (chịu được các kiểu ngày của báo Việt) và lấy nội dung bài.

Nguồn "co_quan": 1 nguồn là đủ. Nguồn "bao_lon": cần >= 2 nguồn cùng đưa một sự việc.
Kiểm tra feed ngày 11/12/2026 từ sandbox (xem GHI_CHU_FEED): VOV và VnExpress không dùng được từ máy chủ này.
"""
from __future__ import annotations

import calendar
import logging
import re
from datetime import datetime, timedelta, timezone

import feedparser
import requests

from kenh_chung import rss as _rss

log = logging.getLogger("kenh_tin_viet.nguon")
VN = timezone(timedelta(hours=7))

# "doc" là tên đọc thành lời ("Theo Báo Chính phủ, ...").
NGUON: list[dict] = [
    {"ma": "baochinhphu", "ten": "Báo Chính phủ", "loai": "co_quan", "doc": "Báo Chính phủ",
     "rss": ["https://baochinhphu.vn/rss", "https://baochinhphu.vn/chinh-tri.rss",
             "https://baochinhphu.vn/kinh-te.rss", "https://baochinhphu.vn/xa-hoi.rss",
             "https://baochinhphu.vn/thoi-su.rss", "https://baochinhphu.vn/quoc-te.rss"]},
    {"ma": "vietnamplus", "ten": "VietnamPlus", "loai": "co_quan", "doc": "Thông tấn xã Việt Nam",
     "rss": ["https://vietnamplus.vn/rss/home.rss", "https://vietnamplus.vn/rss/chinhtri.rss",
             "https://vietnamplus.vn/rss/kinhte.rss", "https://vietnamplus.vn/rss/xahoi.rss"]},
    {"ma": "vtv", "ten": "VTV", "loai": "co_quan", "doc": "VTV",
     "rss": ["https://vtv.vn/rss/home.rss", "https://vtv.vn/rss/chinh-tri.rss",
             "https://vtv.vn/rss/kinh-te.rss", "https://vtv.vn/rss/xa-hoi.rss"]},
    {"ma": "nhandan", "ten": "Báo Nhân Dân", "loai": "co_quan", "doc": "Báo Nhân Dân",
     "rss": ["https://nhandan.vn/rss/home.rss"]},
    # VOV: vov.vn trả 403 cho máy chủ này và không có feed thay thế cùng cơ quan -> tắt (bat=False), xem GHI_CHU_FEED.
    {"ma": "vov", "ten": "VOV", "loai": "co_quan", "doc": "Đài Tiếng nói Việt Nam", "bat": False,
     "rss": ["https://vov.vn/rss/home.rss"]},
    {"ma": "tuoitre", "ten": "Tuổi Trẻ", "loai": "bao_lon", "doc": "báo Tuổi Trẻ",
     "rss": ["https://tuoitre.vn/rss/tin-moi-nhat.rss"]},
    {"ma": "thanhnien", "ten": "Thanh Niên", "loai": "bao_lon", "doc": "báo Thanh Niên",
     "rss": ["https://thanhnien.vn/rss/home.rss"]},
    {"ma": "dantri", "ten": "Dân Trí", "loai": "bao_lon", "doc": "báo Dân Trí",
     "rss": ["https://dantri.com.vn/rss/home.rss"]},
    # VnExpress: /rss/*.rss trả 404 từ máy chủ này (đường dẫn đã đổi hoặc chặn IP) -> tắt.
    {"ma": "vnexpress", "ten": "VnExpress", "loai": "bao_lon", "doc": "báo VnExpress", "bat": False,
     "rss": ["https://vnexpress.net/rss/tin-moi-nhat.rss"]},
]

GHI_CHU_FEED = {
    "baochinhphu": "chạy: baochinhphu.vn/rss (trang chủ), /chinh-tri, /kinh-te, /xa-hoi, /thoi-su, /quoc-te .rss (tin-noi-bat.rss rỗng, bỏ); ngày dạng MM/DD/YYYY h:mm:ss PM giờ VN",
    "vietnamplus": "chạy: /rss/home.rss, /rss/chinhtri.rss (nén gzip)",
    "vtv": "chạy: /rss/home.rss, /rss/chinh-tri.rss (ngày có múi giờ '+07' viết tắt)",
    "nhandan": "chạy: /rss/home.rss",
    "vov": "CHẾT từ sandbox: vov.vn trả HTTP 403 cho agent; vovworld.vn là dịch vụ đối ngoại tiếng Anh, vov.gov.vn không có feed. "
           "Đã tắt; thay bằng thêm chuyên mục của Báo Chính phủ. Bật lại bằng cau_hinh_rieng.toml khi chạy trên VPS Việt Nam nếu feed trả được.",
    "tuoitre": "chạy: /rss/tin-moi-nhat.rss (ngày MM/DD/YYYY giờ VN)",
    "thanhnien": "chạy: /rss/home.rss",
    "dantri": "chạy: /rss/home.rss",
    "vnexpress": "CHẾT từ sandbox: /rss/tin-moi-nhat.rss trả 404; đã tắt (còn Tuổi Trẻ, Thanh Niên, Dân Trí làm báo lớn).",
}

_RE_MDY = re.compile(r"^\s*(\d{1,2})/(\d{1,2})/(\d{4})\s+(\d{1,2}):(\d{2})(?::(\d{2}))?\s*(AM|PM)?\s*$", re.I)


def _ua(cfg: dict | None) -> dict:
    email = (cfg or {}).get("chung", {}).get("email_lien_he", "lien-he@example.com")
    return {"User-Agent": f"KenhChungBot/1.0 ({email})"}


def doc_ngay(chuoi: str) -> datetime | None:
    """Đọc ngày kiểu báo Việt -> datetime UTC (aware). Hỗ trợ: 'MM/DD/YYYY h:mm:ss PM' (giờ VN), RFC822 kể cả múi '+07'."""
    if not chuoi:
        return None
    m = _RE_MDY.match(chuoi)
    if m:
        a, b, nam, gio, phut, giay, ap = m.groups()
        thang, ngay = int(a), int(b)
        if thang > 12:  # DD/MM/YYYY
            thang, ngay = ngay, thang
        gio = int(gio)
        if ap:
            gio = gio % 12 + (12 if ap.upper() == "PM" else 0)
        try:
            return datetime(int(nam), thang, ngay, gio, int(phut), int(giay or 0), tzinfo=VN).astimezone(timezone.utc)
        except ValueError:
            return None
    s = re.sub(r"([+-]\d{2})$", r"\g<1>00", chuoi.strip())
    try:
        from email.utils import parsedate_to_datetime
        d = parsedate_to_datetime(s)
        return d.astimezone(timezone.utc) if d.tzinfo else d.replace(tzinfo=VN).astimezone(timezone.utc)
    except (TypeError, ValueError):
        pass
    try:
        d = datetime.fromisoformat(chuoi.strip().replace("Z", "+00:00"))
        return d.astimezone(timezone.utc) if d.tzinfo else d.replace(tzinfo=VN).astimezone(timezone.utc)
    except ValueError:
        return None


def _ngay_muc(e) -> datetime | None:
    for k in ("published", "updated", "created"):
        d = doc_ngay(e.get(k) or "")
        if d:
            return d
    for k in ("published_parsed", "updated_parsed"):
        t = e.get(k)
        if t:
            return datetime.fromtimestamp(calendar.timegm(t), timezone.utc)
    return None


def phan_tich(noi_dung: str | bytes, nguon: dict, gio: float = 24, bay_gio: datetime | None = None) -> list[dict]:
    """Parse feed -> tin chuẩn {"tieu_de","url","tom_tat","ngay","nguon","ma_nguon","loai"}, chỉ tin trong `gio` giờ qua."""
    d = feedparser.parse(noi_dung)
    bay_gio = bay_gio or datetime.now(timezone.utc)
    kq = []
    for e in d.entries:
        ngay = _ngay_muc(e)
        if ngay is None or bay_gio - ngay > timedelta(hours=gio) or ngay > bay_gio + timedelta(hours=1):
            continue
        url = (e.get("link") or "").strip()
        tieu_de = _rss.lam_sach_html(e.get("title", ""))
        if not url or not tieu_de:
            continue
        kq.append({"tieu_de": tieu_de, "url": url, "tom_tat": _rss.lam_sach_html(e.get("summary", "")),
                   "ngay": ngay.strftime("%Y-%m-%dT%H:%M:%SZ"), "nguon": nguon["ten"], "ma_nguon": nguon["ma"],
                   "loai": nguon["loai"], "doc": nguon["doc"]})
    return kq


def doc_tat_ca(cfg: dict | None = None, gio: float = 24, bay_gio: datetime | None = None,
               nguon: list[dict] | None = None) -> tuple[list[dict], dict]:
    """Đọc mọi feed đang bật. Trả về (tin mới nhất trước, {ma_nguon: {"url": số_tin | "LỖI ..."}}). Một feed lỗi chỉ ghi log."""
    tin, bao_cao, thay = [], {}, set()
    for n in (nguon if nguon is not None else NGUON):
        if not n.get("bat", True):
            bao_cao[n["ma"]] = {"tat": 0}
            continue
        for u in n["rss"]:
            try:
                r = requests.get(u, headers=_ua(cfg), timeout=30)
                r.raise_for_status()
                ds = phan_tich(r.content, n, gio, bay_gio)
                bao_cao.setdefault(n["ma"], {})[u] = len(ds)
                for t in ds:
                    if t["url"] not in thay:
                        thay.add(t["url"])
                        tin.append(t)
            except Exception as ex:  # noqa: BLE001
                log.warning("Feed %s lỗi: %s", u, ex)
                bao_cao.setdefault(n["ma"], {})[u] = f"LỖI {str(ex)[:60]}"
    tin.sort(key=lambda x: x["ngay"], reverse=True)
    return tin, bao_cao


def tim_nguon(ma: str) -> dict:
    for n in NGUON:
        if n["ma"] == ma:
            return n
    raise KeyError(ma)


_CO_GIO = re.compile(r"\d{1,2}/\d{1,2}/20\d\d\s+\d{1,2}:\d\d\s*$")


def _la_menu(txt: str) -> bool:
    """Văn bản thực ra là menu/danh sách liên kết: quá nửa số dòng là dòng cụt."""
    dong = [d.strip() for d in txt.splitlines() if d.strip()]
    if len(dong) >= 4 and sum(bool(_CO_GIO.search(d)) for d in dong) > 0.4 * len(dong):
        return True                      # danh sách tin liên quan: mỗi dòng một tiêu đề kèm ngày giờ
    return len(dong) >= 12 and sum(len(d) < 40 for d in dong) > 0.6 * len(dong)


def boc_bai(html: str) -> str:
    """Sapo + thân bài lấy đúng khung nội dung mà các báo (Báo Chính phủ, VTV, Tuổi Trẻ...) đánh dấu; rỗng nếu không có khung."""
    from lxml import html as lx
    goc = lx.fromstring(html)

    def lay(q):
        for e in goc.xpath(q):
            for rac in e.xpath(".//script|.//style|.//figcaption|.//*[contains(@class,'VCSortableInPreviewMode')]"):
                rac.drop_tree()
            ca = " ".join(e.text_content().split())
            txt = "\n".join(d for d in (" ".join(p.text_content().split()) for p in e.xpath(".//p")) if d)
            if len(txt) < 0.7 * len(ca):     # có bài để chữ trần trong khung, không bọc thẻ <p>
                txt = ca
            if len(txt) > 60:
                return txt
        return ""
    than = lay('//*[@data-role="content"]') or lay('//*[contains(concat(" ",@class," ")," detail-content ")]')
    sapo = lay('//*[@data-role="sapo"]') or lay('//*[contains(concat(" ",@class," ")," detail-sapo ")]')
    if not than:
        return sapo                     # tin vắn chỉ có đoạn mở đầu
    return (sapo + "\n" + than).strip() if sapo and sapo[:60] not in than else than


def noi_dung_bai(url: str, cfg: dict | None = None) -> str:
    """Văn bản bài báo; lỗi thì ném ngoại lệ để bên gọi bỏ tin.

    Ưu tiên khung nội dung của báo. trafilatura từng lấy nhầm menu tỉnh thành ở bài ngắn của Báo Chính phủ, nên kết quả
    trông như menu thì bị loại, không đưa vào viết kịch bản."""
    r = requests.get(url, headers=_ua(cfg), timeout=30)
    r.raise_for_status()
    r.encoding = r.encoding if r.encoding and r.encoding.lower() != "iso-8859-1" else "utf-8"
    txt = boc_bai(r.text) or _rss.noi_dung_bai(url, cfg, html_san=r.text)
    if _la_menu(txt):
        raise ValueError("không bóc được thân bài (chỉ thấy menu)")
    return txt[:12000]
