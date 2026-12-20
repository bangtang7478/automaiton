"""Dữ kiện từ Wikipedia tiếng Anh: văn bản theo mục, toạ độ các địa danh được nhắc tới, ảnh trong trang.

Văn bản chỉ dùng làm nguồn dữ kiện (kịch bản viết lại hoàn toàn); trang và số phiên bản được lưu nội bộ để tra lại."""
from __future__ import annotations

import logging
import re

from kenh_chung import nguon_media

log = logging.getLogger("kenh_lich_su.nguon")
API = "https://en.wikipedia.org/w/api.php"
_BO_MUC = re.compile(r"^(see also|notes?|references|citations|sources|bibliography|further reading|external links|footnotes|gallery|"
                     r"etymology|name|names|terminology|in popular culture|popular culture|cultural depictions|in fiction|filmography|"
                     r"works cited|primary sources|historiography|genealogy|family tree|ancestry|issue|honou?rs|awards|chronology|timeline)\b", re.I)


def _goi(cfg: dict, **tham_so) -> dict:
    tham_so = {"action": "query", "format": "json", "formatversion": 2, "redirects": 1, **tham_so}
    return nguon_media.http_get(API, cfg, params=tham_so).json()


def tach_muc(van_ban: str) -> list[dict]:
    """Văn bản extracts (== Mục ==) -> [{"ten","cap","chu"}]; mục đầu là đoạn mở bài (ten=""). Bỏ mục tham khảo, từ nguyên..."""
    kq, ten, cap, chu, bo_cap = [], "", 1, [], 99

    def dong_lai():
        t = "\n".join(x for x in chu if x.strip()).strip()
        if t and bo_cap == 99:
            kq.append({"ten": ten, "cap": cap, "chu": t})
    for d in van_ban.splitlines():
        m = re.match(r"^(={2,6})\s*(.+?)\s*\1$", d.strip())
        if not m:
            chu.append(re.sub(r"\s+", " ", d))
            continue
        dong_lai()
        ten, cap, chu = m.group(2), len(m.group(1)), []
        if cap <= bo_cap:
            bo_cap = cap if _BO_MUC.match(ten) else 99
    dong_lai()
    return kq


def lay_trang(cfg: dict, ten: str) -> dict:
    """{"ten","muc","chu","phien_ban"}; ném ValueError nếu trang không có."""
    r = _goi(cfg, prop="extracts|revisions|pageprops", explaintext=1, exsectionformat="wiki", rvprop="ids", titles=ten)
    p = (r.get("query", {}).get("pages") or [{}])[0]
    if p.get("missing") or not p.get("extract") or "disambiguation" in p.get("pageprops", {}):
        raise ValueError(f"Wikipedia không có trang '{ten}' (hoặc là trang định hướng)")
    muc = tach_muc(p["extract"])
    return {"ten": p["title"], "muc": muc, "chu": "\n".join(m["chu"] for m in muc),
            "phien_ban": (p.get("revisions") or [{}])[0].get("revid")}


def toa_do_lien_ket(cfg: dict, ten: str) -> dict[str, tuple[float, float]]:
    """{tên địa danh: (vĩ độ, kinh độ)} của mọi trang được liên kết trong bài có toạ độ. Bỏ phần phân biệt trong ngoặc."""
    kq: dict[str, tuple[float, float]] = {}
    tiep: dict = {}
    for _ in range(12):
        r = _goi(cfg, generator="links", gplnamespace=0, gpllimit=500, prop="coordinates", colimit=500, titles=ten, **tiep)
        for p in r.get("query", {}).get("pages", []):
            c = (p.get("coordinates") or [None])[0]
            if c:
                ngan = re.split(r" \(|, ", p["title"])[0]
                if len(ngan) >= 3:
                    kq.setdefault(ngan, (c["lat"], c["lon"]))
        tiep = {k: v for k, v in (r.get("continue") or {}).items()}
        if not tiep:
            break
    return kq


def anh_trong_trang(cfg: dict, ten: str) -> list[dict]:
    """Ảnh của bài viết có giấy phép PD/CC0, cùng dạng kết quả với nguon_media.tim_wikimedia."""
    r = _goi(cfg, generator="images", gimlimit=200, prop="imageinfo", iiprop="url|size|mime|extmetadata", iiurlwidth=1920, titles=ten)
    kq = []
    for p in r.get("query", {}).get("pages", []):
        ii = (p.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata") or {}
        if ii.get("mime") not in ("image/jpeg", "image/png") or not nguon_media.giay_phep_cong_cong(meta):
            continue
        kq.append({"nguon": "wikimedia", "id": p["title"], "tieu_de": p["title"].removeprefix("File:"),
                   "mo_ta": re.sub(r"<[^>]+>", "", str((meta.get("ImageDescription") or {}).get("value", "")))[:500],
                   "tac_gia": re.sub(r"<[^>]+>", "", str((meta.get("Artist") or {}).get("value", ""))), "loai": "image",
                   "url_tai": ii.get("thumburl") if ii.get("width", 0) > 1920 else ii.get("url"), "url_goc": ii.get("url"),
                   "rong": ii.get("width"), "cao": ii.get("height"), "trang": ii.get("descriptionurl", ""),
                   "giay_phep": str((meta.get("LicenseShortName") or {}).get("value", ""))})
    return kq


def lay_tu_lieu(cfg: dict, tap: dict) -> dict:
    """Gom mọi trang của một tập: {"trang":[...], "muc":[...], "chu": toàn văn để kiểm định, "dia_danh": {...}}."""
    trang, dia = [], {}
    for ten in tap["trang"]:
        t = lay_trang(cfg, ten)
        trang.append(t)
        try:
            for k, v in toa_do_lien_ket(cfg, t["ten"]).items():
                dia.setdefault(k, v)
        except Exception as e:  # noqa: BLE001
            log.warning("Không lấy được toạ độ từ '%s': %s", ten, e)
    return {"trang": trang, "muc": [m for t in trang for m in t["muc"]], "chu": "\n".join(t["chu"] for t in trang), "dia_danh": dia}
