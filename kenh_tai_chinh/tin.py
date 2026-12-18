"""Săn tin tài chính ảnh hưởng tới túi tiền người Mỹ (lãi suất, giá cả, thuế, việc làm, nhà, nợ). Kiểm nguồn 18/12/2026.

Quy tắc nguồn: thông báo gốc (Fed) hoặc tin thẳng của một báo lớn ("lon") thì một nguồn là đủ; trang mẹo, blog ("blog") phải có thêm nguồn khác cùng đưa.
Không dùng BBC (chủ yếu tin Anh). Bị chặn truy cập tự động (tôn trọng, không dùng): BLS, SSA, FTC, AP, CNBC, Investopedia, USA Today. Trang có paywall chỉ dùng tiêu đề để đếm nguồn.
Chỉ lấy dữ kiện bằng chữ; không dùng ảnh, logo của báo.
"""
from __future__ import annotations

import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import requests

from kenh_chung import rss

log = logging.getLogger("kenh_tai_chinh.tin")
UA = "Mozilla/5.0 (compatible; KenhTaiChinh/1.0; {email})"

NGUON_RSS = [
    {"ten": "Federal Reserve", "nhom": "goc", "rss": "https://www.federalreserve.gov/feeds/press_all.xml", "doc": True},
    {"ten": "CBS News", "nhom": "lon", "rss": "https://www.cbsnews.com/latest/rss/moneywatch", "doc": True},
    {"ten": "NPR", "nhom": "lon", "rss": "https://feeds.npr.org/1006/rss.xml", "doc": True},
    {"ten": "Fox Business", "nhom": "lon", "rss": "https://moxie.foxbusiness.com/google-publisher/latest.xml", "doc": True},
    {"ten": "Washington Post", "nhom": "lon", "rss": "https://feeds.washingtonpost.com/rss/business", "doc": True},
    {"ten": "Kiplinger", "nhom": "blog", "rss": "https://www.kiplinger.com/feed/all", "doc": True},
    {"ten": "NerdWallet", "nhom": "blog", "rss": "https://www.nerdwallet.com/blog/feed/", "doc": True},
    {"ten": "Money Talks News", "nhom": "blog", "rss": "https://www.moneytalksnews.com/feed/", "doc": True},
    {"ten": "New York Times", "nhom": "lon", "rss": "https://rss.nytimes.com/services/xml/rss/nyt/Business.xml", "doc": False},
    {"ten": "New York Times", "nhom": "lon", "rss": "https://rss.nytimes.com/services/xml/rss/nyt/YourMoney.xml", "doc": False},
    {"ten": "MarketWatch", "nhom": "lon", "rss": "https://feeds.content.dowjones.io/public/rss/mw_topstories", "doc": False},
    {"ten": "MarketWatch", "nhom": "lon", "rss": "https://feeds.content.dowjones.io/public/rss/mw_bulletins", "doc": False},
]

# Chuyện chạm vào túi tiền
_TUI_TIEN = re.compile(
    r"\b(interest rates?|rate (cut|hike)s?|fomc|federal funds|monetary policy|fed (chair|officials?|governor|cuts?|holds?|raises?)|inflation|cpi|consumer prices?|prices?|gas prices?|grocer\w*|egg prices|"
    r"mortgages?|home ?(prices|sales|buyers?|insurance)|rents?|housing|jobs? report|unemployment|jobless|layoffs?|paychecks?|wages?|minimum wage|raises?|"
    r"taxe?s?|irs|refunds?|social security|medicare|benefits|401\(?k\)?|ira|retirement|savings?|credit cards?|credit scores?|student loans?|debt|"
    r"car (loans?|prices|insurance)|insurance premiums?|tariffs?|shutdown|stimulus|snap|food stamps|bank fees|overdraft|recession|consumer spending|holiday spending)\b", re.I)
# Không phải tin: mẹo, quảng cáo, so sánh sản phẩm, chứng khoán từng mã
_BO = re.compile(r"\b(best .{0,30}(cards?|accounts?|rates?|for)|deals?|review|how to|tips|ways to|guide|quiz|podcast|newsletter|sponsored|opinion|op-ed|"
                 r"stocks? to (buy|watch)|price target|earnings (call|preview)|shares (jump|fall|rise|sink|soar)|crypto\w*|bitcoin|horoscope|recipe|"
                 r"\d+ (things|ways|tips|reasons|best))\b", re.I)
_CA_NHAN = re.compile(r"^(my|i|i'm|i've|we|we're|she|he|asked on reddit|dear)\b|\b(uk|u\.k\.|britain|british|england|scotland|wales|europe\w*|eurozone|ecb|bank of england|chancellor|pm's|nhs|canada|australia|china's|japan's|india's)\b", re.I)
_NHAY_CAM = re.compile(r"\b(suicide|murder\w*|kill\w*|dead|deaths?|died|shooting|sexual\w*|abortion|gaza|israel\w*|hamas|terror\w*|democrat\w*|republican\w*|gop|trump\w*|biden|harris|vance|partisan|blue state|red state|turns? (blue|red)|mayor|governor|senator|election\w*|campaign\w*|tariff\w*)\b", re.I)
_DUNG = set("""the a an of in on at to for from with by and or as is are was were be been has have had will would can could may might its it this that these those their his her
our your you we they he she into over under new now how why what when where who which than more most after before about just out up down off not no says say said report reports
amid via here there all some first last next year years day days week weeks month months today like make makes made could still back also one two three what's here's""".split())


def _headers(cfg: dict) -> dict:
    return {"User-Agent": UA.format(email=cfg["chung"]["email_lien_he"])}


def tu_khoa(s: str) -> set[str]:
    s = s.replace("’", "'").lower()
    return {w[:-1] if w.endswith("s") and len(w) > 4 else w for w in re.findall(r"[a-z0-9][a-z0-9'.\-]*[a-z0-9]|\d", s) if w not in _DUNG and len(w) > 2}


def la_tin(t: dict) -> bool:
    van = t["tieu_de"] + ("" if t.get("nhom") == "goc" else " " + (t.get("tom_tat") or "")[:200])     # thông báo gốc: chỉ xét tiêu đề
    return bool(_TUI_TIEN.search(van)) and not _BO.search(t["tieu_de"]) and not _CA_NHAN.search(t["tieu_de"]) and not _NHAY_CAM.search(van)


def thu_thap(cfg: dict, bay_gio: datetime | None = None, nguon: list[dict] | None = None) -> list[dict]:
    """Bài trong `[tin] gio_toi_da` giờ, đúng ngách, bỏ trùng url."""
    def doc(n):
        try:
            r = requests.get(n["rss"], headers=_headers(cfg), timeout=30)
            r.raise_for_status()
            ds = rss.phan_tich_feed(r.content, n["ten"], cfg["tin"]["gio_toi_da"], bay_gio)
            for t in ds:
                t.update(nhom=n["nhom"], doc_duoc=n["doc"])
            return ds
        except Exception as e:  # noqa: BLE001
            log.warning("Nguồn %s lỗi: %s", n["ten"], str(e)[:120])
            return []
    with ThreadPoolExecutor(6) as p:
        ds = [t for k in p.map(doc, nguon if nguon is not None else NGUON_RSS) for t in k]
    thay, kq = set(), []
    for t in sorted(ds, key=lambda x: x["ngay"], reverse=True):
        k = t["url"].split("?")[0].rstrip("/").lower()
        if t["url"] and k not in thay and la_tin(t):
            thay.add(k); kq.append(t)
    return kq


def gom_cum(ds: list[dict], nguong: float = .34) -> list[list[dict]]:
    """Gộp bài cùng một chuyện theo độ trùng từ khoá của tiêu đề (+ đầu tóm tắt)."""
    kw = [tu_khoa(t["tieu_de"] + " " + (t.get("tom_tat") or "")[:160]) for t in ds]
    cum: list[list[int]] = []
    for i in range(len(ds)):
        for c in cum:
            if max(len(kw[i] & kw[j]) / max(1, min(len(kw[i]), len(kw[j]))) for j in c) >= nguong and len(kw[i] & set().union(*(kw[j] for j in c))) >= 3:
                c.append(i); break
        else:
            cum.append([i])
    return [[ds[i] for i in c] for c in cum]


def ung_vien(ds: list[dict]) -> list[dict]:
    """Chuyện đạt quy tắc nguồn, điểm cao trước. Mỗi mục: bài chính (đọc được) + `cum` + `diem`."""
    ra = []
    for c in gom_cum(ds):
        bao = {t["nguon"] for t in c}
        if not (any(t["nhom"] in ("goc", "lon") for t in c) or len(bao) >= 2):
            continue
        if len(bao) < 2 and not any(t["nhom"] == "goc" for t in c) and not _TUI_TIEN.search(c[0]["tieu_de"]):
            continue                                       # một báo đưa: tiêu đề phải nói thẳng chuyện tiền của người xem
        doc = [t for t in c if t["doc_duoc"]]
        if not doc:
            continue
        chinh = max(doc, key=lambda t: (t["nhom"] == "goc", len(t.get("tom_tat") or "")))
        diem = len(bao) * 2 + (3 if any(t["nhom"] == "goc" for t in c) else 0) + (1 if any(t["nhom"] == "lon" for t in c) else 0) + len(_TUI_TIEN.findall(chinh["tieu_de"]))
        ra.append({**chinh, "cum": c, "diem": diem})
    return sorted(ra, key=lambda x: -x["diem"])


_RAC = re.compile(r"(sign up|subscribe|newsletter|read more|related|image credit|photo by|getty images|affiliate|advertis|all rights reserved|click here|follow us|share this|"
                  r"we may earn|commission|this article|editorial)", re.I)


def van_ban(cfg: dict, tin: dict) -> str:
    """Chữ của tối đa 3 bài đọc được trong cụm, mỗi nguồn một bài, có nhãn [Nguồn]. Rỗng nếu không đọc được bài nào."""
    phan, co = [], set()
    for t in [tin] + [x for x in tin["cum"] if x is not tin]:
        if not t["doc_duoc"] or t["nguon"] in co or len(phan) >= 3:
            continue
        try:
            r = requests.get(t["url"], headers=_headers(cfg), timeout=30)
            r.raise_for_status()
            vb = rss.noi_dung_bai(t["url"], cfg, html_san=r.content.decode("utf-8", "replace"))
        except Exception as e:  # noqa: BLE001
            log.warning("Không đọc được %s: %s", t["url"], str(e)[:100])
            continue
        vb = "\n".join(d for d in vb.split("\n") if not (_RAC.search(d) and len(d) < 260)).strip()
        if len(vb) >= 500:
            co.add(t["nguon"]); phan.append(f"[{t['nguon']}] {t['tieu_de']}\n{vb[:3500]}")
    return "\n\n".join(phan)
