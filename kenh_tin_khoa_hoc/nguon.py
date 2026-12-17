"""Săn tin: RSS/trang chính thức của cơ quan khoa học, lọc 24 giờ, bóc văn bản bài, chấm điểm tin nóng.

Tin chuẩn (thêm vào định dạng của kenh_chung.rss): {"tieu_de","url","tom_tat","ngay","nguon","chi_chu","van_ban","diem","nong","ly_do"}.
`chi_chu`: nguồn chỉ dùng làm chữ (ESA, ESO, MIT...) - ảnh/video phải lấy chỗ khác (NASA/NOAA/USGS/Commons).
"""
from __future__ import annotations

import html
import json
import logging
import re
from datetime import datetime, timedelta, timezone

import requests

from kenh_chung import rss

log = logging.getLogger("kenh_tin_khoa_hoc.nguon")

UA = "Mozilla/5.0 (compatible; KenhTinKhoaHoc/1.0; {email})"

# Nguồn RSS còn chạy (kiểm 11/12/2026 từ sandbox). `chi_chu`: không lấy ảnh/video của nguồn này.
NGUON_RSS = [
    {"ten": "NASA News Releases", "rss": "https://www.nasa.gov/news-release/feed/"},
    {"ten": "NASA", "rss": "https://www.nasa.gov/feed/"},
    {"ten": "NASA Science", "rss": "https://science.nasa.gov/feed/"},
    {"ten": "NASA Earth", "rss": "https://www.nasa.gov/earth/feed/"},
    {"ten": "JPL", "rss": "https://www.jpl.nasa.gov/feeds/news"},
    {"ten": "NOAA", "rss": "https://www.noaa.gov/rss.xml"},
    {"ten": "NSF", "rss": "https://www.nsf.gov/rss/rss_www_news.xml"},
    {"ten": "ESA", "rss": "https://www.esa.int/rssfeed/Our_Activities/Space_Science", "chi_chu": True},
    # EurekAlert (3 feed) trả 404 -> thay bằng thông cáo trực tiếp của viện/trường/cơ quan:
    {"ten": "ESO", "rss": "https://www.eso.org/public/news/feed/", "chi_chu": True},
    {"ten": "MIT News", "rss": "https://news.mit.edu/rss/topic/earth-and-atmospheric-sciences", "chi_chu": True},
]
# Trang HTML (không có RSS dùng được)
TRANG_NOAA = "https://www.noaa.gov/news-releases"
USGS_DONG_DAT = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/significant_day.geojson"

# Không phải "tin": ảnh/ngày, tin phục vụ, thông báo tuyển dụng...
_KHONG_PHAI_TIN = re.compile(
    r"^(APOD|Image of the Day|Photo of the Day|NASA Television|NASA Sets Coverage|Replica|Week in Images|"
    r"Join us|Send Your Name|Hubble Friday|Spotlite)|\b(internships?|opportunit(y|ies)|apply now|call for proposals)\b|"
    r"/image-article/|/image-detail/|/blogs?/|/podcasts?/|/multimedia/|/people/|/biograph|/about/", re.I)


def _headers(cfg: dict) -> dict:
    return {"User-Agent": UA.format(email=cfg["chung"]["email_lien_he"])}


def sua_feed(noi_dung: bytes) -> bytes:
    """science.nasa.gov/feed/ thiếu dấu cách giữa hai thuộc tính xmlns (feedparser báo hỏng, 0 tin): thêm lại."""
    return re.sub(rb'"(xmlns:)', rb'" \1', noi_dung)


def la_tin(tin: dict) -> bool:
    return not _KHONG_PHAI_TIN.search(tin["tieu_de"]) and not _KHONG_PHAI_TIN.search(tin["url"]) and la_tieng_anh(tin["tieu_de"])


_TU_TBN = re.compile(r"\b(el|los|las|del|una|con|para|tu|su|sus|por|nombre|nuevo|nueva|espacial|misi[oó]n|sobre|más|y)\b", re.I)


def la_tieng_anh(tieu_de: str) -> bool:
    """False với bài tiếng Tây Ban Nha của NASA (cùng nội dung bài tiếng Anh, nếu nhận sẽ thành tin trùng)."""
    return not (re.search(r"[ñ¿¡]", tieu_de, re.I) or len(_TU_TBN.findall(tieu_de)) >= 2)


_KHONG_PHAI_BAI = re.compile(r"Interview Details|Suggested Anchor Intro|request an interview|Live (shots?|interviews?) (are|is) available", re.I)


def bai_dung_duoc(van_ban: str) -> bool:
    """False với trang mời phỏng vấn (hay nói 'next week' về việc đã qua, ngày đăng lại bị làm mới)."""
    return not _KHONG_PHAI_BAI.search(van_ban)


# ---------------------------------------------------------------- thu thập
def doc_feed_rss(cfg: dict, gio: float, nguon: list[dict] | None = None, bay_gio: datetime | None = None) -> list[dict]:
    kq = []
    for n in (nguon if nguon is not None else NGUON_RSS):
        try:
            r = requests.get(n["rss"], headers=_headers(cfg), timeout=30)
            r.raise_for_status()
            ds = rss.phan_tich_feed(sua_feed(r.content), n["ten"], gio, bay_gio)
        except Exception as e:  # noqa: BLE001
            log.warning("Feed %s lỗi: %s", n["ten"], e)
            continue
        for t in ds:
            t["chi_chu"] = bool(n.get("chi_chu"))
        kq += ds
    return kq


def phan_tich_trang_noaa(noi_dung: str, gio: float = 24, bay_gio: datetime | None = None) -> list[dict]:
    """Trang https://www.noaa.gov/news-releases: mỗi <article> có link /news-release/... và <time datetime=...>."""
    bay_gio = bay_gio or datetime.now(timezone.utc)
    kq, thay = [], set()
    for kh in re.split(r"(?i)<article\b", noi_dung)[1:]:
        kh = kh.split("</article>")[0]
        m = re.search(r'href="(/news-release/[^"#?]+)"', kh)
        t = re.search(r'datetime="(\d{4}-\d\d-\d\dT[\d:]+Z?)"', kh)
        if not m or not t or m.group(1) in thay:
            continue
        ngay = datetime.strptime(t.group(1).rstrip("Z"), "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)
        if bay_gio - ngay > timedelta(hours=gio) or ngay > bay_gio + timedelta(hours=1):
            continue
        tt = re.search(r'(?is)<h\d[^>]*>.*?<a[^>]*>(.*?)</a>', kh)
        tieu_de = rss.lam_sach_html(tt.group(1)) if tt else m.group(1).rsplit("/", 1)[-1].replace("-", " ")
        thay.add(m.group(1))
        kq.append({"tieu_de": tieu_de, "url": "https://www.noaa.gov" + m.group(1), "tom_tat": "",
                   "ngay": ngay.strftime("%Y-%m-%dT%H:%M:%SZ"), "nguon": "NOAA", "chi_chu": False})
    return kq


def doc_trang_noaa(cfg: dict, gio: float, bay_gio: datetime | None = None) -> list[dict]:
    try:
        r = requests.get(TRANG_NOAA, headers=_headers(cfg), timeout=30)
        r.raise_for_status()
        return phan_tich_trang_noaa(r.text, gio, bay_gio)
    except Exception as e:  # noqa: BLE001
        log.warning("Trang NOAA lỗi: %s", e)
        return []


def phan_tich_dong_dat(du_lieu: dict, gio: float = 24, bay_gio: datetime | None = None, mag_toi_thieu: float = 6.0) -> list[dict]:
    """USGS significant_day.geojson -> tin động đất M >= `mag_toi_thieu`. `van_ban` dựng từ thuộc tính của USGS."""
    bay_gio = bay_gio or datetime.now(timezone.utc)
    kq = []
    for ft in du_lieu.get("features", []):
        p = ft.get("properties") or {}
        mag = p.get("mag")
        if mag is None or mag < mag_toi_thieu or not p.get("time"):
            continue
        ngay = datetime.fromtimestamp(p["time"] / 1000, timezone.utc)
        if bay_gio - ngay > timedelta(hours=gio):
            continue
        sau = (ft.get("geometry") or {}).get("coordinates", [0, 0, None])[2]
        vb = (f"A magnitude {mag} earthquake struck {p.get('place', 'an area')} on "
              f"{ngay.strftime('%B')} {ngay.day}, {ngay.year}, according to the U.S. Geological Survey. ")
        if sau is not None:
            vb += f"The quake was centered about {sau:g} kilometers below the surface. "
        if p.get("tsunami"):
            vb += "A tsunami warning or message was associated with the event. "
        if p.get("alert"):
            vb += f"The USGS PAGER alert level for estimated impact was {p['alert']}. "
        if p.get("felt"):
            vb += f"More than {p['felt']} people reported feeling the shaking to the USGS. "
        kq.append({"tieu_de": f"Magnitude {mag} earthquake strikes {p.get('place', '')}".strip(), "url": p.get("url", ""),
                   "tom_tat": vb[:300], "ngay": ngay.strftime("%Y-%m-%dT%H:%M:%SZ"), "nguon": "USGS", "chi_chu": False,
                   "van_ban": vb.strip(), "mag": mag})
    return kq


def doc_dong_dat(cfg: dict, gio: float, bay_gio: datetime | None = None) -> list[dict]:
    try:
        r = requests.get(USGS_DONG_DAT, headers=_headers(cfg), timeout=30)
        r.raise_for_status()
        return phan_tich_dong_dat(r.json(), gio, bay_gio)
    except Exception as e:  # noqa: BLE001
        log.warning("USGS động đất lỗi: %s", e)
        return []


def thu_thap(cfg: dict, bay_gio: datetime | None = None) -> list[dict]:
    """Mọi tin ≤ `tin.gio_toi_da` giờ, bỏ trùng url, bỏ tin không phải tin."""
    gio = cfg["tin"]["gio_toi_da"]
    ds = doc_feed_rss(cfg, gio, bay_gio=bay_gio) + doc_trang_noaa(cfg, gio, bay_gio) + doc_dong_dat(cfg, gio, bay_gio)
    thay, kq = set(), []
    for t in sorted(ds, key=lambda x: x["ngay"], reverse=True):
        khoa = t["url"].split("#")[0].rstrip("/").lower()
        if not t["url"] or khoa in thay or not la_tin(t):
            continue
        thay.add(khoa)
        kq.append(t)
    return kq


# ---------------------------------------------------------------- kiểm feed
def kiem_feed(cfg: dict) -> list[dict]:
    """Kiểm từng nguồn còn chạy không: [{"ten","url","ok","so_tin_24h","loi"}]. Dùng cho `python -m kenh_tin_khoa_hoc.kiem_feed`."""
    kq = []
    for n in NGUON_RSS + [{"ten": "NOAA trang", "rss": TRANG_NOAA}, {"ten": "USGS động đất", "rss": USGS_DONG_DAT}]:
        d = {"ten": n["ten"], "url": n["rss"], "ok": False, "so_tin_24h": 0, "loi": ""}
        try:
            r = requests.get(n["rss"], headers=_headers(cfg), timeout=30)
            r.raise_for_status()
            d["ok"] = True
            if n["rss"] == USGS_DONG_DAT:
                d["so_tin_24h"] = len(phan_tich_dong_dat(r.json(), 24))
            elif n["rss"] == TRANG_NOAA:
                d["so_tin_24h"] = len(phan_tich_trang_noaa(r.text, 24))
            else:
                d["so_tin_24h"] = len(rss.phan_tich_feed(sua_feed(r.content), n["ten"], 24))
        except Exception as e:  # noqa: BLE001
            d["loi"] = str(e)[:150]
        kq.append(d)
    return kq


# ---------------------------------------------------------------- văn bản bài
def lay_van_ban(tin: dict, cfg: dict) -> tuple[str, str]:
    """(văn bản bài, html). Tin USGS đã có `van_ban`."""
    if tin.get("van_ban"):
        return tin["van_ban"], ""
    r = requests.get(tin["url"], headers=_headers(cfg), timeout=30)
    r.raise_for_status()
    return rss.noi_dung_bai(tin["url"], cfg, html_san=r.text), r.text


# ---------------------------------------------------------------- chấm điểm tin nóng
_NONG = [
    # (tên, regex, điểm)
    ("phong tên lửa/có người lái", r"\b(launch(es|ed|ing)?|liftoff|lift-off|blast(s|ed)? off|splashdown|docking|crewed|astronauts? (launch|arriv|return)|crew-\d+|artemis|starship|spacewalk)\b", 3),
    ("lần đầu/kỷ lục", r"\b(first[- ]ever|first[- ]time|the first (image|photo|detection|direct)|first images?|record[- ](breaking|high|low|setting)|historic|never before|unprecedented|largest ever|oldest ever)\b", 3),
    ("núi lửa phun", r"\b(volcan\w*)\b.{0,80}\b(erupt\w*|eruption)|\b(erupt\w*|eruption)\b.{0,80}\bvolcan\w*", 4),
    ("bão mạnh", r"\b(category (3|4|5)|super typhoon|major hurricane|intense tropical cyclone|very intense)\b", 3),
    ("công bố trên Nature/Science", r"\b(published\b.{0,40}\bin (the journal )?(nature|science)\b|journal (nature|science)\b|in nature astronomy|in science advances)", 3),
]


def cham_diem(tin: dict) -> tuple[int, list[str]]:
    """Điểm tin nóng theo dac_ta/nguon_tin.md. Động đất: M ≥ 6.5 = 5 điểm (M6-6.5 = 2)."""
    diem, ly_do = 0, []
    if tin.get("mag"):
        if tin["mag"] >= 6.5:
            diem, ly_do = diem + 5, ly_do + [f"động đất M{tin['mag']}"]
        elif tin["mag"] >= 6:
            diem, ly_do = diem + 2, ly_do + [f"động đất M{tin['mag']}"]
    van = f"{tin['tieu_de']}. {tin.get('tom_tat', '')} {(tin.get('van_ban') or '')[:600]}"
    for ten, mau, d in _NONG:
        if re.search(mau, van, re.I | re.S):
            # tiêu đề khớp thì chắc hơn: +1
            tang = 1 if re.search(mau, tin["tieu_de"], re.I) else 0
            diem += d + tang
            ly_do.append(ten)
    return diem, ly_do


def so_sanh_tin(a: dict) -> tuple:
    return (-a.get("diem", 0), a["ngay"])
