"""Nguồn cảnh báo lừa đảo chính thống của Mỹ: FTC Consumer Alerts, FBI IC3 PSA, CISA, CFPB, SEC, FBI. Kiểm feed 18/12/2026.

Feed đang chạy (kiểm bằng requests):
  FTC Consumer Alerts   https://consumer.ftc.gov/blog/rss                       (link trong feed bọc thẻ <a>, đã làm sạch ở _sach_url)
  FTC Press Releases    https://www.ftc.gov/feeds/press-release-consumer-protection.xml  (chỉ lấy bài nói về lừa đảo)
  FBI IC3 PSA           https://www.ic3.gov/PSA/RSS                              (bỏ bài nhắm cơ quan nhà nước, hạ tầng, bầu cử)
  FBI news              https://www.fbi.gov/feeds/national-press-releases/rss.xml (lọc từ khoá lừa đảo)
  CISA news             https://www.cisa.gov/news.xml                           (lọc: chỉ bài hướng tới người dùng phổ thông)
  CFPB newsroom         https://www.consumerfinance.gov/about-us/newsroom/feed/  (lọc từ khoá lừa đảo)
  SEC press releases    https://www.sec.gov/news/pressreleases.rss               (lọc: chỉ bài nói về lừa đảo nhà đầu tư)
Feed chết hoặc chặn truy cập tự động (ghi chú, không dùng):
  https://consumer.ftc.gov/consumer-alerts/feed  404 (đường dẫn đúng là /blog/rss)
  FCC (fcc.gov/news-events/rss, /headlines/rss)  403 chặn bot
  SEC/investor.gov Investor Alerts (/investor/alerts/ia_rss.xml, /rss/investor/alerts)  404 hoặc 403
  CISA current-activity.xml, cybersecurity-advisories/all.xml  chạy nhưng chỉ có lỗ hổng kỹ thuật cho doanh nghiệp: không dùng
  CISA tips.xml  trả HTML, không phải RSS
Chỉ lấy dữ kiện bằng chữ; không lấy ảnh hay logo.
"""
from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from urllib.parse import unquote

import requests

from kenh_chung import rss

log = logging.getLogger("kenh_lua_dao.nguon")
UA = "Mozilla/5.0 (compatible; KenhLuaDao/1.0; {email})"

NGUON_RSS = [
    {"ten": "FTC", "nhom": "ftc", "rss": "https://consumer.ftc.gov/blog/rss", "loc": "ftc_canh_bao"},
    {"ten": "FTC", "nhom": "ftc_bao_chi", "rss": "https://www.ftc.gov/feeds/press-release-consumer-protection.xml", "loc": "lua_dao"},
    {"ten": "FBI IC3", "nhom": "ic3", "rss": "https://www.ic3.gov/PSA/RSS", "loc": "ic3"},
    {"ten": "FBI", "nhom": "fbi", "rss": "https://www.fbi.gov/feeds/national-press-releases/rss.xml", "loc": "lua_dao"},
    {"ten": "CISA", "nhom": "cisa", "rss": "https://www.cisa.gov/news.xml", "loc": "cisa"},
    {"ten": "CFPB", "nhom": "cfpb", "rss": "https://www.consumerfinance.gov/about-us/newsroom/feed/", "loc": "lua_dao"},
    {"ten": "SEC", "nhom": "sec", "rss": "https://www.sec.gov/news/pressreleases.rss", "loc": "lua_dao"},
]
FEED_CHET = [
    ("https://consumer.ftc.gov/consumer-alerts/feed", "404, dùng /blog/rss"),
    ("https://www.fcc.gov/news-events/rss", "403 chặn truy cập tự động"),
    ("https://www.sec.gov/investor/alerts/ia_rss.xml", "404"),
    ("https://www.investor.gov/news-alerts/investor-alerts-bulletins/rss", "403"),
    ("https://www.cisa.gov/uscert/ncas/tips.xml", "không phải RSS"),
]

_LUA = re.compile(r"\b(scams?|scammers?|fraud\w*|phish\w*|smish\w*|impersonat\w*|imposters?|spoof\w*|fake|fictitious|swindl\w*|deceptive|bogus|"
                  r"identity theft|sextortion|extortion|romance|grandparent|tech support|ponzi|pig butcher\w*)\b", re.I)
_CANH_BAO_FTC = re.compile(r"\b(scams?|scammers?|fraud\w*|phish\w*|impersonat\w*|imposters?|spoof\w*|fake|text|texts|calls?|emails?|identity theft|hack\w*|"
                           r"warning|alert|steer clear|spot|avoid|watch out|don'?t pay|unexpected|probably|too good|refund|account)\b", re.I)
_BO_FTC = re.compile(r"\b(klarna|settlement|alleges|lawsuit|sues?|refunds? (checks|available)|claims process|rule on|comment|rulemaking|workshop|"
                     r"eligible for a refund|proposed order)\b", re.I)
_BO_IC3 = re.compile(r"\b(north korea\w*|russian|gru\b|china|chinese government|election (officials|workers|and campaign)|midterm election officials|"
                     r"ransomware|vulnerabilit\w*|critical infrastructure|water and wastewater|router\w*|stix|swatting|white powder|state actors?|"
                     r"intelligence services|data extortion|blockchain|cargo theft|proxy networks|mobile apps in the united states|learning management|"
                     r"phishing-as-a-service|access tokens|corporate executives|business email compromise)\b", re.I)
_CISA_PHO_THONG = re.compile(r"\b(scam\w*|phish\w*|passwords?|multifactor|mfa|stay safe|online safety|holiday|shopping|smishing|social engineering|"
                             r"consumers?|families|older adults|seniors|kids|students|identity|hacked)\b", re.I)


def _headers(cfg: dict) -> dict:
    return {"User-Agent": UA.format(email=cfg["chung"]["email_lien_he"])}


def _sach_url(url: str) -> str:
    """Feed FTC bọc link trong thẻ <a href="...">view</a> (đã mã hoá %3C...): lấy link thật."""
    u = unquote(url)
    m = re.search(r'href="(https?://[^"]+)"', u)
    return (m.group(1) if m else u).split("#")[0].strip()


def dat_yeu_cau(t: dict, loc: str) -> bool:
    """Bài này có phải cảnh báo hướng tới người dùng phổ thông không (theo bộ lọc của nguồn)."""
    tieu_de, tom = t["tieu_de"], (t.get("tom_tat") or "")[:400]
    van = tieu_de + " " + tom
    if loc == "ftc_canh_bao":
        return bool(_LUA.search(van) or _CANH_BAO_FTC.search(tieu_de)) and not _BO_FTC.search(tieu_de)
    if loc == "ic3":
        return not _BO_IC3.search(van) and bool(_LUA.search(van))
    if loc == "cisa":
        return bool(_CISA_PHO_THONG.search(van)) and not re.search(r"\b(known exploited|advisory|vulnerabilit\w*|ics|industrial control|release|appoint\w*|director)\b", tieu_de, re.I)
    return bool(_LUA.search(tieu_de)) and not _BO_IC3.search(tieu_de)


def _doc_mot(cfg: dict, n: dict, gio: float, bay_gio: datetime | None) -> list[dict]:
    r = requests.get(n["rss"], headers=_headers(cfg), timeout=30)
    r.raise_for_status()
    ds = rss.phan_tich_feed(r.content, n["ten"], gio, bay_gio)
    ra = []
    for t in ds:
        t["url"] = _sach_url(t["url"])
        t["nhom"] = n["nhom"]
        if t["url"].startswith("http") and dat_yeu_cau(t, n.get("loc", "lua_dao")):
            ra.append(t)
    return ra


def thu_thap(cfg: dict, bay_gio: datetime | None = None, nguon: list[dict] | None = None, gio: float | None = None) -> list[dict]:
    """Mọi cảnh báo trong `[tin] gio_toi_da` giờ, bỏ trùng url. Một nguồn chết không làm hỏng cả lượt."""
    gio = gio or cfg["tin"]["gio_toi_da"]

    def doc(n):
        try:
            return _doc_mot(cfg, n, gio, bay_gio)
        except Exception as e:  # noqa: BLE001
            log.warning("Nguồn %s lỗi: %s", n.get("ten"), str(e)[:120])
            return []
    with ThreadPoolExecutor(4) as p:
        ds = [t for k in p.map(doc, nguon if nguon is not None else NGUON_RSS) for t in k]
    thay, kq = set(), []
    for t in sorted(ds, key=lambda x: x["ngay"], reverse=True):
        khoa = t["url"].split("?")[0].rstrip("/").lower()
        if khoa in thay:
            continue
        thay.add(khoa)
        kq.append(t)
    return kq


def kiem_feed(cfg: dict) -> list[dict]:
    """Kiểm từng nguồn: [{"ten","url","ok","so_tin_72h","loi"}]. Chạy: `python -m kenh_lua_dao.kiem_feed`."""
    kq = []
    for n in NGUON_RSS:
        d = {"ten": n["ten"], "url": n["rss"], "ok": False, "so_tin_72h": 0, "loi": ""}
        try:
            d["so_tin_72h"] = len(_doc_mot(cfg, n, 72, None))
            d["ok"] = True
        except Exception as e:  # noqa: BLE001
            d["loi"] = str(e)[:150]
        kq.append(d)
    return kq


# ---------------------------------------------------------------- văn bản trang nguồn
_RAC = re.compile(r"(official website of the united states|here'?s how you know|the \.gov means|federal government websites often end|the site is secure|"
                  r"https:// ensures|archived content|in an effort to keep cisa\.gov|audio description|skip to|sign up|subscribe|newsletter|"
                  r"return to top|share this|tweet|print|cookies?|all rights reserved|report a scam|back to top|get consumer alerts|report to the ftc)", re.I)


def _rut_ftc(html: str) -> str:
    """Trang consumer.ftc.gov: lấy khối nội dung chính (trang có nhiều khối 'bài mới' lẫn vào, trafilatura hay lấy nhầm)."""
    import lxml.html as LH
    doc = LH.fromstring(html)
    main = doc.xpath('//*[contains(@class,"main-content")]') or [doc]
    body = main[0].xpath('.//*[contains(@class,"field--name-body")]')
    if not body:
        return ""
    ds = []
    for el in body[0].iter("p", "li", "h2", "h3"):
        t = " ".join(el.text_content().split())
        if t:
            ds.append(("- " if el.tag == "li" else "") + t)
    return "\n".join(ds)


def lam_sach(vb: str) -> str:
    return "\n".join(d for d in vb.split("\n") if d.strip() and not (_RAC.search(d) and len(d) < 260)).strip()


def lay_van_ban(url: str, cfg: dict) -> str:
    """Văn bản trang nguồn, đã bỏ dòng thừa (menu, thông báo .gov, mời đăng ký)."""
    r = requests.get(url, headers=_headers(cfg), timeout=30)
    r.raise_for_status()
    html = r.content.decode("utf-8", "replace") if b"utf-8" in r.content[:4000].lower() else r.text
    vb = ""
    if "consumer.ftc.gov" in url:
        try:
            vb = _rut_ftc(html)
        except Exception as e:  # noqa: BLE001
            log.warning("Rút trang FTC lỗi: %s", str(e)[:100])
    if len(vb) < 300:
        vb = rss.noi_dung_bai(url, cfg, html_san=html)
    return lam_sach(vb)


def van_ban_nhieu(urls: list[str], cfg: dict, toi_da_ky_tu: int = 9000) -> str:
    """Ghép văn bản của 1-2 trang nguồn (trang đầu ưu tiên). Trang không đọc được thì bỏ qua."""
    ra = []
    for u in urls[:2]:
        try:
            vb = lay_van_ban(u, cfg)
        except Exception as e:  # noqa: BLE001
            log.warning("Không đọc được %s: %s", u, str(e)[:100])
            continue
        if len(vb) >= 300:
            ra.append(vb[: toi_da_ky_tu // 2 + 1500 if len(urls) > 1 else toi_da_ky_tu])
    return "\n\n".join(ra)[:toi_da_ky_tu]
