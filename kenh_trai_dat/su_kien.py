"""Chấm điểm, gộp, chọn sự kiện; sinh câu số liệu từ DỮ LIỆU (không qua mô hình) và văn bản nguồn cho kiểm định.

Câu số liệu (vị trí, độ lớn, độ sâu) sinh bằng mẫu câu từ đúng các trường dữ liệu nên không thể sai số.
Phần giải thích khoa học do Ollama viết, được kiểm định với `van_ban_nguon`.
"""
from __future__ import annotations

import json
import logging
import math
import re
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path

from kenh_chung import rss

log = logging.getLogger("kenh_trai_dat.su_kien")
KIEN_THUC = Path(__file__).with_name("kien_thuc.json")
THANG = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
HUONG = {"N": "north", "S": "south", "E": "east", "W": "west", "NNE": "north-northeast", "ENE": "east-northeast", "ESE": "east-southeast",
         "SSE": "south-southeast", "SSW": "south-southwest", "WSW": "west-southwest", "WNW": "west-northwest", "NNW": "north-northwest",
         "NE": "northeast", "SE": "southeast", "SW": "southwest", "NW": "northwest"}
LOAI_MAG = {"mww": "moment magnitude", "mwc": "moment magnitude", "mwb": "moment magnitude", "mwr": "moment magnitude", "mw": "moment magnitude",
            "mb": "body-wave magnitude", "ml": "local magnitude", "ms": "surface-wave magnitude", "md": "duration magnitude",
            "mb_lg": "body-wave magnitude", "mi": "moment magnitude", "mh": "moment magnitude"}
TEN_LOAI = {"quake": "earthquake", "volcano": "volcano", "wildfire": "wildfire", "storm": "storm", "flood": "flood", "landslide": "landslide"}


# ---------------------------------------------------------------- tiện ích
def luc(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def ngay_chu(s: str) -> str:
    d = luc(s)
    return f"{THANG[d.month - 1]} {d.day}"


def gio_utc(s: str) -> str:
    return luc(s).strftime("%H:%M") + " UTC"


def khoang_cach_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(a))


def so_dep(x: float, so_le: int = 0) -> str:
    return f"{x:,.{so_le}f}"


@lru_cache(maxsize=1)
def kien_thuc() -> dict:
    return json.loads(KIEN_THUC.read_text("utf-8"))


def toa_do_chu(lat: float, lon: float) -> str:
    return f"{abs(lat):.2f} degrees {'north' if lat >= 0 else 'south'}, {abs(lon):.2f} degrees {'east' if lon >= 0 else 'west'}"


# ---------------------------------------------------------------- điểm và chọn
def cham_diem(cfg: dict, e: dict) -> float:
    """Điểm quan trọng; 0 = không đủ ngưỡng để kể."""
    c = cfg["su_kien"]
    loai = e["loai"]
    if loai == "quake":
        t = e.get("them", {})
        d = float(t.get("sig") or 0)
        if t.get("tsunami"):
            d += 300
        d += {"yellow": 200, "orange": 400, "red": 600}.get((t.get("alert") or "").lower(), 0)
        return d if e["mag"] >= c["dong_dat_toi_thieu_mag"] and d >= c["diem_dong_dat"] else 0.0
    if loai == "volcano":
        return 500.0
    if loai == "storm":
        kt = e.get("gia_tri")
        return 300 + 4 * kt if kt and kt >= c["bao_toi_thieu_nut"] else 0.0
    if loai == "wildfire":
        ac = e.get("gia_tri") if (e.get("don_vi") or "").lower().startswith("acre") else None
        return 400 + 100 * math.log10(ac / c["chay_toi_thieu_acre"]) if ac and ac >= c["chay_toi_thieu_acre"] else 0.0
    return 0.0


def gom_dong_dat(cfg: dict, ds: list[dict]) -> list[dict]:
    """Động đất gần nhau (trong `ban_kinh_gop_km`) gộp vào trận điểm cao nhất; trận chính giữ danh sách `cum`."""
    r = float(cfg["su_kien"]["ban_kinh_gop_km"])
    chinh: list[dict] = []
    for e in sorted(ds, key=lambda x: -x["diem"]):
        if e["loai"] != "quake":
            chinh.append(e)
            continue
        g = next((m for m in chinh if m["loai"] == "quake" and khoang_cach_km(m["lat"], m["lon"], e["lat"], e["lon"]) <= r), None)
        if g is None:
            chinh.append({**e, "cum": []})
        else:
            g["cum"].append({"id": e["id"], "mag": e["mag"], "gio": e["gio"]})
    return chinh


def chon(cfg: dict, kho_ev: list[dict], da_dung, bay_gio: datetime | None = None) -> list[dict]:
    """Sự kiện đáng kể trong `gio_toi_da` giờ qua, chưa dùng (da_dung(url) -> bool), điểm cao trước, đã gộp cụm."""
    bay_gio = bay_gio or datetime.now(timezone.utc)
    han = timedelta(hours=cfg["su_kien"]["gio_toi_da"])
    ds = []
    for e in kho_ev:
        if bay_gio - luc(e["gio"]) > han or da_dung(e["url"]):
            continue
        d = cham_diem(cfg, e)
        if d > 0:
            ds.append({**e, "diem": d})
    return sorted(gom_dong_dat(cfg, ds), key=lambda x: -x["diem"])


# ---------------------------------------------------------------- vùng kiến tạo
def vung_kien_tao(e: dict) -> dict | None:
    """Vùng kiến tạo khớp (từ khoá trong tên vị trí trước, rồi khung toạ độ)."""
    v = kien_thuc()["vung"]
    ten = f"{e.get('vi_tri', '')} {e.get('ten', '')}".lower()
    for r in v:
        if any(k.lower() in ten for k in r["tu_khoa"]):
            return r
    for r in v:
        for la0, la1, lo0, lo1 in r["hop"]:
            if la0 <= e["lat"] <= la1 and lo0 <= e["lon"] <= lo1:
                return r
    return None


# ---------------------------------------------------------------- câu số liệu
def vi_tri_noi(e: dict) -> str:
    """"52 km ENE of Ossora, Russia" -> "52 kilometers east-northeast of Ossora, Russia"."""
    p = (e.get("vi_tri") or "").strip()
    m = re.match(r"^(\d+) km ([NSEW]{1,3}) of (.+)$", p)
    if m:
        return f"{m[1]} kilometers {HUONG[m[2]]} of {m[3]}"
    if not p:
        return "at the position shown on the map"
    if re.match(r"^(north|south|east|west)\w*( \w+)? of ", p):          # "south of Africa": đã là cụm vị trí
        return p
    return f"in the {p}" if "region" in p.lower() else f"in {p}"


def ten_chuong(e: dict) -> str:
    """Tên ngắn cho chương: "M5.2 Ossora, Russia" hoặc "Cyclone Bertrand"."""
    if e["loai"] == "quake":
        p = (e.get("vi_tri") or "").strip()
        m = re.match(r"^\d+ km [NSEW]{1,3} of (.+)$", p)
        return f"M{e['mag']:.1f} {m[1] if m else p}".strip()
    return e["ten"]


def so_the(e: dict) -> list[dict]:
    """Thẻ số liệu [{"so","nhan","cau"}] sinh từ dữ liệu."""
    if e["loai"] == "quake":
        loai = LOAI_MAG.get((e.get("kieu_mag") or "").lower(), "magnitude")
        phan = "shallow" if e["do_sau"] < 70 else "intermediate-depth" if e["do_sau"] <= 300 else "deep"
        return [{"so": f"M{e['mag']:.1f}", "nhan": "Magnitude",
                 "cau": f"The quake had a {loai} of {e['mag']:.1f}." if loai != "magnitude" else f"The quake measured magnitude {e['mag']:.1f}."},
                {"so": f"{e['do_sau']:.0f} km", "nhan": "Depth",
                 "cau": f"It began {e['do_sau']:.0f} kilometers below the surface, which makes it a {phan} earthquake."}]
    kt = e.get("gia_tri")
    if e["loai"] == "storm" and kt:
        kmh = round(kt * 1.852)
        return [{"so": f"{kmh} km/h", "nhan": "Maximum sustained wind",
                 "cau": f"Its maximum sustained winds were {kt:.0f} knots, about {kmh} kilometers per hour."}]
    if e["loai"] == "wildfire" and kt:
        ha = round(kt * 0.4047, -1)
        return [{"so": f"{so_dep(kt)} acres", "nhan": "Burned area",
                 "cau": f"The fire had burned {so_dep(kt)} acres, about {so_dep(ha)} hectares."}]
    return []


def cau_vi_tri(e: dict) -> list[str]:
    """Câu mô tả sự kiện và vị trí (đi cùng cảnh bản đồ)."""
    ngay, gio = ngay_chu(e["gio"]), gio_utc(e["gio"])
    if e["loai"] == "quake":
        ra = [f"At {gio} on {ngay}, a magnitude {e['mag']:.1f} earthquake struck {vi_tri_noi(e)}."]
        if e.get("cum"):
            n = len(e["cum"])
            ln = max(c["mag"] for c in e["cum"])
            ra.append(f"One more quake of magnitude {ln:.1f} struck within 150 kilometers the same day." if n == 1 else
                      f"{n} more quakes struck within 150 kilometers the same day, the largest at magnitude {ln:.1f}.")
        return ra
    ten = e["ten"]
    toa = toa_do_chu(e["lat"], e["lon"])
    if e["loai"] == "storm":
        return [f"On {ngay}, {ten} was centered near {toa}."]
    if e["loai"] == "wildfire":
        return [f"On {ngay}, satellites and agencies reported the {ten} near {toa}."]
    if e["loai"] == "volcano":
        return [f"On {ngay}, NASA's event tracker listed {ten} as active, at {toa}."]
    return [f"On {ngay}, an event was reported near {toa}."]


# ---------------------------------------------------------------- văn bản nguồn cho kiểm định
def van_ban_nguon(cfg: dict, e: dict, nen: str = "") -> str:
    """Mọi dữ kiện được phép dùng cho một sự kiện: dữ liệu + vùng kiến tạo + kiến thức nền của loại sự kiện (+ trang nguồn `nen`)."""
    kt = kien_thuc()
    d = luc(e["gio"])
    dong = [f"EVENT DATA ({e['nguon']}).", f"Type: {TEN_LOAI.get(e['loai'], e['loai'])}. Name: {e['ten']}.",
            f"Date: {ngay_chu(e['gio'])}, {d.year}. Time: {gio_utc(e['gio'])}.",
            f"Coordinates: {toa_do_chu(e['lat'], e['lon'])}."]
    if e["loai"] == "quake":
        dong.append(f"Magnitude: {e['mag']:.1f} ({LOAI_MAG.get((e.get('kieu_mag') or '').lower(), 'magnitude')}). Depth: {e['do_sau']:.0f} kilometers.")
        dong.append(f"Location: {e.get('vi_tri', '')}. In words: {vi_tri_noi(e)}.")
        t = e.get("them", {})
        if t.get("alert"):
            dong.append(f"U S G S PAGER alert level for estimated impact: {t['alert']}.")
        if t.get("tsunami"):
            dong.append("Tsunami flag: the event is in a region where tsunami warning centers check for tsunami messages.")
        if t.get("felt"):
            dong.append(f"Reports of shaking from people: {t['felt']}.")
        dong.append(f"The feed lists earthquakes of magnitude {cfg['su_kien']['dong_dat_toi_thieu_mag']} or higher.")
        if e.get("cum"):
            dong.append(f"Nearby quakes within {cfg['su_kien']['ban_kinh_gop_km']} kilometers the same day: {len(e['cum'])} more, "
                        f"magnitudes {', '.join(f'{c['mag']:.1f}' for c in e['cum'])}.")
        dong.append(kt["do_sau"])
    else:
        if e.get("gia_tri") is not None:
            dong.append(f"Measured value: {e['gia_tri']:.0f} {e.get('don_vi', '')}.")
            if e["loai"] == "storm":
                dong.append(f"That is about {round(e['gia_tri'] * 1.852)} kilometers per hour.")
            if e["loai"] == "wildfire":
                dong.append(f"That is about {so_dep(e['gia_tri'])} acres, or about {so_dep(round(e['gia_tri'] * 0.4047, -1))} hectares.")
        t = e.get("them", {})
        for k in ("kieu_bao", "ap_suat", "di_chuyen", "tieu_de"):
            if t.get(k):
                dong.append(f"{k}: {t[k]}.")
    vung = vung_kien_tao(e)
    if vung:
        dong.append(f"TECTONIC SETTING, {vung['ten']}: {vung['mo_ta']}")
    dong.append("BACKGROUND: " + kt["loai"].get(e["loai"], ""))
    if nen:
        dong.append("BACKGROUND PAGE: " + nen)
    return "\n".join(dong)


def tai_nen(cfg: dict, loai: str, tai=None) -> str:
    """Văn bản trang nền chính thống cho loại sự kiện (USGS/NASA/NOAA); lỗi mạng -> chuỗi rỗng (vẫn đủ nguồn nội bộ)."""
    url = cfg["nguon"]["nen_loai"].get(loai)
    if not url:
        return ""
    try:
        return (tai or rss.noi_dung_bai)(url, cfg)[:3500]
    except Exception as e:  # noqa: BLE001
        log.warning("Không tải được trang nền %s: %s", url, e)
        return ""
