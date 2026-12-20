"""Bản đồ Việt Nam vẽ từ dữ liệu Natural Earth (phạm vi công cộng) và đánh dấu địa phương trong tin.

Dữ liệu ranh giới đã rút gọn nằm ở du_lieu_ban_do/ranh_gioi.json (tạo bằng `xay_du_lieu` từ file shapefile
ne_10m_admin_0_countries). Natural Earth không có Hoàng Sa, Trường Sa nên hai quần đảo được vẽ bổ sung
(QUAN_DAO: chấm đúng toạ độ + nhãn, cùng màu với lãnh thổ Việt Nam); khung bản đồ mở rộng về phía đông để thấy cả hai.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .loc_tin import bo_dau

DUONG_DU_LIEU = Path(__file__).with_name("du_lieu_ban_do") / "ranh_gioi.json"
NUOC = ("VNM", "LAO", "KHM", "CHN", "THA", "MMR")
# khung bản đồ (kinh độ, vĩ độ)
KHUNG = (101.8, 6.6, 117.6, 23.9)
# Quần đảo thuộc Việt Nam: (nhãn, [(vĩ độ, kinh độ) các đảo], vị trí nhãn (vĩ, kinh) = góc trái-giữa của nhãn)
QUAN_DAO = (
    ("Quần đảo Hoàng Sa", [(16.55, 111.60), (16.50, 112.00), (16.45, 112.35), (16.05, 112.30), (16.00, 111.80), (15.80, 112.10)], (16.5, 112.75)),
    ("Quần đảo Trường Sa", [(11.45, 114.35), (10.80, 115.80), (10.38, 114.30), (9.90, 114.50), (9.55, 112.90), (8.65, 111.90),
                           (8.85, 113.80), (10.0, 116.0), (9.25, 114.10)], (7.55, 112.2)),
)

# Địa danh -> (vĩ độ, kinh độ). Tên theo cách gọi hiện hành (34 tỉnh, thành sau sắp xếp 2025) và tên cũ còn dùng phổ biến.
DIA_DANH: dict[str, tuple[float, float]] = {
    "Hà Nội": (21.03, 105.85), "Thành phố Hồ Chí Minh": (10.78, 106.70), "TP Hồ Chí Minh": (10.78, 106.70),
    "TP.HCM": (10.78, 106.70), "Hải Phòng": (20.86, 106.68), "Đà Nẵng": (16.05, 108.21), "Cần Thơ": (10.03, 105.78),
    "Huế": (16.46, 107.59), "Quảng Ninh": (21.01, 107.29), "Hạ Long": (20.95, 107.08), "Lạng Sơn": (21.85, 106.76),
    "Cao Bằng": (22.67, 106.26), "Tuyên Quang": (21.82, 105.21), "Hà Giang": (22.82, 104.98), "Lào Cai": (22.48, 103.97),
    "Sa Pa": (22.34, 103.84), "Yên Bái": (21.72, 104.91), "Thái Nguyên": (21.59, 105.84), "Điện Biên": (21.39, 103.02),
    "Lai Châu": (22.40, 103.46), "Sơn La": (21.33, 103.91), "Phú Thọ": (21.32, 105.40), "Bắc Giang": (21.27, 106.19),
    "Bắc Ninh": (21.19, 106.07), "Hưng Yên": (20.65, 106.05), "Hải Dương": (20.94, 106.33), "Ninh Bình": (20.25, 105.97),
    "Nam Định": (20.42, 106.17), "Thái Bình": (20.45, 106.34), "Thanh Hóa": (19.81, 105.78), "Nghệ An": (19.23, 104.92),
    "Vinh": (18.67, 105.69), "Hà Tĩnh": (18.34, 105.91), "Quảng Bình": (17.47, 106.62), "Quảng Trị": (16.75, 107.19),
    "Quảng Nam": (15.57, 108.47), "Quảng Ngãi": (15.12, 108.80), "Bình Định": (13.78, 109.22), "Quy Nhơn": (13.78, 109.22),
    "Phú Yên": (13.09, 109.31), "Khánh Hòa": (12.25, 109.19), "Nha Trang": (12.24, 109.20), "Ninh Thuận": (11.57, 108.99),
    "Bình Thuận": (10.93, 108.10), "Lâm Đồng": (11.94, 108.44), "Đà Lạt": (11.94, 108.44), "Đắk Lắk": (12.67, 108.04),
    "Buôn Ma Thuột": (12.67, 108.04), "Đắk Nông": (12.00, 107.69), "Gia Lai": (13.98, 108.00), "Pleiku": (13.98, 108.00),
    "Kon Tum": (14.35, 108.00), "Đồng Nai": (10.95, 106.82), "Biên Hòa": (10.95, 106.82), "Bình Dương": (11.00, 106.65),
    "Bình Phước": (11.75, 106.72), "Tây Ninh": (11.31, 106.10), "Vũng Tàu": (10.35, 107.08),
    "Bà Rịa": (10.50, 107.17), "Long An": (10.54, 106.41), "Tiền Giang": (10.36, 106.36), "Bến Tre": (10.24, 106.38),
    "Vĩnh Long": (10.25, 105.97), "Đồng Tháp": (10.46, 105.63), "An Giang": (10.52, 105.13), "Kiên Giang": (10.01, 105.08),
    "Phú Quốc": (10.23, 103.96), "Hậu Giang": (9.78, 105.47), "Sóc Trăng": (9.60, 105.97), "Trà Vinh": (9.93, 106.34),
    "Bạc Liêu": (9.29, 105.72), "Cà Mau": (9.18, 105.15), "Côn Đảo": (8.69, 106.61), "Gia Bình": (21.08, 106.14),
    "Mũi Né": (10.93, 108.29), "Hội An": (15.88, 108.33), "Sân bay Long Thành": (10.78, 107.04), "Long Thành": (10.78, 107.04),
}
# tên có nhiều cách viết
BIEN_THE = {"TP. Hồ Chí Minh": "Thành phố Hồ Chí Minh", "TP Hồ Chí Minh": "Thành phố Hồ Chí Minh", "TP.HCM": "Thành phố Hồ Chí Minh",
            "TPHCM": "Thành phố Hồ Chí Minh", "Sài Gòn": "Thành phố Hồ Chí Minh", "TP. Cần Thơ": "Cần Thơ",
            "TP Cần Thơ": "Cần Thơ", "TP. Hải Phòng": "Hải Phòng", "TP Hải Phòng": "Hải Phòng"}


def _don(s: str) -> str:
    return re.sub(r"[.\s]+", " ", bo_dau(s)).strip()


def tim_dia_danh(van_ban: str, uu_tien: str = "") -> tuple[str, tuple[float, float]] | None:
    """Địa phương Việt Nam xuất hiện trong văn bản (ưu tiên `uu_tien`, thường là tiêu đề). Trả về (tên, (vĩ độ, kinh độ))."""
    ten_ds = {**{k: k for k in DIA_DANH}, **BIEN_THE}
    ten_ds["Thành phố Hồ Chí Minh"] = "Thành phố Hồ Chí Minh"

    def tim(vb: str):
        vb_n = " " + _don(vb) + " "
        tot = None
        for k in sorted(ten_ds, key=len, reverse=True):
            kn = " " + _don(k) + " "
            vt = vb_n.find(kn)
            if vt >= 0 and (tot is None or vt < tot[0]):
                chuan = ten_ds[k]
                tot = (vt, chuan)
        return tot
    for vb in (uu_tien, van_ban):
        if vb:
            r = tim(vb)
            if r:
                return r[1], DIA_DANH[r[1]]
    return None


def xay_du_lieu(thu_muc_shp: str | Path, ra: Path = DUONG_DU_LIEU, dung_sai: float = 0.012) -> Path:
    """Rút ranh giới nước từ shapefile Natural Earth 10m admin_0 (đã giải nén) thành JSON nhỏ."""
    import shapefile
    sf = shapefile.Reader(str(Path(thu_muc_shp) / "ne_10m_admin_0_countries"))
    ten_cot = [f[0] for f in sf.fields[1:]]
    out = {}
    for sr in sf.shapeRecords():
        r = dict(zip(ten_cot, sr.record))
        ma = r.get("ADM0_A3")
        if ma not in NUOC:
            continue
        pts, parts = sr.shape.points, list(sr.shape.parts) + [len(sr.shape.points)]
        vong = []
        for a, b in zip(parts[:-1], parts[1:]):
            v = _giam([(x, y) for x, y in pts[a:b]], dung_sai)
            xs, ys = [p[0] for p in v], [p[1] for p in v]
            if len(v) >= 4 and max(xs) >= KHUNG[0] - 2 and min(xs) <= KHUNG[2] + 2 and max(ys) >= KHUNG[1] - 2 and min(ys) <= KHUNG[3] + 2:
                vong.append([[round(x, 3), round(y, 3)] for x, y in v])
        out[ma] = vong
    ra.parent.mkdir(parents=True, exist_ok=True)
    ra.write_text(json.dumps(out, separators=(",", ":")), "utf-8")
    return ra


def _giam(p: list, e: float) -> list:
    """Douglas-Peucker (lặp, tránh đệ quy sâu)."""
    if len(p) < 3:
        return p
    giu = [False] * len(p)
    giu[0] = giu[-1] = True
    m = len(p) // 2  # vòng kín: điểm đầu = điểm cuối nên phải tách đôi
    giu[m] = True
    ngan = [(0, m), (m, len(p) - 1)]
    while ngan:
        a, b = ngan.pop()
        (x1, y1), (x2, y2) = p[a], p[b]
        dx, dy = x2 - x1, y2 - y1
        n = math.hypot(dx, dy) or 1e-12
        dmax, im = 0.0, -1
        for i in range(a + 1, b):
            d = abs(dy * p[i][0] - dx * p[i][1] + x2 * y1 - y2 * x1) / n
            if d > dmax:
                dmax, im = d, i
        if dmax > e and im > 0:
            giu[im] = True
            ngan += [(a, im), (im, b)]
    return [q for q, g in zip(p, giu) if g]


_cache: dict | None = None


def du_lieu() -> dict:
    global _cache
    if _cache is None:
        _cache = json.loads(DUONG_DU_LIEU.read_text("utf-8"))
    return _cache


def _font(duong: str, pt: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(duong, pt)


# "Công viên Hội An" ở Thanh Hoá, "đường Điện Biên"... là tên công trình, không phải địa phương đó
_CONG_TRINH = re.compile(r"(?<!\w)(công viên|đường|phố|cầu|chợ|trường|bệnh viện|khách sạn|quảng trường|ngã tư|ngã ba|bến xe|ga|toà nhà|tòa nhà|"
                         r"nhà máy|câu lạc bộ|công ty|ngân hàng|khu đô thị|rạp|sân vận động|đại lộ|hồ|sông)\s+$", re.I)


def tim_chat(cau: str) -> str | None:
    """Địa phương viết ĐÚNG dấu, đúng hoa thường và đứng riêng trong câu. Bỏ khi dính từ viết hoa khác
    ("Thái Bình Dương", "Nguyễn Văn Vinh", "Báo Hà Nội Mới") để bản đồ không chỉ nhầm chỗ."""
    tot = None
    for ten in sorted([*DIA_DANH, *BIEN_THE], key=len, reverse=True):
        for m in re.finditer(r"(?<!\w)" + re.escape(ten) + r"(?!\w)", cau):
            truoc, sau = re.search(r"(\w+)\s+$", cau[:m.start()]), re.match(r"\s+(\w+)", cau[m.end():])
            if truoc and truoc[1][0].isupper() and truoc[1] not in ("TP", "Tỉnh", "Tại", "Ở", "UBND", "Phố"):
                continue
            if sau and sau[1][0].isupper():
                continue
            if _CONG_TRINH.search(cau[:m.start()]):
                continue
            if tot is None or (m.start(), -len(ten)) < tot[0]:
                tot = ((m.start(), -len(ten)), BIEN_THE.get(ten, ten))
    return tot[1] if tot else None


def ve_nen(rong: int, cao: int, font: str, mau: dict, out: str | Path, k: float = 2.0) -> tuple[Path, callable]:
    """Bản đồ lớn (gấp `k` lần khung) không ghim, cho cú máy phóng của `do_hoa_dong`. Trả về (ảnh, hàm (vĩ, kinh) -> điểm).
    Vẽ cả Hoàng Sa, Trường Sa như bản đồ tĩnh."""
    nen, vien_vn, nen_vn = tuple(mau["nen"]), tuple(mau["vien"]), tuple(mau["vn"])
    W, H = int(rong * k), int(cao * k)
    lon0, lat0, lon1, lat1 = KHUNG
    c = math.cos(math.radians(15))
    doc = rong < cao
    ty = min(W * (0.87 if doc else 0.985) / ((lon1 - lon0) * c), H * (0.62 if doc else 0.79) / (lat1 - lat0))
    tam_y = H * (0.43 if doc else 0.425)

    def px(lat, lon):
        return (W * 0.5 + (lon - (lon0 + lon1) / 2) * ty * c, tam_y - (lat - (lat0 + lat1) / 2) * ty)
    im = Image.new("RGB", (W, H), tuple(int(x * 0.9) for x in nen))
    d = ImageDraw.Draw(im, "RGBA")
    for lat in range(0, 40, 2):
        d.line([(0, px(lat, 0)[1]), (W, px(lat, 0)[1])], fill=(255, 255, 255, 13), width=2)
    for lon in range(80, 140, 2):
        d.line([(px(0, lon)[0], 0), (px(0, lon)[0], H)], fill=(255, 255, 255, 13), width=2)
    dl = du_lieu()
    for ma in ("LAO", "KHM", "CHN", "THA", "MMR"):
        for v in dl.get(ma, []):
            d.polygon([px(y, x) for x, y in v], fill=(255, 255, 255, 20), outline=(255, 255, 255, 46))
    for v in dl.get("VNM", []):
        pts = [px(y, x) for x, y in v]
        d.polygon(pts, fill=nen_vn + (255,))
        d.line(pts + [pts[0]], fill=vien_vn + (255,), width=4, joint="curve")
    fq = _font(font, int(min(W, H) * 0.028))
    for ten_qd, dao, (la0, lo0) in QUAN_DAO:
        for la, lo in dao:
            x, y = px(la, lo)
            d.ellipse([x - 12, y - 12, x + 12, y + 12], fill=nen_vn + (255,), outline=vien_vn + (255,), width=4)
        x, y = px(la0, lo0)
        d.text((min(x, W * 0.985 - d.textlength(ten_qd, font=fq)), y - fq.size // 2), ten_qd, font=fq, fill=vien_vn + (255,))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, compress_level=1)
    return out, px


def ve(ten: str, toa_do: tuple[float, float], rong: int, cao: int, font: str, mau: dict,
       out: str | Path) -> Path:
    """Vẽ bản đồ Việt Nam, tô đậm nước ta, đánh dấu vị trí `toa_do` (vĩ, kinh) và ghi tên địa phương."""
    nen, vien_vn, nen_vn = tuple(mau["nen"]), tuple(mau["vien"]), tuple(mau["vn"])
    lon0, lat0, lon1, lat1 = KHUNG
    # giữ tỉ lệ: Việt Nam cao -> vừa chiều cao, canh giữa theo kinh độ
    kc = 1.0 / math.cos(math.radians(15))
    hh = (lat1 - lat0)
    ty = (cao * (0.70 if rong > cao * 1.3 else 0.92)) / hh   # khung ngang: chừa chỗ cho phụ đề phía dưới
    tx = ty / kc
    def px(lon, lat):
        cx = (lon - (lon0 + lon1) / 2) * tx + rong * (0.50 if rong > cao * 1.3 else 0.46)
        cy = cao * 0.04 + (lat1 - lat) * ty
        return cx, cy
    S = 2
    im = Image.new("RGB", (rong * S, cao * S), nen)
    d = ImageDraw.Draw(im, "RGBA")
    # lưới mờ
    for lat in range(8, 25, 2):
        d.line([px(100, lat)[0] * S, px(100, lat)[1] * S, px(118, lat)[0] * S, px(118, lat)[1] * S], fill=(255, 255, 255, 14), width=2)
    for lon in range(102, 118, 2):
        d.line([px(lon, 6)[0] * S, px(lon, 6)[1] * S, px(lon, 25)[0] * S, px(lon, 25)[1] * S], fill=(255, 255, 255, 14), width=2)
    dl = du_lieu()
    for ma in ("LAO", "KHM", "CHN", "THA", "MMR"):
        for v in dl.get(ma, []):
            d.polygon([(px(x, y)[0] * S, px(x, y)[1] * S) for x, y in v], fill=(255, 255, 255, 20), outline=(255, 255, 255, 50))
    for v in dl.get("VNM", []):
        pts = [(px(x, y)[0] * S, px(x, y)[1] * S) for x, y in v]
        d.polygon(pts, fill=nen_vn + (255,))
        d.line(pts + [pts[0]], fill=vien_vn + (255,), width=3 * S // 2 + 2)
    # quần đảo Hoàng Sa, Trường Sa (thuộc Việt Nam): cùng màu/viền với lãnh thổ
    fq = _font(font, int(min(rong, cao) * 0.036) * S)
    for ten_qd, dao, (nl_lat, nl_lon) in QUAN_DAO:
        for la, lo in dao:
            qx, qy = px(lo, la)
            r = 7 * S
            d.ellipse([qx * S - r, qy * S - r, qx * S + r, qy * S + r], fill=nen_vn + (255,), outline=vien_vn + (255,), width=2 * S)
        lx, ly = px(nl_lon, nl_lat)
        lx = min(lx * S, rong * S - d.textlength(ten_qd, font=fq) - 8 * S)
        d.text((lx, ly * S - fq.size // 2), ten_qd, font=fq, fill=vien_vn + (255,))
    x, y = px(toa_do[1], toa_do[0])
    x, y = x * S, y * S
    # quầng sáng
    halo = Image.new("RGBA", im.size, (0, 0, 0, 0))
    hd = ImageDraw.Draw(halo)
    for r, a in ((70, 40), (46, 70), (28, 110)):
        hd.ellipse([x - r * S, y - r * S, x + r * S, y + r * S], fill=tuple(mau["nhan"]) + (a,))
    halo = halo.filter(ImageFilter.GaussianBlur(10 * S))
    im = Image.alpha_composite(im.convert("RGBA"), halo)
    d = ImageDraw.Draw(im, "RGBA")
    d.ellipse([x - 15 * S, y - 15 * S, x + 15 * S, y + 15 * S], fill=(255, 255, 255, 255))
    d.ellipse([x - 10 * S, y - 10 * S, x + 10 * S, y + 10 * S], fill=tuple(mau["nhan"]) + (255,))
    # nhãn
    f = _font(font, int(min(rong, cao) * 0.075) * S)
    tw = d.textlength(ten, font=f)
    bx = x + 40 * S if x + 40 * S + tw + 40 * S < rong * S else x - 40 * S - tw - 40 * S
    by = y - f.size // 2 - 14 * S
    d.rounded_rectangle([bx, by, bx + tw + 40 * S, by + f.size + 28 * S], radius=14 * S, fill=(8, 14, 28, 235),
                        outline=tuple(mau["nhan"]) + (255,), width=3 * S)
    d.text((bx + 20 * S, by + 14 * S), ten, font=f, fill=(255, 255, 255, 255))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.convert("RGB").resize((rong, cao), Image.LANCZOS).save(out, quality=92)
    return out
