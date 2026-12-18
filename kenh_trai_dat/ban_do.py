"""Bản đồ do code vẽ từ dữ liệu Natural Earth 1:50m (phạm vi công cộng): bờ biển, sông, hồ; không vẽ biên giới quốc gia.

- `ve_su_kien`: bản đồ vùng quanh sự kiện, vòng tròn tâm đúng toạ độ, bán kính theo độ lớn.
- `ve_tong_quan`: bản đồ thế giới với mọi sự kiện của video, đánh số theo thứ tự chương.
- `vi_tri_diem`: đổi (lat, lon) -> điểm ảnh trên bản đồ vùng (dùng cho kiểm tra và cho cảnh bản đồ động).
Hệ toạ độ: kinh độ tuyến tính, vĩ độ Mercator (cắt ở -80..82 độ).
"""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from kenh_chung import cau_hinh as _ch

DU_LIEU = Path(__file__).with_name("du_lieu_ban_do") / "the_gioi.json"


@lru_cache(maxsize=1)
def du_lieu() -> dict:
    return json.loads(DU_LIEU.read_text("utf-8"))


def _merc(lat: float) -> float:
    lat = max(-80.0, min(82.0, lat))
    return math.degrees(math.log(math.tan(math.radians(45 + lat / 2))))


def mau_ban_do(cfg: dict) -> dict:
    nen, nhan = cfg["mau"]["the_nen"], cfg["mau"]["nhan"]
    return {"bien": tuple(int(c * 0.62) for c in nen), "dat": tuple(int(c * 1.55 + 14) for c in nen),
            "vien": tuple(int(c * 0.45 + n * 0.45) for c, n in zip(nen, nhan)), "song": tuple(min(255, int(c * 1.4 + 62)) for c in nen),
            "nhan": tuple(nhan), "chu": tuple(cfg["mau"]["the_chu"])}


class Khung:
    """Phép chiếu: (lon, lat) -> điểm ảnh, tâm khung ở (lon0, y0 Mercator), `ty` điểm ảnh mỗi độ."""

    def __init__(self, W: int, H: int, lon0: float, y0: float, ty: float):
        self.W, self.H, self.lon0, self.y0, self.ty = W, H, lon0, y0, ty

    def px(self, lon: float, lat: float, lech: float = 0.0) -> tuple[float, float]:
        return ((lon + lech - self.lon0) * self.ty + self.W / 2, self.H / 2 - (_merc(lat) - self.y0) * self.ty)

    def nguoc(self, x: float, y: float) -> tuple[float, float]:
        """Điểm ảnh -> (lon, lat); phép ngược của px (dùng kiểm tra)."""
        lon = (x - self.W / 2) / self.ty + self.lon0
        m = (self.H / 2 - y) / self.ty + self.y0
        return lon, math.degrees(2 * math.atan(math.exp(math.radians(m))) - math.pi / 2)


def khung_quanh(lat: float, lon: float, W: int, H: int, do_rong: float) -> Khung:
    """Khung bản đồ vùng quanh (lat, lon): `do_rong` độ kinh trên cạnh dài; điểm nằm đúng giữa khung."""
    return Khung(W, H, lon, _merc(lat), max(W, H) / do_rong)


def _nen(kh: Khung, mau: dict) -> Image.Image:
    im = Image.new("RGB", (kh.W, kh.H), mau["bien"])
    d = ImageDraw.Draw(im)
    luoi = tuple(c + 7 for c in mau["bien"])
    for g in range(-180, 541, 10):
        x = kh.px(g - 180, 0)[0]
        d.line([(x, 0), (x, kh.H)], fill=luoi, width=2)
    for g in range(-70, 81, 10):
        y = kh.px(0, g)[1]
        d.line([(0, y), (kh.W, y)], fill=luoi, width=2)
    dl = du_lieu()
    rong_do = kh.W / kh.ty
    day = max(2, round(kh.ty / 18))
    for lech in (-360, 0, 360):
        def thay(v):
            xs = [p[0] + lech for p in v]
            return max(xs) > kh.lon0 - rong_do / 2 - 2 and min(xs) < kh.lon0 + rong_do / 2 + 2
        for v in dl["dat"]:
            if thay(v):
                pts = [kh.px(x, y, lech) for x, y in v]
                d.polygon(pts, fill=mau["dat"])
                d.line(pts + [pts[0]], fill=mau["vien"], width=day, joint="curve")
        for v in dl["song"]:
            if thay(v):
                d.line([kh.px(x, y, lech) for x, y in v], fill=mau["song"], width=max(2, day - 1), joint="curve")
        for v in dl["ho"]:
            if thay(v):
                d.polygon([kh.px(x, y, lech) for x, y in v], fill=mau["bien"])
    return im


def ban_kinh_do(e: dict) -> float:
    """Bán kính vòng tròn theo độ lớn, tính bằng độ kinh (thuần hiển thị)."""
    if e["loai"] == "quake":
        return 0.28 * (max(e["mag"], 3.5) - 3.0) ** 1.3
    if e["loai"] == "storm":
        return 1.2 + 0.03 * (e.get("gia_tri") or 40)
    return 0.7


def _vong(im: Image.Image, x: float, y: float, r: float, mau: dict, day: int) -> None:
    lop = Image.new("RGBA", im.size, (0, 0, 0, 0))
    g = ImageDraw.Draw(lop)
    g.ellipse((x - r, y - r, x + r, y + r), fill=mau["nhan"] + (70,), outline=mau["nhan"] + (255,), width=day)
    g.ellipse((x - r * 0.45, y - r * 0.45, x + r * 0.45, y + r * 0.45), outline=mau["nhan"] + (170,), width=max(2, day // 2))
    im.paste(Image.alpha_composite(im.convert("RGBA"), lop).convert("RGB"))


def ve_su_kien(e: dict, rong: int, cao: int, cfg: dict, out: str | Path, k: float = 2.0, do_rong: float | None = None) -> tuple[Path, list[float], float]:
    """Bản đồ vùng quanh sự kiện, lớn gấp `k` lần khung. Trả về (file, điểm ảnh của sự kiện, bán kính vòng tròn px)."""
    mau = mau_ban_do(cfg)
    W, H = int(rong * k), int(cao * k)
    dr = do_rong or (46.0 if e["loai"] == "quake" and e["mag"] < 6.5 else 62.0)
    kh = khung_quanh(e["lat"], e["lon"], W, H, dr)
    im = _nen(kh, mau)
    x, y = kh.px(e["lon"], e["lat"])
    r = ban_kinh_do(e) * kh.ty
    _vong(im, x, y, r, mau, max(3, round(kh.ty / 12)))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, compress_level=1)
    return out, [x, y], r


def tam_kinh_do(lons: list[float]) -> float:
    """Kinh độ giữa của cung ngắn nhất chứa mọi điểm (đúng cả khi các điểm nằm hai phía kinh tuyến 180)."""
    if not lons:
        return 0.0
    ls = sorted(((x + 180) % 360) - 180 for x in lons)
    khe = [(ls[(i + 1) % len(ls)] - ls[i]) % 360 for i in range(len(ls))]
    i = max(range(len(ls)), key=lambda k: khe[k] if len(ls) > 1 else 0)
    dau = ls[(i + 1) % len(ls)]
    dai = (360 - khe[i]) if len(ls) > 1 else 0
    return ((dau + dai / 2 + 180) % 360) - 180


def khung_tong_quan(ds: list[dict], rong: int, cao: int) -> Khung:
    """Khung thế giới rộng 300 độ, căn giữa theo các sự kiện: sự kiện nằm trong ~75% giữa, nên cú lia/phóng của video không cắt mất."""
    return Khung(rong, cao, tam_kinh_do([e["lon"] for e in ds]), _merc(12), rong / 300.0)


def ve_tong_quan(ds: list[dict], cfg: dict, out: str | Path, rong: int = 1920, cao: int = 1080) -> Path:
    """Bản đồ thế giới với các sự kiện của video, đánh số 1..n theo thứ tự chương."""
    mau = mau_ban_do(cfg)
    kh = khung_tong_quan(ds, rong, cao)
    im = _nen(kh, mau)
    font = ImageFont.truetype(_ch.duong_font(cfg), max(22, rong // 56))
    for i, e in enumerate(ds, 1):
        x, y = kh.px(kh.lon0 + ((e["lon"] - kh.lon0 + 180) % 360) - 180, e["lat"])    # chọn bản sao gần tâm khung (qua kinh tuyến 180)
        r = max(rong / 110, ban_kinh_do(e) * kh.ty)
        _vong(im, x, y, r, mau, max(2, rong // 640))
        d = ImageDraw.Draw(im)
        d.ellipse((x - 5, y - 5, x + 5, y + 5), fill=mau["chu"])
        d.text((x + r * 0.7 + 6, y - r * 0.7 - 10), str(i), font=font, fill=mau["chu"], stroke_width=3, stroke_fill=(0, 0, 0))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, compress_level=1)
    return out


def mau_tai(im_path: str | Path, x: float, y: float) -> tuple[int, int, int]:
    """Màu điểm ảnh (dùng để kiểm tra điểm đặt đúng đất hay biển)."""
    with Image.open(im_path) as im:
        return im.convert("RGB").getpixel((int(round(x)), int(round(y))))
