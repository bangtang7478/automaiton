"""Tải dữ liệu sự kiện tự nhiên từ nguồn chính phủ Mỹ (phạm vi công cộng): USGS, NASA EONET, NOAA NHC.

Mỗi sự kiện chuẩn hoá thành dict:
  id        "usgs:<id>" | "eonet:<id>" | "nhc:<atcf hoặc tên>"
  loai      quake | volcano | wildfire | storm | flood | landslide
  ten       tiêu đề ngắn của sự kiện
  lat, lon  toạ độ (độ)
  gio       "YYYY-MM-DDTHH:MM:SSZ" (UTC) — thời điểm sự kiện / quan sát mới nhất
  mag, kieu_mag, do_sau (km)   chỉ động đất
  vi_tri    chuỗi vị trí gốc, vd "52 km ENE of Ossora, Russia" (động đất)
  gia_tri, don_vi   độ lớn khác: gió (knots), diện tích cháy (acres)...
  diem      điểm quan trọng (tính ở su_kien.py)
  url       trang sự kiện chính thức (dùng làm khoá chống làm lại)
  nguon     "USGS" | "NASA EONET" | "NOAA NHC"
  them      dict dữ kiện phụ (tsunami, alert, sig, felt...)
"""
from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

import requests

from kenh_chung import nguon_media

log = logging.getLogger("kenh_trai_dat.nguon")

LOAI_EONET = {"earthquakes": "quake", "volcanoes": "volcano", "wildfires": "wildfire", "severeStorms": "storm",
              "floods": "flood", "landslides": "landslide"}
NS_NHC = "https://www.nhc.noaa.gov"


def lay(url: str, cfg: dict) -> requests.Response:
    """GET có User-Agent đúng quy định; lỗi mạng ném requests.RequestException (hàm này được test mock)."""
    return nguon_media.http_get(url, cfg, timeout=float(cfg.get("nguon", {}).get("gio_cho_tai", 40)), so_lan=3)


def _iso(ms: float) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def phan_tich_usgs(d: dict) -> list[dict]:
    """GeoJSON feed của USGS -> danh sách sự kiện động đất."""
    ra = []
    for f in d.get("features", []):
        p, g = f.get("properties", {}), f.get("geometry") or {}
        co = g.get("coordinates") or []
        if len(co) < 3 or p.get("mag") is None or p.get("type", "earthquake") != "earthquake":
            continue
        ra.append({"id": "usgs:" + f["id"], "loai": "quake", "ten": p.get("title") or f"M {p['mag']} - {p.get('place', '')}",
                   "lat": float(co[1]), "lon": float(co[0]), "gio": _iso(p["time"]), "mag": float(p["mag"]),
                   "kieu_mag": p.get("magType") or "", "do_sau": float(co[2]), "vi_tri": p.get("place") or "",
                   "diem": 0.0, "url": p.get("url") or f"https://earthquake.usgs.gov/earthquakes/eventpage/{f['id']}",
                   "nguon": "USGS",
                   "them": {"tsunami": int(p.get("tsunami") or 0), "alert": p.get("alert"), "sig": int(p.get("sig") or 0),
                            "felt": p.get("felt"), "status": p.get("status")}})
    return ra


def phan_tich_eonet(d: dict) -> list[dict]:
    """EONET v3 -> sự kiện (bỏ loại không hỗ trợ; lấy điểm quan sát mới nhất dạng Point)."""
    ra = []
    for e in d.get("events", []):
        loai = next((LOAI_EONET[c["id"]] for c in e.get("categories", []) if c.get("id") in LOAI_EONET), None)
        diem = [g for g in e.get("geometry", []) if g.get("type") == "Point" and len(g.get("coordinates") or []) >= 2]
        if not loai or not diem:
            continue
        g = max(diem, key=lambda x: x["date"])
        gt = g.get("magnitudeValue")
        nguon = ", ".join(sorted({s.get("id", "") for s in e.get("sources", []) if s.get("id")}))
        ra.append({"id": "eonet:" + e["id"], "loai": loai, "ten": e["title"].strip(), "lat": float(g["coordinates"][1]),
                   "lon": float(g["coordinates"][0]), "gio": g["date"][:19] + "Z", "gia_tri": float(gt) if gt is not None else None,
                   "don_vi": g.get("magnitudeUnit") or "", "diem": 0.0,
                   "url": e.get("link") or f"https://eonet.gsfc.nasa.gov/api/v3/events/{e['id']}", "nguon": "NASA EONET",
                   "them": {"nguon_goc": nguon, "so_quan_sat": len(diem), "dong_cua": e.get("closed")}})
    return ra


def _so(s: str | None) -> float | None:
    m = re.search(r"-?\d+(?:\.\d+)?", s or "")
    return float(m.group(0)) if m else None


def phan_tich_nhc(xml: str, bay_gio: datetime | None = None) -> list[dict]:
    """RSS của NHC -> các bão đang hoạt động (phần tử <nhc:Cyclone>). Không có bão thì trả [].
    Cấu trúc theo tài liệu NHC: center "lat, lon", type, name, wind (mph), pressure, movement, headline."""
    try:
        goc = ET.fromstring(xml)
    except ET.ParseError:
        return []
    bay_gio = bay_gio or datetime.now(timezone.utc)
    ra = []
    for it in goc.iter("item"):
        cy = it.find(f"{{{NS_NHC}}}Cyclone")
        if cy is None:
            continue
        g = lambda k: (cy.findtext(f"{{{NS_NHC}}}{k}") or "").strip()
        ten, loai_bao, centre = g("name"), g("type"), g("center")
        m = re.match(r"\s*(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)", centre)
        if not (ten and m):
            continue
        mph = _so(g("wind"))
        ra.append({"id": "nhc:" + (g("atcf") or ten).lower(), "loai": "storm", "ten": f"{loai_bao} {ten}".strip(),
                   "lat": float(m.group(1)), "lon": float(m.group(2)), "gio": bay_gio.strftime("%Y-%m-%dT%H:%M:%SZ"),
                   "gia_tri": round(mph / 1.15078, 0) if mph else None, "don_vi": "kts", "diem": 0.0,
                   "url": (it.findtext("link") or "https://www.nhc.noaa.gov/").strip(), "nguon": "NOAA NHC",
                   "them": {"kieu_bao": loai_bao, "ten_bao": ten, "gio_mph": mph, "ap_suat": g("pressure"), "di_chuyen": g("movement"),
                            "tieu_de": g("headline")}})
    return ra


def thu_thap(cfg: dict) -> tuple[list[dict], dict]:
    """Tải mọi nguồn; một nguồn lỗi thì ghi nhận và bỏ qua nguồn đó. Trả về (sự kiện, {nguồn: "ok"|lỗi})."""
    n = cfg["nguon"]
    ra, tinh_trang = {}, {}

    def lam(ten, url, ham, json_=True):
        try:
            r = lay(url, cfg)
            for e in ham(r.json() if json_ else r.text):
                ra.setdefault(e["id"], e)
            tinh_trang[ten] = "ok"
        except (requests.RequestException, ValueError, KeyError) as e:
            log.warning("Nguồn %s lỗi: %s", ten, e)
            tinh_trang[ten] = f"loi: {type(e).__name__}"
    lam("usgs_quan_trong", n["usgs_quan_trong"], phan_tich_usgs)
    lam("usgs_ngay", n["usgs_ngay"], phan_tich_usgs)
    lam("eonet", n["eonet"], phan_tich_eonet)
    daco = set()
    for k in ("nhc", "nhc_dong"):
        if n.get(k):
            lam(k, n[k], phan_tich_nhc, json_=False)
    # NHC trùng bão đã có trong EONET (cùng tên) thì giữ bản NHC (chính thức hơn) và bỏ bản EONET
    ten_nhc = {e["them"]["ten_bao"].lower() for e in ra.values() if e["id"].startswith("nhc:")}
    for i in [i for i, e in ra.items() if e["id"].startswith("eonet:") and e["loai"] == "storm"
              and any(t in e["ten"].lower() for t in ten_nhc)]:
        daco.add(i)
        del ra[i]
    return list(ra.values()), tinh_trang
