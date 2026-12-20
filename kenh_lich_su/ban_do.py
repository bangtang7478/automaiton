"""Bản đồ địa hình tự nhiên (bờ biển, sông, hồ) từ Natural Earth 1:50m, phạm vi công cộng.

Cố ý KHÔNG vẽ biên giới quốc gia hiện đại: sai thời kỳ với hầu hết các tập và tránh đường biên đang tranh chấp."""
from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw

DU_LIEU = Path(__file__).with_name("du_lieu_ban_do") / "the_gioi.json"
# tên quá rộng hoặc không phải nơi chốn rõ ràng: ghim một điểm sẽ gây hiểu nhầm
QUA_RONG = {"Earth", "Europe", "Asia", "Africa", "Eurasia", "Americas", "America", "North America", "South America", "Oceania", "Pacific Ocean",
            "Atlantic Ocean", "Indian Ocean", "Arctic Ocean", "Southern Ocean", "Middle East", "Western world", "Near East", "Far East", "Antarctica",
            "Western Europe", "Eastern Europe", "Southeast Asia", "East Asia", "Central Asia", "South Asia", "West Africa", "East Africa",
            "North Africa", "Sub-Saharan Africa", "Russia", "Canada", "China", "United States", "Australia", "Brazil", "Global", "Moon", "Mars", "OCLC"}


def xay_du_lieu(dat: Path, song: Path, ho: Path, ra: Path = DU_LIEU) -> Path:
    """Rút gọn ba file GeoJSON (ne_50m_land, ne_50m_rivers_lake_centerlines, ne_50m_lakes) thành JSON nhỏ."""
    def gon(ds, cach):
        kq = []
        for x, y in ds:
            if not kq or abs(x - kq[-1][0]) + abs(y - kq[-1][1]) >= cach:
                kq.append([round(x, 2), round(y, 2)])
        return kq

    def vong(g):
        c = g["coordinates"]
        return [p[0] for p in ([c] if g["type"] == "Polygon" else c)]

    def duong(g):
        return [g["coordinates"]] if g["type"] == "LineString" else g["coordinates"]
    doc = lambda p: json.loads(Path(p).read_text("utf-8"))["features"]
    out = {"dat": [v for f in doc(dat) for r in vong(f["geometry"]) if len(v := gon(r, 0.10)) > 3],
           "song": [v for f in doc(song) if f["geometry"] and f["properties"].get("scalerank", 9) <= 5
                    for r in duong(f["geometry"]) if len(v := gon(r, 0.15)) > 1],
           "ho": [v for f in doc(ho) if f["properties"].get("scalerank", 9) <= 3 for r in vong(f["geometry"]) if len(v := gon(r, 0.10)) > 3]}
    ra.parent.mkdir(parents=True, exist_ok=True)
    ra.write_text(json.dumps(out, separators=(",", ":")), "utf-8")
    return ra


@lru_cache(maxsize=1)
def du_lieu() -> dict:
    return json.loads(DU_LIEU.read_text("utf-8"))


def _merc(lat: float) -> float:
    lat = max(-80.0, min(82.0, lat))
    return math.degrees(math.log(math.tan(math.radians(45 + lat / 2))))


def tim_dia_danh(cau: str, dia_danh: dict[str, tuple[float, float]], chinh: set[str] | None = None) -> str | None:
    """Địa danh (đúng chữ hoa) xuất hiện sớm nhất trong câu. Bỏ tên quá rộng và tên dính từ viết hoa khác ("Alexandria Troas", "King Paris")."""
    tot = None
    for ten in sorted(dia_danh, key=len, reverse=True):
        if ten in QUA_RONG or not ten[0].isupper():
            continue
        m = re.search(r"(?<![\w-])" + re.escape(ten) + r"(?![\w-])", cau)
        if not m:
            continue
        truoc = re.search(r"([\w']+)\s+$", cau[:m.start()])
        sau = re.match(r"\s+(\w+)", cau[m.end():])
        if (truoc and truoc[1][0].isupper() and truoc[1].lower() not in ("in", "at", "near", "from", "ancient", "to", "the", "around")) or \
                (sau and sau[1][0].isupper()):
            continue
        if tot is None or (m.start(), -len(ten)) < tot[0]:
            tot = ((m.start(), -len(ten)), ten)
    return tot[1] if tot else None


def ve(lat: float, lon: float, rong: int, cao: int, mau: dict, out: str | Path, k: float = 2.0, do_rong: float = 62.0) -> tuple[Path, list[float]]:
    """Bản đồ vùng quanh (lat, lon), bề ngang (hoặc bề dọc nếu khung đứng) `do_rong` độ, lớn gấp `k` khung. Trả về (file, điểm ghim)."""
    W, H = int(rong * k), int(cao * k)
    ty = max(W, H) / do_rong
    # toàn cảnh lệch nhẹ để cú máy có quãng đường, địa điểm vẫn trong khung
    lon0, y0 = lon + (do_rong * 0.10 if lon < 0 else -do_rong * 0.10) * (W / max(W, H)), _merc(lat) - do_rong * 0.05

    def px(x, y):
        return ((x - lon0) * ty + W / 2, H / 2 - (_merc(y) - y0) * ty)
    nen = tuple(mau["nen"])
    bien = tuple(int(c * 0.62) for c in nen)
    dat, vien = tuple(int(c * 1.55 + 14) for c in nen), tuple(int(c * 0.45 + n * 0.45) for c, n in zip(nen, mau["nhan"]))
    song = tuple(min(255, int(c * 1.4 + 62)) for c in nen)
    im = Image.new("RGB", (W, H), bien)
    d = ImageDraw.Draw(im)
    for g in range(-180, 541, 10):
        x = px(g - 180, 0)[0]
        d.line([(x, 0), (x, H)], fill=tuple(c + 7 for c in bien), width=2)
    for g in range(-70, 81, 10):
        y = px(0, g)[1]
        d.line([(0, y), (W, y)], fill=tuple(c + 7 for c in bien), width=2)
    dl = du_lieu()
    for lech in (-360, 0, 360):
        def trong(v):
            xs = [p[0] + lech for p in v]
            return max(xs) > lon0 - W / ty and min(xs) < lon0 + W / ty
        for v in dl["dat"]:
            if trong(v):
                pts = [px(x + lech, y) for x, y in v]
                d.polygon(pts, fill=dat)
                d.line(pts + [pts[0]], fill=vien, width=3, joint="curve")
        for v in dl["song"]:
            if trong(v):
                d.line([px(x + lech, y) for x, y in v], fill=song, width=4, joint="curve")
        for v in dl["ho"]:
            if trong(v):
                d.polygon([px(x + lech, y) for x, y in v], fill=bien)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, compress_level=1)
    return out, list(px(lon, lat))
