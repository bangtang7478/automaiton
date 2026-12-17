"""Săn tin AI, công nghệ, an ninh mạng: thông báo gốc của hãng ("hang") và báo công nghệ ("bao"). Kiểm 17/12/2026.

Không có RSS chính thức: Anthropic, Intel. Từ chối truy cập tự động: Guardian, CNBC, VentureBeat, trang bài của Apple (tôn trọng, không dùng).
Hình của các nguồn này có bản quyền: chỉ lấy dữ kiện bằng chữ, không lấy ảnh hay video.
"""
from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import requests

from kenh_chung import rss

log = logging.getLogger("kenh_tin_cong_nghe.nguon")
UA = "Mozilla/5.0 (compatible; KenhTinCongNghe/1.0; {email})"

NGUON_RSS = [
    {"ten": "OpenAI", "nhom": "hang", "rss": "https://openai.com/news/rss.xml"},
    {"ten": "Google", "nhom": "hang", "rss": "https://blog.google/rss/"},
    {"ten": "Google", "nhom": "hang", "rss": "https://deepmind.google/blog/rss.xml"},
    {"ten": "Google", "nhom": "hang", "rss": "https://security.googleblog.com/feeds/posts/default"},
    {"ten": "NVIDIA", "nhom": "hang", "rss": "https://nvidianews.nvidia.com/releases.xml"},
    {"ten": "Microsoft", "nhom": "hang", "rss": "https://blogs.microsoft.com/feed/"},
    {"ten": "Microsoft", "nhom": "hang", "rss": "https://www.microsoft.com/en-us/security/blog/feed/"},
    {"ten": "Meta", "nhom": "hang", "rss": "https://about.fb.com/news/feed/"},
    {"ten": "TechCrunch", "nhom": "bao", "rss": "https://techcrunch.com/feed/"},
    {"ten": "The Verge", "nhom": "bao", "rss": "https://www.theverge.com/rss/index.xml"},
    {"ten": "Ars Technica", "nhom": "bao", "rss": "https://feeds.arstechnica.com/arstechnica/index"},
    {"ten": "Engadget", "nhom": "bao", "rss": "https://www.engadget.com/rss.xml"},
    {"ten": "Wired", "nhom": "bao", "rss": "https://www.wired.com/feed/rss"},
    {"ten": "The Register", "nhom": "bao", "rss": "https://www.theregister.com/headlines.atom"},
    {"ten": "BBC", "nhom": "bao", "rss": "https://feeds.bbci.co.uk/news/technology/rss.xml"},
    {"ten": "MIT Technology Review", "nhom": "bao", "rss": "https://www.technologyreview.com/feed/"},
    {"ten": "ZDNET", "nhom": "bao", "rss": "https://www.zdnet.com/news/rss.xml"},
    {"ten": "IEEE Spectrum", "nhom": "bao", "rss": "https://spectrum.ieee.org/feeds/feed.rss"},
    {"ten": "BleepingComputer", "nhom": "bao", "rss": "https://www.bleepingcomputer.com/feed/"},
    {"ten": "SecurityWeek", "nhom": "bao", "rss": "https://www.securityweek.com/feed/"},
    {"ten": "The Hacker News", "nhom": "bao", "rss": "https://feeds.feedburner.com/TheHackersNews"},
    {"ten": "Krebs on Security", "nhom": "bao", "rss": "https://krebsonsecurity.com/feed/"},
]


def _headers(cfg: dict) -> dict:
    return {"User-Agent": UA.format(email=cfg["chung"]["email_lien_he"])}


def _doc_mot(cfg: dict, n: dict, gio: float, bay_gio: datetime | None) -> list[dict]:
    r = requests.get(n["rss"], headers=_headers(cfg), timeout=30)
    r.raise_for_status()
    ds = rss.phan_tich_feed(r.content, n["ten"], gio, bay_gio)
    for t in ds:
        t["nhom"] = n["nhom"]
    return ds


def thu_thap(cfg: dict, bay_gio: datetime | None = None, nguon: list[dict] | None = None) -> list[dict]:
    """Mọi bài trong `tin.gio_toi_da` giờ, bỏ trùng url. Một nguồn chết không làm hỏng cả lượt."""
    def doc(n):
        try:
            return _doc_mot(cfg, n, cfg["tin"]["gio_toi_da"], bay_gio)
        except Exception as e:  # noqa: BLE001
            log.warning("Nguồn %s lỗi: %s", n["ten"], str(e)[:120])
            return []
    with ThreadPoolExecutor(6) as p:
        ds = [t for k in p.map(doc, nguon if nguon is not None else NGUON_RSS) for t in k]
    thay, kq = set(), []
    for t in sorted(ds, key=lambda x: x["ngay"], reverse=True):
        khoa = t["url"].split("#")[0].split("?")[0].rstrip("/").lower()
        khoa_td = (t["nguon"], re.sub(r"\W+", "", t["tieu_de"].lower()))
        if not t["url"] or khoa in thay or khoa_td in thay:
            continue
        thay |= {khoa, khoa_td}
        kq.append(t)
    return kq


def kiem_feed(cfg: dict) -> list[dict]:
    """Kiểm từng nguồn: [{"ten","url","ok","so_tin_24h","loi"}]. Chạy: `python -m kenh_tin_cong_nghe.kiem_feed`."""
    kq = []
    for n in NGUON_RSS:
        d = {"ten": n["ten"], "url": n["rss"], "ok": False, "so_tin_24h": 0, "loi": ""}
        try:
            d["so_tin_24h"] = len(_doc_mot(cfg, n, 24, None))
            d["ok"] = True
        except Exception as e:  # noqa: BLE001
            d["loi"] = str(e)[:150]
        kq.append(d)
    return kq


# ---------------------------------------------------------------- văn bản
_RAC = re.compile(r"(sign up|subscribe|newsletter|read more|related (stories|articles)|image credit|photo by|getty images|affiliate|cookies?|advertisement|all rights reserved|"
                  r"click here|register and ask|ask us anything|candid insights|(has|have) (contacted|reached out to) .{0,60}(to ask|for comment)|follow us|follow me|join our|early bird|register now|tickets?|techcrunch event|disrupt 20\d\d|contact this reporter|comments? section|share this)", re.I)


def lay_van_ban(tin: dict, cfg: dict) -> str:
    """Văn bản bài, đã bỏ dòng mời đăng ký, chú thích ảnh, quảng cáo. Đọc byte thô theo utf-8 để không hỏng dấu nháy."""
    r = requests.get(tin["url"], headers=_headers(cfg), timeout=30)
    r.raise_for_status()
    html = r.content.decode("utf-8", "replace") if b"utf-8" in r.content[:4000].lower() else r.text
    vb = rss.noi_dung_bai(tin["url"], cfg, html_san=html)
    return "\n".join(d for d in vb.split("\n") if not (_RAC.search(d) and len(d) < 260) and not d.startswith("- ")).strip()    # dòng "- " là menu hoặc danh sách tin khác


def van_ban_cum(cum: list[dict], chinh: dict, cfg: dict) -> list[dict]:
    """[{"nguon","chu"}] của tối đa 3 bài trong cụm, bài chính trước, mỗi nguồn một bài. Bài không đọc được thì bỏ qua."""
    ra, co = [], set()
    for t in [chinh] + [x for x in sorted(cum, key=lambda x: x["ngay"], reverse=True) if x is not chinh]:
        if t["nguon"] in co or len(ra) >= 3:
            continue
        try:
            vb = lay_van_ban(t, cfg)
        except Exception as e:  # noqa: BLE001
            log.warning("Không đọc được bài %s: %s", t["url"], str(e)[:100])
            continue
        if len(vb) < 400:
            continue
        co.add(t["nguon"])
        ra.append({"nguon": t["nguon"], "chu": vb[:8000]})
    return ra
