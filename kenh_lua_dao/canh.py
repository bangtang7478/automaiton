"""Đồ hoạ do code vẽ (PIL) cho kênh cảnh báo lừa đảo: màn hình điện thoại giả lập tin nhắn, email giả lập, thẻ "Red flag",
checklist, sơ đồ dòng tiền, thẻ báo cáo. Không logo thương hiệu thật, không chữ ghi nguồn.

Mọi hàm ve_* trả về PIL.Image đúng khổ khung: "dai" 1920x1080 (chừa ~190px dưới cho phụ đề), "short" 1080x1920
(chừa ~290px trên cho tiêu đề, ~600px dưới cho phụ đề).
"""
from __future__ import annotations

import math
import re
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from kenh_chung import cau_hinh as _ch

KHO = {"dai": (1920, 1080), "short": (1080, 1920)}
XANH, XANH2, XANH3 = (10, 24, 58), (22, 48, 104), (40, 76, 150)
DO, DO_NHAT = (232, 56, 56), (255, 214, 214)
VANG = (255, 200, 40)
TRANG, XAM, XAM_DAM = (255, 255, 255), (226, 232, 244), (90, 100, 125)
LUC = (52, 190, 120)
MUC_CHU = (24, 30, 48)

_FONT = {"duong": None}


def dat_font(duong: str | None) -> None:
    _FONT["duong"] = duong
    font.cache_clear()


@lru_cache(None)
def font(co: int) -> ImageFont.FreeTypeFont:
    d = _FONT["duong"] or _ch.duong_font(None)
    return ImageFont.truetype(d, int(co))


def kich_thuoc(khung: str) -> tuple[int, int]:
    return KHO[khung]


def cat_dong(d: ImageDraw.ImageDraw, text: str, f, rong: int) -> list[str]:
    dong, cur = [], ""
    for w in str(text).split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= rong or not cur:
            cur = t
        else:
            dong.append(cur)
            cur = w
    if cur:
        dong.append(cur)
    return dong


def vua_chu(d, text: str, rong: int, cao: int, co_max: int, co_min: int = 22, gian: float = 1.18):
    """Cỡ chữ lớn nhất để khối chữ vừa (rong, cao). Trả về (font, dòng, cao_dòng)."""
    for co in range(co_max, co_min - 1, -2):
        f = font(co)
        ds = cat_dong(d, text, f, rong)
        if len(ds) * co * gian <= cao and all(d.textlength(x, font=f) <= rong * 1.02 for x in ds):
            return f, ds, int(co * gian)
    f = font(co_min)
    return f, cat_dong(d, text, f, rong), int(co_min * gian)


def chu_giua(d, xy, text, f, mau=TRANG):
    d.text(xy, text, font=f, fill=mau, anchor="mm")


# ---------------------------------------------------------------- nền
@lru_cache(8)
def _nen_goc(khung: str) -> Image.Image:
    W, H = KHO[khung]
    im = Image.new("RGB", (W, H), XANH)
    px = im.load()
    for y in range(H):
        t = y / (H - 1)
        c = tuple(int(a + (b - a) * t) for a, b in zip(XANH2, XANH))
        for x in range(0, W, 1):
            px[x, y] = c
    d = ImageDraw.Draw(im)
    for x in range(0, W, 96):
        d.line([(x, 0), (x, H)], fill=(30, 58, 118), width=1)
    for y in range(0, H, 96):
        d.line([(0, y), (W, y)], fill=(30, 58, 118), width=1)
    return im


def nen(khung: str) -> Image.Image:
    return _nen_goc(khung).copy()


# ---------------------------------------------------------------- biểu tượng
def tam_giac_canh_bao(d: ImageDraw.ImageDraw, cx: int, cy: int, r: int, mau=VANG, dau=XANH):
    """Tam giác cảnh báo với dấu chấm than."""
    pts = [(cx, cy - r), (cx + r * 0.9, cy + r * 0.62), (cx - r * 0.9, cy + r * 0.62)]
    d.polygon(pts, fill=mau)
    d.line(pts + [pts[0]], fill=mau, width=max(2, r // 7), joint="curve")
    w = max(6, r // 7)
    d.rounded_rectangle((cx - w, cy - r * 0.38, cx + w, cy + r * 0.18), radius=w, fill=dau)
    d.ellipse((cx - w, cy + r * 0.30, cx + w, cy + r * 0.30 + 2 * w), fill=dau)


def co_do(d, x, y, h, mau=DO):
    """Lá cờ đỏ cắm trên cột."""
    d.line([(x, y), (x, y + h)], fill=(220, 225, 240), width=max(4, h // 14))
    d.polygon([(x, y), (x + h * 0.72, y + h * 0.2), (x, y + h * 0.42)], fill=mau)


def huy_hieu(d, cx, cy, r, so, mau=DO):
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=mau, outline=TRANG, width=max(2, r // 9))
    d.text((cx, cy), str(so), font=font(int(r * 1.15)), fill=TRANG, anchor="mm")


def dau_tich(d, cx, cy, r, mau=LUC):
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=mau)
    w = max(4, r // 5)
    d.line([(cx - r * 0.45, cy), (cx - r * 0.1, cy + r * 0.38), (cx + r * 0.5, cy - r * 0.38)], fill=TRANG, width=w, joint="curve")


def mui_ten(d, x1, y, x2, mau=VANG, day=10):
    d.line([(x1, y), (x2 - day * 2, y)], fill=mau, width=day)
    d.polygon([(x2, y), (x2 - day * 3, y - day * 2), (x2 - day * 3, y + day * 2)], fill=mau)


def the_bo_goc(d, box, mau, vien=None, r=28, dv=4):
    d.rounded_rectangle(box, radius=r, fill=mau, outline=vien, width=dv if vien else 0)


# ---------------------------------------------------------------- văn bản có đánh dấu chỗ đáng ngờ
def _tu(text: str):
    return [(m.start(), m.end(), m.group()) for m in re.finditer(r"\S+", text)]


def _chi_so_tu_nghi(text: str, cum: list[str]) -> dict[int, int]:
    """{chỉ số từ: số thứ tự cụm đáng ngờ (1..)}; cụm là chuỗi con (không phân biệt hoa thường) của text."""
    tu = _tu(text)
    ra: dict[int, int] = {}
    low = text.lower()
    for k, q in enumerate(cum, 1):
        q = (q or "").strip().lower()
        i = low.find(q) if q else -1
        if i < 0:
            continue
        for j, (a, b, _) in enumerate(tu):
            if a < i + len(q) and b > i and j not in ra:
                ra[j] = k
    return ra


def ve_van_ban(d, text: str, x: int, y: int, rong: int, f, mau=MUC_CHU, cum: list[str] | None = None,
               nhan_so: bool = True, gian: float = 1.32, noi_bat: int | None = None) -> int:
    """Vẽ đoạn văn; các cụm trong `cum` được tô hồng, viền đỏ, kèm huy hiệu số. Trả về y sau đoạn."""
    nd = d.textlength(" ", font=f)
    tu = _tu(text)
    chi = _chi_so_tu_nghi(text, cum or [])
    dong: list[list[tuple[int, str, float]]] = [[]]
    cx = 0.0
    for j, (_, _, w) in enumerate(tu):
        wl = d.textlength(w, font=f)
        if cx + wl > rong and dong[-1]:
            dong.append([])
            cx = 0.0
        dong[-1].append((j, w, cx))
        cx += wl + nd
    cao = int(f.size * gian)
    # tô trước, chữ sau
    hop: dict[int, list[float]] = {}
    for li, ds in enumerate(dong):
        yy = y + li * cao
        for j, w, px in ds:
            if j in chi:
                k = chi[j]
                a, b = x + px - 5, x + px + d.textlength(w, font=f) + 5
                bx = hop.setdefault((k, li) and (k * 1000 + li), [a, yy - 2, b, yy + cao - 6, k])
                bx[0], bx[2] = min(bx[0], a), max(bx[2], b)
    for a, b, c, e, k in hop.values():
        mo = noi_bat is None or noi_bat == k
        d.rounded_rectangle((a, b, c, e), radius=8, fill=DO_NHAT if mo else (240, 240, 244), outline=DO if mo else (200, 200, 208), width=3 if mo else 2)
    for li, ds in enumerate(dong):
        for j, w, px in ds:
            d.text((x + px, y + li * cao), w, font=f, fill=mau)
    if nhan_so:
        vistos = set()
        for key, (a, b, c, e, k) in sorted(hop.items()):
            if k in vistos:
                continue
            vistos.add(k)
            if noi_bat is None or noi_bat == k:
                huy_hieu(d, int(a) - 4, int(b) - 4, max(14, int(f.size * 0.48)), k)
    return y + len(dong) * cao


def do_cao_van_ban(d, text: str, rong: int, f, gian: float = 1.32) -> int:
    return len(cat_dong(d, text, f, rong)) * int(f.size * gian)


# ---------------------------------------------------------------- điện thoại và email
def ve_dien_thoai(d, box, kenh: str, nguoi_gui: str, dong: list[str], cum=None, co=30, noi_bat=None, tieu_de_email: str = ""):
    """Màn hình điện thoại giả lập. `kenh`: sms | email | chat | call. box=(x0,y0,x1,y1)."""
    x0, y0, x1, y1 = box
    d.rounded_rectangle((x0, y0, x1, y1), radius=64, fill=(8, 12, 24), outline=(120, 132, 164), width=5)
    m = 16
    sx0, sy0, sx1, sy1 = x0 + m, y0 + m, x1 - m, y1 - m
    d.rounded_rectangle((sx0, sy0, sx1, sy1), radius=50, fill=(244, 246, 252))
    d.rounded_rectangle((x0 + (x1 - x0) // 2 - 60, sy0 + 10, x0 + (x1 - x0) // 2 + 60, sy0 + 34), radius=12, fill=(8, 12, 24))
    fs = font(max(16, co - 10))
    d.text((sx0 + 34, sy0 + 12), "9:41", font=fs, fill=MUC_CHU)
    # đầu trang
    ht = sy0 + 60
    d.rectangle((sx0, ht, sx1, ht + 110), fill=(226, 232, 246))
    cxa, cya = sx0 + 60, ht + 55
    d.ellipse((cxa - 34, cya - 34, cxa + 34, cya + 34), fill=XAM_DAM)
    d.text((cxa, cya), (nguoi_gui[:1] or "?").upper(), font=font(36), fill=TRANG, anchor="mm")
    d.text((cxa + 54, cya - 8), nguoi_gui, font=font(co - 2), fill=MUC_CHU, anchor="lm")
    d.text((cxa + 54, cya + 26), {"sms": "Text message", "email": "Email", "chat": "Message request", "call": "Incoming call"}.get(kenh, ""), font=font(max(16, co - 12)), fill=XAM_DAM, anchor="lm")
    y = ht + 140
    f = font(co)
    rong_b = (sx1 - sx0) - 100
    if kenh == "email":
        d.text((sx0 + 32, y), "Subject:", font=font(co - 6), fill=XAM_DAM)
        y += int((co - 6) * 1.35)
        f2, ds, lh = vua_chu(d, tieu_de_email or "Important notice", (sx1 - sx0) - 64, 130, co + 2, co - 6)
        for t in ds:
            d.text((sx0 + 32, y), t, font=f2, fill=MUC_CHU)
            y += lh
        d.line([(sx0 + 24, y + 6), (sx1 - 24, y + 6)], fill=(200, 206, 220), width=2)
        y += 24
        for p in dong:
            y = ve_van_ban(d, p, sx0 + 32, y, (sx1 - sx0) - 64, f, cum=cum, noi_bat=noi_bat) + 14
        return
    if kenh == "call":
        cy = (ht + 110 + sy1) // 2 - 40
        d.ellipse((x0 + (x1 - x0) // 2 - 90, cy - 220, x0 + (x1 - x0) // 2 + 90, cy - 40), fill=XAM_DAM)
        chu_giua(d, (x0 + (x1 - x0) // 2, cy - 130), (nguoi_gui[:1] or "?").upper(), font(90))
        for i, p in enumerate(dong):
            f3, ds, lh = vua_chu(d, p, (sx1 - sx0) - 80, 200, co, co - 8)
            for t in ds:
                d.text((x0 + (x1 - x0) // 2, cy + 10 + i * 10), t, font=f3, fill=MUC_CHU, anchor="mt")
                cy += lh
        d.ellipse((sx0 + 70, sy1 - 190, sx0 + 160, sy1 - 100), fill=DO)
        d.ellipse((sx1 - 160, sy1 - 190, sx1 - 70, sy1 - 100), fill=LUC)
        return
    for p in dong:
        ancho = (sx1 - sx0) - 100
        h = do_cao_van_ban(d, p, ancho - 40, f)
        d.rounded_rectangle((sx0 + 24, y, sx0 + 24 + ancho, y + h + 36), radius=30, fill=TRANG, outline=(214, 220, 236), width=2)
        y2 = ve_van_ban(d, p, sx0 + 44, y + 16, ancho - 40, f, cum=cum, noi_bat=noi_bat)
        y = y2 + 36
    d.rounded_rectangle((sx0 + 24, sy1 - 90, sx1 - 24, sy1 - 30), radius=30, fill=(232, 236, 246), outline=(210, 216, 232), width=2)
    d.text((sx0 + 60, sy1 - 60), "Text message", font=font(max(16, co - 10)), fill=(150, 158, 178), anchor="lm")


# ---------------------------------------------------------------- các cảnh
def _canh_dai_phai(d, W, H, tieu, nhan, so=None):
    pass


def ve_mo_dau(khung: str, nhan: str, tieu_de: str) -> Image.Image:
    im = nen(khung)
    d = ImageDraw.Draw(im)
    W, H = KHO[khung]
    if khung == "dai":
        tam_giac_canh_bao(d, 430, 470, 250)
        d.rounded_rectangle((760, 250, 760 + int(d.textlength(nhan, font=font(46))) + 60, 322), radius=36, fill=DO)
        d.text((790, 286), nhan, font=font(46), fill=TRANG, anchor="lm")
        f, ds, lh = vua_chu(d, tieu_de, 1000, 420, 112, 56)
        for i, t in enumerate(ds):
            d.text((760, 360 + i * lh), t, font=f, fill=VANG if i == len(ds) - 1 else TRANG)
    else:
        tam_giac_canh_bao(d, W // 2, 560, 200)
        w = int(d.textlength(nhan, font=font(46))) + 70
        d.rounded_rectangle((W // 2 - w // 2, 820, W // 2 + w // 2, 896), radius=38, fill=DO)
        chu_giua(d, (W // 2, 858), nhan, font(46))
        f, ds, lh = vua_chu(d, tieu_de, 920, 360, 96, 52)
        for i, t in enumerate(ds):
            chu_giua(d, (W // 2, 990 + i * lh + lh // 2), t, f, VANG if i == len(ds) - 1 else TRANG)
    return im


def ve_tin_nhan(khung: str, kenh: str, nguoi_gui: str, dong: list[str], cum: list[str] | None = None, noi_bat: int | None = None,
                tieu_email: str = "", ghi_chu: str = "", nhan: str = "EXAMPLE OF A SCAM MESSAGE") -> Image.Image:
    """Điện thoại giả lập; có `cum` thì đánh dấu đỏ chỗ đáng ngờ. `ghi_chu`: dòng giải thích cạnh điện thoại (bản dài)."""
    im = nen(khung)
    d = ImageDraw.Draw(im)
    W, H = KHO[khung]
    if khung == "dai":
        ve_dien_thoai(d, (170, 50, 170 + 650, 50 + 860), kenh, nguoi_gui, dong, cum, co=33, noi_bat=noi_bat, tieu_de_email=tieu_email)
        x = 900
        d.rounded_rectangle((x, 130, x + int(d.textlength(nhan, font=font(34))) + 50, 190), radius=30, fill=XANH3)
        d.text((x + 26, 160), nhan, font=font(34), fill=VANG, anchor="lm")
        if cum:
            y = 250
            for k, q in enumerate(cum, 1):
                if noi_bat is not None and k != noi_bat:
                    continue
                huy_hieu(d, x + 40, y + 40, 40, k)
                f = font(60)
                for t in cat_dong(d, q.rstrip(".,"), f, 800)[:2]:
                    d.text((x + 110, y + 4), t, font=f, fill=TRANG)
                    y += 72
                y += 40
        if ghi_chu:
            f, ds, lh = vua_chu(d, ghi_chu, 880, 300, 72, 36)
            y = 520 if noi_bat is not None else 640
            for t in ds:
                d.text((x, y), t, font=f, fill=VANG)
                y += lh
    else:
        top = 280
        ve_dien_thoai(d, (60, top, W - 60, top + 1060), kenh, nguoi_gui, dong, cum, co=44, noi_bat=noi_bat, tieu_de_email=tieu_email)
    return im


def ve_co_do(khung: str, so: int, tong: int, nhan: str, giai_thich: str = "") -> Image.Image:
    """Thẻ "Red flag n"."""
    im = nen(khung)
    d = ImageDraw.Draw(im)
    W, H = KHO[khung]
    if khung == "dai":
        the_bo_goc(d, (200, 150, W - 200, 820), (255, 255, 255), DO, 40, 8)
        d.rectangle((200, 150, W - 200, 290), fill=DO)
        d.rounded_rectangle((200, 150, W - 200, 290), radius=40, fill=DO)
        d.rectangle((200, 230, W - 200, 290), fill=DO)
        co_do(d, 270, 175, 90, TRANG)
        d.text((400, 222), f"RED FLAG {so} OF {tong}", font=font(70), fill=TRANG, anchor="lm")
        f, ds, lh = vua_chu(d, nhan, W - 520, 330, 120, 56)
        y = 330 + (400 - len(ds) * lh) // 2
        for t in ds:
            d.text((260, y), t, font=f, fill=MUC_CHU)
            y += lh
    else:
        the_bo_goc(d, (80, 330, W - 80, 1180), (255, 255, 255), DO, 44, 8)
        d.rounded_rectangle((80, 330, W - 80, 480), radius=44, fill=DO)
        d.rectangle((80, 420, W - 80, 480), fill=DO)
        co_do(d, 150, 350, 100, TRANG)
        d.text((270, 405), f"RED FLAG {so} OF {tong}", font=font(60), fill=TRANG, anchor="lm")
        f, ds, lh = vua_chu(d, nhan, W - 260, 560, 112, 54)
        y = 500 + (620 - len(ds) * lh) // 2
        for t in ds:
            d.text((130, y), t, font=f, fill=MUC_CHU)
            y += lh
    return im


def ve_ly_do(khung: str, tieu: str, muc: list[str], hien: int | None = None) -> Image.Image:
    """"Why it works": các thẻ nhãn ngắn (urgency, fear...)."""
    im = nen(khung)
    d = ImageDraw.Draw(im)
    W, H = KHO[khung]
    hien = len(muc) if hien is None else hien
    mau = [(232, 56, 56), (240, 150, 30), (60, 130, 220), (150, 90, 210), (52, 170, 130)]
    if khung == "dai":
        d.text((W // 2, 130), tieu, font=font(70), fill=VANG, anchor="mm")
        n = max(1, len(muc))
        rong = min(520, (W - 200 - 40 * (n - 1)) // n)
        x0 = (W - (rong * n + 40 * (n - 1))) // 2
        for i, t in enumerate(muc):
            if i >= hien:
                break
            x = x0 + i * (rong + 40)
            the_bo_goc(d, (x, 250, x + rong, 740), mau[i % 5], None, 36)
            huy_hieu(d, x + 60, 320, 40, i + 1, (255, 255, 255))
            d.text((x + 60, 320), str(i + 1), font=font(46), fill=mau[i % 5], anchor="mm")
            f, ds, lh = vua_chu(d, t, rong - 70, 360, 70, 36)
            y = 400 + (330 - len(ds) * lh) // 2
            for s in ds:
                d.text((x + 36, y), s, font=f, fill=TRANG)
                y += lh
    else:
        d.text((W // 2, 360), tieu, font=font(64), fill=VANG, anchor="mm")
        for i, t in enumerate(muc[:5]):
            if i >= hien:
                break
            y = 440 + i * 200
            the_bo_goc(d, (80, y, W - 80, y + 170), mau[i % 5], None, 36)
            d.ellipse((110, y + 40, 200, y + 130), fill=TRANG)
            chu_giua(d, (155, y + 85), str(i + 1), font(54), mau[i % 5])
            f, ds, lh = vua_chu(d, t, W - 420, 140, 62, 34)
            yy = y + (170 - len(ds) * lh) // 2
            for s in ds:
                d.text((230, yy), s, font=f, fill=TRANG)
                yy += lh
    return im


def ve_checklist(khung: str, tieu: str, muc: list[str], xong: int, mau_tieu=VANG, so_muc: bool = False) -> Image.Image:
    """Danh sách có ô tích; `xong` mục đầu đã tích, mục `xong-1` nổi bật."""
    im = nen(khung)
    d = ImageDraw.Draw(im)
    W, H = KHO[khung]
    n = max(1, len(muc))
    if khung == "dai":
        d.text((W // 2, 120), tieu, font=font(66), fill=mau_tieu, anchor="mm")
        cao = min(130, 680 // n)
        y0 = 210 + max(0, (700 - cao * n) // 2)
        for i, t in enumerate(muc):
            y = y0 + i * cao
            tich = i < xong
            nb = i == xong - 1
            the_bo_goc(d, (200, y, W - 200, y + cao - 14), (255, 255, 255) if nb else XANH3, VANG if nb else None, 26, 5)
            ox, oy = 260, y + (cao - 14) // 2
            if tich:
                dau_tich(d, ox, oy, 32)
            else:
                d.ellipse((ox - 32, oy - 32, ox + 32, oy + 32), outline=(150, 170, 210), width=5)
            f, ds, lh = vua_chu(d, t, W - 640, cao - 24, 52, 28)
            yy = oy - len(ds) * lh // 2
            for s in ds:
                d.text((330, yy), s, font=f, fill=MUC_CHU if nb else (TRANG if tich else (170, 185, 220)))
                yy += lh
    else:
        d.text((W // 2, 350), tieu, font=font(60), fill=mau_tieu, anchor="mm")
        cao = min(190, 880 // n)
        for i, t in enumerate(muc):
            y = 430 + i * cao
            tich = i < xong
            nb = i == xong - 1
            the_bo_goc(d, (70, y, W - 70, y + cao - 16), (255, 255, 255) if nb else XANH3, VANG if nb else None, 30, 5)
            ox, oy = 140, y + (cao - 16) // 2
            if tich:
                dau_tich(d, ox, oy, 36)
            else:
                d.ellipse((ox - 36, oy - 36, ox + 36, oy + 36), outline=(150, 170, 210), width=5)
            f, ds, lh = vua_chu(d, t, W - 330, cao - 34, 56, 28)
            yy = oy - len(ds) * lh // 2
            for s in ds:
                d.text((210, yy), s, font=f, fill=MUC_CHU if nb else (TRANG if tich else (170, 185, 220)))
                yy += lh
    return im


def ve_dong_tien(khung: str, nut: list[str], canh_bao: str = "") -> Image.Image:
    """Sơ đồ dòng tiền: các hộp nối bằng mũi tên (bản dài ngang, Short xếp dọc); chữ cuối đánh dấu đỏ."""
    im = nen(khung)
    d = ImageDraw.Draw(im)
    W, H = KHO[khung]
    n = max(2, min(4, len(nut)))
    nut = nut[:n]
    if khung == "dai":
        rong = 340
        kh = (W - 240 - rong * n) // (n - 1) if n > 1 else 0
        for i, t in enumerate(nut):
            x = 120 + i * (rong + kh)
            cuoi = i == n - 1
            the_bo_goc(d, (x, 330, x + rong, 600), DO if cuoi else XANH3, TRANG, 34, 4)
            f, ds, lh = vua_chu(d, t, rong - 50, 210, 50, 28)
            yy = 465 - len(ds) * lh // 2
            for s in ds:
                chu_giua(d, (x + rong // 2, yy + lh // 2), s, f)
                yy += lh
            if i < n - 1:
                mui_ten(d, x + rong + 18, 465, x + rong + kh - 18)
        if canh_bao:
            f, ds, lh = vua_chu(d, canh_bao, 1400, 150, 54, 30)
            y = 700
            for s in ds:
                chu_giua(d, (W // 2, y + lh // 2), s, f, VANG)
                y += lh
    else:
        cao = 230
        kh = 110
        y0 = 400
        for i, t in enumerate(nut):
            y = y0 + i * (cao + kh)
            cuoi = i == n - 1
            the_bo_goc(d, (140, y, W - 140, y + cao), DO if cuoi else XANH3, TRANG, 34, 4)
            f, ds, lh = vua_chu(d, t, W - 380, cao - 40, 58, 30)
            yy = y + cao // 2 - len(ds) * lh // 2
            for s in ds:
                chu_giua(d, (W // 2, yy + lh // 2), s, f)
                yy += lh
            if i < n - 1:
                cx = W // 2
                d.line([(cx, y + cao + 12), (cx, y + cao + kh - 40)], fill=VANG, width=12)
                d.polygon([(cx, y + cao + kh - 8), (cx - 30, y + cao + kh - 52), (cx + 30, y + cao + kh - 52)], fill=VANG)
    return im


def ve_bao_cao(khung: str, tieu: str, muc: list[dict], hien: int) -> Image.Image:
    """Danh sách nơi báo cáo: mỗi mục {"nhan": "Report it", "noi": "reportfraud.ftc.gov"}; `hien` mục đầu đã hiện."""
    im = nen(khung)
    d = ImageDraw.Draw(im)
    W, H = KHO[khung]
    n = max(1, len(muc))
    if khung == "dai":
        d.text((W // 2, 120), tieu, font=font(66), fill=VANG, anchor="mm")
        cao = min(150, 700 // n)
        for i, m in enumerate(muc):
            if i >= hien:
                break
            y = 210 + i * cao
            nb = i == hien - 1
            the_bo_goc(d, (170, y, W - 170, y + cao - 14), TRANG if nb else XANH3, VANG if nb else None, 26, 5)
            huy_hieu(d, 240, y + (cao - 14) // 2, 34, i + 1, XANH3 if not nb else DO)
            d.text((320, y + (cao - 14) // 2 - 4), m["noi"], font=font(min(60, cao - 50)), fill=MUC_CHU if nb else VANG, anchor="lm")
            d.text((W - 210, y + (cao - 14) // 2), m["nhan"], font=font(min(38, cao - 80)), fill=XAM_DAM if nb else XAM, anchor="rm")
    else:
        d.text((W // 2, 350), tieu, font=font(58), fill=VANG, anchor="mm")
        cao = min(200, 880 // n)
        for i, m in enumerate(muc):
            if i >= hien:
                break
            y = 430 + i * cao
            nb = i == hien - 1
            the_bo_goc(d, (70, y, W - 70, y + cao - 16), TRANG if nb else XANH3, VANG if nb else None, 28, 5)
            huy_hieu(d, 140, y + (cao - 16) // 2, 36, i + 1, XANH3 if not nb else DO)
            f, ds, lh = vua_chu(d, m["noi"], W - 330, 70, 58, 30)
            d.text((210, y + 22), ds[0], font=f, fill=MUC_CHU if nb else VANG)
            d.text((210, y + cao - 66), m["nhan"], font=font(34), fill=XAM_DAM if nb else XAM)
    return im


def ve_ket(khung: str, dong1: str, dong2: str) -> Image.Image:
    im = nen(khung)
    d = ImageDraw.Draw(im)
    W, H = KHO[khung]
    if khung == "dai":
        tam_giac_canh_bao(d, W // 2, 300, 150)
        f1, ds1, lh1 = vua_chu(d, dong1, 1500, 240, 96, 48)
        y = 520
        for t in ds1:
            chu_giua(d, (W // 2, y + lh1 // 2), t, f1)
            y += lh1
        f2, ds2, lh2 = vua_chu(d, dong2, 1400, 140, 56, 30)
        for t in ds2:
            chu_giua(d, (W // 2, y + 30 + lh2 // 2), t, f2, VANG)
            y += lh2
    else:
        tam_giac_canh_bao(d, W // 2, 560, 170)
        f1, ds1, lh1 = vua_chu(d, dong1, 920, 360, 92, 48)
        y = 780
        for t in ds1:
            chu_giua(d, (W // 2, y + lh1 // 2), t, f1)
            y += lh1
        f2, ds2, lh2 = vua_chu(d, dong2, 900, 200, 56, 30)
        for t in ds2:
            chu_giua(d, (W // 2, y + 30 + lh2 // 2), t, f2, VANG)
            y += lh2
    return im


def ve_thumbnail(chu: str, kenh_tin: str | None, rong: int = 1280, cao: int = 720) -> Image.Image:
    """Thumbnail 3-4 chữ hook to + tam giác cảnh báo + điện thoại có dấu đỏ."""
    im = Image.new("RGB", (rong, cao), XANH)
    px = im.load()
    for y in range(cao):
        t = y / cao
        c = tuple(int(a + (b - a) * t) for a, b in zip(XANH3, XANH))
        for x in range(rong):
            px[x, y] = c
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, rong, 22), fill=DO)
    d.rectangle((0, cao - 22, rong, cao), fill=DO)
    # điện thoại nghiêng nhẹ bên phải
    ph = Image.new("RGBA", (420, 640), (0, 0, 0, 0))
    pd = ImageDraw.Draw(ph)
    pd.rounded_rectangle((0, 0, 419, 639), radius=50, fill=(8, 12, 24), outline=(150, 162, 194), width=4)
    pd.rounded_rectangle((14, 14, 405, 625), radius=40, fill=(244, 246, 252))
    pd.rounded_rectangle((40, 80, 380, 280), radius=24, fill=TRANG, outline=(214, 220, 236), width=2)
    pd.rounded_rectangle((60, 150, 360, 196), radius=8, fill=DO_NHAT, outline=DO, width=3)
    pd.rounded_rectangle((60, 100, 250, 124), radius=6, fill=(205, 210, 224))
    pd.rounded_rectangle((60, 214, 300, 238), radius=6, fill=(205, 210, 224))
    pd.rounded_rectangle((40, 320, 380, 470), radius=24, fill=TRANG, outline=(214, 220, 236), width=2)
    pd.rounded_rectangle((60, 350, 360, 376), radius=6, fill=(205, 210, 224))
    pd.rounded_rectangle((60, 396, 300, 422), radius=6, fill=(205, 210, 224))
    ph = ph.rotate(-8, expand=True, resample=Image.BICUBIC)
    im.paste(ph, (rong - 470, 40), ph)
    d = ImageDraw.Draw(im)
    tam_giac_canh_bao(d, rong - 230, 170, 100)
    tu = " ".join(str(chu).upper().split()[:4]).split()
    txt = " ".join(tu)
    f, ds, lh = vua_chu(d, txt, 760, 560, 190, 90, 1.08)
    y = (cao - len(ds) * lh) // 2
    for i, t in enumerate(ds):
        mau = VANG if i == len(ds) - 1 else TRANG
        for dx, dy in ((-4, 0), (4, 0), (0, -4), (0, 4), (4, 4), (-4, -4)):
            d.text((60 + dx, y + dy), t, font=f, fill=(0, 0, 0))
        d.text((60, y), t, font=f, fill=mau)
        y += lh
    return im


def luu(im: Image.Image, duong: str | Path) -> Path:
    duong = Path(duong)
    duong.parent.mkdir(parents=True, exist_ok=True)
    im.save(duong, "PNG")
    return duong
