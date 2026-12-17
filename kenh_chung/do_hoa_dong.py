"""Cảnh đồ hoạ ĐỘNG: khung hình là hàm của thời gian, vẽ bằng OpenCV + Pillow (không cần GPU, không cần trình duyệt).

Cảnh trong `dung_video.dung` có thêm khoá "dong" (dict) thì được vẽ ở đây thay cho ảnh/clip:

    {"loai": "mo_dau",   "nhan": "KINH TẾ", "chu": "Tiêu đề lớn", "noi_bat": ["182", "tỷ"]}
    {"loai": "so_lieu",  "so": "hơn 182 tỷ đồng", "nhan": "Tổng mức đầu tư"}
    {"loai": "ban_do",   "anh": "ban_do.png", "diem": [x, y], "ten": "Gia Lai", "zoom": 2.4}
    {"loai": "cau_lon",  "hinh": "tai_lieu"}        # cả câu đọc hiện lớn, sáng dần theo giọng, kèm hình vẽ nét
    {"loai": "moc_nam",  "nam": "1274 BC", "cac": ["1650 BC", "1274 BC", "1258 BC"], "vi_tri": 1}   # năm lớn + thước các mốc của video
    + tuỳ chọn "nen": "dong_muc" | "luoi" | "cot" | "cheo" | "sao"

Các cảnh động liền nhau dùng chung một nền trôi liên tục, chỉ nội dung thay đổi, nên không có vết cắt.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

LOAI = ("mo_dau", "so_lieu", "ban_do", "cau_lon", "moc_nam")
BO_CUC = {
    "short": dict(W=1080, H=1920, cx=540, cy=800, maxw=900, cao=820),
    "dai": dict(W=1920, H=1080, cx=960, cy=440, maxw=1500, cao=640),
}
VAO, RA = 0.45, 0.22


# ---------------------------------------------------------------- nhịp chuyển động
def kep(x: float, a: float = 0.0, b: float = 1.0) -> float:
    return a if x < a else b if x > b else x


def ra_nhanh(x: float) -> float:
    return 1.0 if x >= 1 else 1 - 2 ** (-10 * max(x, 0.0))


def vao_ra(x: float) -> float:
    x = kep(x)
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def bat(x: float) -> float:
    x = kep(x)
    return 1 + 2.4 * (x - 1) ** 3 + 1.4 * (x - 1) ** 2


def thoi_gian_tu(text: str, t0: float, t1: float) -> list[tuple[str, float, float]]:
    """Chia thời gian câu cho từng từ theo độ dài chữ (dấu câu tính thêm khoảng nghỉ)."""
    tu = text.split()
    nang = [len(w) + 1.5 + (3 if w[-1] in ",;:" else 0) for w in tu]
    tong, t, kq = sum(nang) or 1, t0, []
    for w, n in zip(tu, nang):
        d = (t1 - t0) * n / tong
        kq.append((w, t, t + d))
        t += d
    return kq


# ---------------------------------------------------------------- nền
class Nen:
    """Nền = gradient tĩnh + lớp hoạ tiết trôi chậm liên tục theo thời gian toàn video."""

    def __init__(self, W: int, H: int, cfg: dict, kieu: str = "luoi", seed: int = 7):
        m = cfg["mau"]
        nen = np.array(m["the_nen"], np.float32)
        if nen.mean() > 70:                       # nền thẻ sáng (cấu hình mặc định): hạ xuống cho chữ trắng nổi
            nen *= 0.35
        nhan = np.array(m["nhan"], np.float32)
        self.W, self.H, self.le = W, H, 130
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        u = np.clip(1.15 - np.hypot((xx - W * 0.5) / W, (yy - H * 0.40) / H) * 1.25, 0.25, 1.0)[..., None]
        base = nen * 0.55 + (nen * 1.75 + 10) * u * 0.72
        self.goc = np.clip(base[..., ::-1], 0, 255).astype(np.uint8)
        g = np.random.default_rng(seed)
        tw, th = W + 2 * self.le, H + 2 * self.le
        a = self._hoa_tiet(kieu, tw, th, g)
        mau = (nhan * 0.35 + np.array([120, 150, 200]) * 0.65)[::-1]
        self.lop = np.clip(a[..., None] * mau, 0, 255).astype(np.uint8)

    @staticmethod
    def _hoa_tiet(kieu: str, w: int, h: int, g) -> np.ndarray:
        im = np.zeros((h, w), np.uint8)
        if kieu == "dong_muc":
            f = cv2.resize(g.standard_normal((h // 160 + 4, w // 160 + 4)).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
            f = cv2.GaussianBlur(cv2.resize(f, (w // 4, h // 4)), (0, 0), 14)
            f = cv2.resize(f, (w, h), interpolation=cv2.INTER_CUBIC) * 7
            gx, gy = cv2.Sobel(f, cv2.CV_32F, 1, 0), cv2.Sobel(f, cv2.CV_32F, 0, 1)
            kc = np.abs(f - np.round(f)) / (np.hypot(gx, gy) / 8 + 1e-4)
            return np.clip(2.0 - kc, 0, 1) * 0.30
        if kieu == "cot":
            x = 0
            while x < w:
                c = int(h * g.uniform(0.14, 0.36))
                cv2.rectangle(im, (x, h - c), (x + 54, h), int(g.integers(20, 40)), -1)
                x += 78
            return im / 255.0 * 0.6
        if kieu == "cheo":
            for i in range(-h, w, 240):
                cv2.line(im, (i, h), (i + h, 0), 40, 84, cv2.LINE_AA)
            return im / 255.0 * 0.75
        if kieu == "sao":
            for _ in range(int(w * h / 9000)):
                x, y, r = int(g.integers(w)), int(g.integers(h)), g.random()
                cv2.circle(im, (x, y), 1 if r < 0.8 else 2 if r < 0.97 else 3, int(g.integers(90, 255)), -1, cv2.LINE_AA)
            return im / 255.0 * 0.75
        for x in range(0, w, 108):
            cv2.line(im, (x, 0), (x, h), 34, 1)
        for y in range(0, h, 108):
            cv2.line(im, (0, y), (w, y), 34, 1)
        for x in range(0, w, 216):
            for y in range(0, h, 216):
                cv2.line(im, (x - 9, y), (x + 9, y), 130, 2)
                cv2.line(im, (x, y - 9), (x, y + 9), 130, 2)
        return im / 255.0

    def khung(self, t: float) -> np.ndarray:
        dx = self.le + (self.le - 6) * math.sin(t * 2 * math.pi / 46)
        dy = self.le + (self.le - 6) * math.cos(t * 2 * math.pi / 58)
        M = np.float32([[1, 0, -dx], [0, 1, -dy]])
        return cv2.add(self.goc, cv2.warpAffine(self.lop, M, (self.W, self.H), flags=cv2.INTER_LINEAR))


# ---------------------------------------------------------------- chữ
def _f(p: str, pt: int):
    return ImageFont.truetype(p, int(pt))


_D = ImageDraw.Draw(Image.new("RGB", (4, 4)))


def ngat_dong(text: str, f, maxw: float) -> list[str]:
    dong, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if _D.textlength(t, font=f) <= maxw or not cur:
            cur = t
        else:
            dong.append(cur)
            cur = w
    return dong + ([cur] if cur else [])


def can_dong(text: str, f, maxw: float) -> list[str]:
    """Ngắt dòng cân đối: thu hẹp bề ngang tới mức số dòng chưa tăng, tránh một từ lẻ ở dòng cuối."""
    ds = ngat_dong(text, f, maxw)
    w = maxw
    while len(ds) > 1 and w > maxw * 0.55:
        thu = ngat_dong(text, f, w - 24)
        if len(thu) > len(ds):
            break
        ds, w = thu, w - 24
    return ds


def vua_khung(text: str, font_p: str, maxw: int, maxh: int, pt_max: int, pt_min: int = 34, gian: float = 1.22):
    """Cỡ chữ lớn nhất để text nằm trong maxw x maxh. Trả về (font, các dòng, bước dòng)."""
    for pt in range(pt_max, pt_min - 1, -4):
        f = _f(font_p, pt)
        ds = ngat_dong(text, f, maxw)
        if len(ds) * pt * gian <= maxh and all(_D.textlength(x, font=f) <= maxw for x in ds):
            break
    return f, can_dong(text, f, maxw), int(f.size * gian)


def lop_chu(text: str, f, mau, vien: int = 0):
    """Một cụm chữ thành lớp phủ; `goc` = lề để đặt đúng điểm gốc chữ."""
    from .dung_video import Lop
    le = 10 + vien
    w, h = int(_D.textlength(text, font=f)) + 2 * le, int(f.size * 1.45) + 2 * le
    im = Image.new("RGBA", (w, h), tuple(mau[:3]) + (0,))
    ImageDraw.Draw(im).text((le, le), text, font=f, fill=tuple(mau[:3]) + (255,), stroke_width=vien, stroke_fill=(0, 0, 0, 255))
    lop = Lop(im, 0, 0)
    lop.goc = le
    return lop


def dat(fr, lop, x: float, y: float, a: float = 1.0) -> None:
    lop.ve(fr, a, dx=int(round(x)) - getattr(lop, "goc", 0), dy=int(round(y)) - getattr(lop, "goc", 0))


def _chip(text: str, font_p: str, pt: int, nen, chu):
    from .dung_video import Lop
    f = _f(font_p, pt)
    w, h = int(_D.textlength(text, font=f)) + int(pt * 1.1), int(pt * 1.75)
    im = Image.new("RGBA", (w, h), tuple(nen) + (0,))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, w, h), fill=tuple(nen) + (255,))
    d.text((w / 2, h / 2), text, font=f, fill=tuple(chu) + (255,), anchor="mm")
    return Lop(im, 0, 0)


# ---------------------------------------------------------------- hình vẽ nét (toạ độ 0..1)
def _cung(cx, cy, r, a0=0, a1=360, n=40, ry=None):
    ry = r if ry is None else ry
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * i / n)), cy + ry * math.sin(math.radians(a0 + (a1 - a0) * i / n)))
            for i in range(n + 1)]


def _hop(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]


def _nguoi(cx, k=1.0):
    return [_cung(cx, 0.5 - 0.2 * k, 0.11 * k), _cung(cx, 0.5 + 0.28 * k, 0.21 * k, 180, 360, ry=0.28 * k) + [(cx - 0.21 * k, 0.5 + 0.28 * k)]]


def _xoay(chieu=1):
    return [[(0.5 + (0.07 + 0.36 * i / 40) * math.cos(chieu * i * 0.11 + p), 0.5 + (0.07 + 0.36 * i / 40) * math.sin(chieu * i * 0.11 + p))
             for i in range(41)] for p in (0, 2.094, 4.189)] + [_cung(0.5, 0.5, 0.05)]


HINH = {
    "tai_lieu": [[(0.64, 0.08), (0.2, 0.08), (0.2, 0.92), (0.8, 0.92), (0.8, 0.24), (0.64, 0.08), (0.64, 0.24), (0.8, 0.24)],
                 [(0.32, 0.42), (0.68, 0.42)], [(0.32, 0.56), (0.68, 0.56)], [(0.32, 0.7), (0.54, 0.7)]],
    "tru_so": [[(0.08, 0.36), (0.5, 0.1), (0.92, 0.36), (0.08, 0.36)], *[[(x, 0.44), (x, 0.78)] for x in (0.2, 0.4, 0.6, 0.8)],
               [(0.08, 0.86), (0.92, 0.86)]],
    "duong": [[(0.36, 0.12), (0.06, 0.9)], [(0.64, 0.12), (0.94, 0.9)], [(0.5, 0.14), (0.5, 0.28)], [(0.5, 0.4), (0.5, 0.58)], [(0.5, 0.7), (0.5, 0.9)]],
    "mua": [_cung(0.34, 0.42, 0.17, 100, 270) + _cung(0.52, 0.3, 0.19, 200, 340) + _cung(0.72, 0.44, 0.15, 270, 440) + [(0.31, 0.59)],
            [(0.34, 0.7), (0.28, 0.88)], [(0.52, 0.7), (0.46, 0.92)], [(0.7, 0.7), (0.64, 0.88)]],
    "bao": _xoay(), "ret": [[(0.5 + 0.4 * math.cos(a), 0.5 + 0.4 * math.sin(a)), (0.5 - 0.4 * math.cos(a), 0.5 - 0.4 * math.sin(a))] for a in (0.524, 1.571, 2.618)]
    + [[(0.5 + 0.38 * math.cos(a + .2), 0.5 + 0.38 * math.sin(a + .2)), (0.5 + 0.25 * math.cos(a), 0.5 + 0.25 * math.sin(a)),
        (0.5 + 0.38 * math.cos(a - .2), 0.5 + 0.38 * math.sin(a - .2))] for a in (0.524, 1.571, 2.618, 3.665, 4.712, 5.76)],
    "nang": [_cung(0.5, 0.5, 0.2)] + [[(0.5 + 0.29 * math.cos(a), 0.5 + 0.29 * math.sin(a)), (0.5 + 0.42 * math.cos(a), 0.5 + 0.42 * math.sin(a))]
                                    for a in [i * math.pi / 4 for i in range(8)]],
    "bieu_do": [[(0.1, 0.08), (0.1, 0.9), (0.94, 0.9)], [(0.2, 0.72), (0.4, 0.5), (0.56, 0.6), (0.86, 0.22)], [(0.68, 0.22), (0.86, 0.22), (0.86, 0.4)]],
    "tien": [_cung(0.5, 0.5, 0.4), _cung(0.5, 0.5, 0.31), [(0.36, 0.5), (0.5, 0.36), (0.64, 0.5), (0.5, 0.64), (0.36, 0.5)]],
    "nguoi": _nguoi(0.5, 1.35), "nhom_nguoi": _nguoi(0.5, 1.1) + _nguoi(0.15, 0.7) + _nguoi(0.85, 0.7),
    "lich": [_hop(0.12, 0.18, 0.88, 0.9), [(0.12, 0.38), (0.88, 0.38)], [(0.32, 0.08), (0.32, 0.26)], [(0.68, 0.08), (0.68, 0.26)],
             [(0.34, 0.64), (0.46, 0.76), (0.68, 0.52)]],
    "dia_cau": [_cung(0.5, 0.5, 0.41), _cung(0.5, 0.5, 0.18, ry=0.41), [(0.09, 0.5), (0.91, 0.5)], [(0.16, 0.29), (0.84, 0.29)], [(0.16, 0.71), (0.84, 0.71)]],
    "truong": [[(0.04, 0.38), (0.5, 0.16), (0.96, 0.38), (0.5, 0.6), (0.04, 0.38)], [(0.24, 0.48), (0.24, 0.72), (0.5, 0.84), (0.76, 0.72), (0.76, 0.48)],
               [(0.96, 0.38), (0.96, 0.7)]],
    "y_te": [[(0.36, 0.1), (0.64, 0.1), (0.64, 0.36), (0.9, 0.36), (0.9, 0.64), (0.64, 0.64), (0.64, 0.9), (0.36, 0.9), (0.36, 0.64), (0.1, 0.64),
              (0.1, 0.36), (0.36, 0.36), (0.36, 0.1)]],
    "can_ly": [[(0.5, 0.1), (0.5, 0.9)], [(0.3, 0.9), (0.7, 0.9)], [(0.12, 0.24), (0.88, 0.24)], [(0.12, 0.24), (0.0, 0.58), (0.24, 0.58), (0.12, 0.24)],
               [(0.88, 0.24), (0.76, 0.58), (1.0, 0.58), (0.88, 0.24)]],
    "nha_may": [[(0.06, 0.9), (0.06, 0.46), (0.3, 0.62), (0.3, 0.46), (0.54, 0.62), (0.54, 0.46), (0.66, 0.54), (0.7, 0.12), (0.84, 0.12), (0.9, 0.9), (0.06, 0.9)],
                [(0.2, 0.76), (0.3, 0.76)], [(0.44, 0.76), (0.54, 0.76)]],
    "may_bay": [[(0.5, 0.04), (0.57, 0.16), (0.57, 0.38), (0.96, 0.62), (0.96, 0.7), (0.57, 0.6), (0.56, 0.8), (0.7, 0.92), (0.5, 0.88), (0.3, 0.92),
                 (0.44, 0.8), (0.43, 0.6), (0.04, 0.7), (0.04, 0.62), (0.43, 0.38), (0.43, 0.16), (0.5, 0.04)]],
    "tau": [[(0.06, 0.6), (0.94, 0.6), (0.8, 0.82), (0.2, 0.82), (0.06, 0.6)], _hop(0.24, 0.42, 0.46, 0.6), _hop(0.46, 0.42, 0.68, 0.6), _hop(0.35, 0.24, 0.57, 0.42),
            [(0.02, 0.92), (0.18, 0.87), (0.34, 0.92), (0.5, 0.87), (0.66, 0.92), (0.82, 0.87), (0.98, 0.92)]],
    "nha": [[(0.06, 0.5), (0.5, 0.1), (0.94, 0.5)], [(0.18, 0.42), (0.18, 0.9), (0.82, 0.9), (0.82, 0.42)], [(0.42, 0.9), (0.42, 0.62), (0.58, 0.62), (0.58, 0.9)]],
    "loi_noi": [[(0.1, 0.14), (0.9, 0.14), (0.9, 0.68), (0.46, 0.68), (0.26, 0.9), (0.26, 0.68), (0.1, 0.68), (0.1, 0.14)], [(0.26, 0.34), (0.74, 0.34)], [(0.26, 0.5), (0.6, 0.5)]],
    "kinh_lup": [_cung(0.42, 0.42, 0.3, 45, 405), [(0.64, 0.64), (0.92, 0.92)], _cung(0.42, 0.42, 0.18, 190, 260)],
    "dien": [[(0.58, 0.04), (0.2, 0.56), (0.48, 0.56), (0.4, 0.96), (0.8, 0.4), (0.52, 0.4), (0.58, 0.04)]],
    "la_cay": [[(0.14, 0.9), (0.4, 0.6)], [(0.2, 0.76)] + _cung(0.56, 0.46, 0.36, 150, 270) + [(0.9, 0.1)] + _cung(0.54, 0.46, 0.36, 0, 120) + [(0.2, 0.76)], [(0.4, 0.6), (0.72, 0.3)]],
    "song": [[(0.04 + 0.92 * i / 40, y + 0.06 * math.sin(i * 0.62)) for i in range(41)] for y in (0.28, 0.5, 0.72)],
    "nui": [[(0.02, 0.86), (0.34, 0.26), (0.54, 0.6), (0.68, 0.42), (0.98, 0.86), (0.02, 0.86)], [(0.25, 0.43), (0.34, 0.5), (0.43, 0.41)], _cung(0.78, 0.2, 0.09)],
    "lua": [[(0.5, 0.04), (0.72, 0.34), (0.82, 0.6)] + _cung(0.5, 0.62, 0.32, 0, 180) + [(0.22, 0.46), (0.36, 0.5), (0.5, 0.04)], [(0.5, 0.52), (0.62, 0.72)] + _cung(0.5, 0.74, 0.12, 0, 180) + [(0.5, 0.52)]],
    "may_tinh": [_hop(0.16, 0.18, 0.84, 0.66), [(0.04, 0.8), (0.96, 0.8), (0.88, 0.9), (0.12, 0.9), (0.04, 0.8)], [(0.3, 0.34), (0.42, 0.43), (0.3, 0.52)], [(0.5, 0.52), (0.66, 0.52)]],
    "ten_lua": [[(0.5, 0.02), (0.64, 0.2), (0.66, 0.66), (0.34, 0.66), (0.36, 0.2), (0.5, 0.02)], _cung(0.5, 0.32, 0.07), [(0.34, 0.46), (0.18, 0.72), (0.34, 0.66)],
                [(0.66, 0.46), (0.82, 0.72), (0.66, 0.66)], [(0.42, 0.74), (0.5, 0.96), (0.58, 0.74)]],
    "ve_tinh": [[(0.4, 0.5), (0.5, 0.4), (0.6, 0.5), (0.5, 0.6), (0.4, 0.5)], [(0.42, 0.42), (0.3, 0.3)], [(0.08, 0.28), (0.28, 0.08), (0.4, 0.2), (0.2, 0.4), (0.08, 0.28)],
                [(0.58, 0.58), (0.7, 0.7)], [(0.6, 0.8), (0.8, 0.6), (0.92, 0.72), (0.72, 0.92), (0.6, 0.8)], _cung(0.5, 0.5, 0.3, 100, 170)],
    "hanh_tinh": [_cung(0.5, 0.5, 0.27), _cung(0.5, 0.5, 0.48, 152, 388, ry=0.13), [(0.28, 0.4), (0.62, 0.4)], _cung(0.86, 0.16, 0.035)],
    "kinh_thien_van": [[(0.1, 0.46), (0.72, 0.14), (0.82, 0.32), (0.2, 0.62), (0.1, 0.46)], [(0.48, 0.5), (0.3, 0.94)], [(0.5, 0.49), (0.7, 0.94)], [(0.5, 0.49), (0.5, 0.94)], _cung(0.9, 0.12, 0.03)],
    "nguyen_tu": [[(0.5 + 0.44 * math.cos(a) * math.cos(g) - 0.16 * math.sin(a) * math.sin(g), 0.5 + 0.44 * math.cos(a) * math.sin(g) + 0.16 * math.sin(a) * math.cos(g))
                   for a in [i * math.pi / 24 for i in range(49)]] for g in (0.52, 1.571, 2.618)] + [_cung(0.5, 0.5, 0.05)],
    "chan_dong": [[(0.02, 0.5), (0.2, 0.5), (0.28, 0.36), (0.36, 0.66), (0.45, 0.1), (0.55, 0.9), (0.64, 0.32), (0.72, 0.6), (0.79, 0.5), (0.98, 0.5)]],
    "bat_tay": [*_nguoi(0.24, 0.95), *_nguoi(0.76, 0.95), [(0.42, 0.2), (0.58, 0.2)], [(0.53, 0.14), (0.59, 0.2), (0.53, 0.26)]],
    "khien": [[(0.5, 0.06), (0.88, 0.2), (0.86, 0.54), (0.5, 0.94), (0.14, 0.54), (0.12, 0.2), (0.5, 0.06)], [(0.32, 0.48), (0.46, 0.62), (0.7, 0.34)]],
}


class HinhNet:
    """Hình vẽ nét tự vẽ dần rồi có điểm sáng chạy theo nét."""

    def __init__(self, ten: str, co: int, mau, nhan):
        self.co, self.day = co, max(5, co // 42)
        self.mau, self.nhan = tuple(int(c) for c in mau[::-1]), tuple(int(c) for c in nhan[::-1])
        self.net = []
        for p in HINH.get(ten, HINH["tai_lieu"]):
            a = np.array(p, np.float32) * co
            dai = np.concatenate([[0], np.cumsum(np.hypot(*(a[1:] - a[:-1]).T))])
            self.net.append((a, dai))
        self.tong = sum(d[-1] for _, d in self.net)

    @staticmethod
    def _toi(a, dai, s):
        i = int(np.searchsorted(dai, s))
        if i >= len(a):
            return a, a[-1]
        u = (s - dai[i - 1]) / max(dai[i] - dai[i - 1], 1e-6) if i else 0
        dinh = a[i - 1] + (a[i] - a[i - 1]) * u if i else a[0]
        return np.vstack([a[:max(i, 1)], dinh]), dinh

    def ve(self, fr, cx: float, cy: float, lt: float, ra: float = 1.0) -> None:
        p = vao_ra(lt / 0.95)
        dy = 5 * math.sin(lt * 1.7)
        goc = np.float32([cx - self.co / 2, cy - self.co / 2 + dy])
        con = self.tong * p * ra
        for i, (a, dai) in enumerate(self.net):
            if con <= 0:
                break
            d, _ = self._toi(a, dai, min(con, dai[-1]))
            mau = self.nhan if i == 0 else self.mau
            cv2.polylines(fr, [np.int32((d + goc) * 16)], False, mau, self.day, cv2.LINE_AA, 4)
            con -= dai[-1]
        if lt > 1.0 and ra > 0.98:
            s = ((lt - 1.0) * self.tong * 0.32) % self.tong
            for a, dai in self.net:
                if s <= dai[-1]:
                    _, q = self._toi(a, dai, max(s, 1e-3))
                    q = q + goc
                    cv2.circle(fr, (int(q[0] * 16), int(q[1] * 16)), int(self.day * 1.5 * 16), (255, 255, 255), -1, cv2.LINE_AA, 4)
                    break
                s -= dai[-1]


# ---------------------------------------------------------------- các cảnh
class _Co:
    phu_de = True         # cảnh có hiện phụ đề thường ở dưới không
    tieu_de = True        # có hiện tiêu đề cố định phía trên (Short) không

    def __init__(self, spec, t0, t1, khung, cfg, tg, nen, font_p):
        self.spec, self.t0, self.t1, self.khung, self.tg, self.nen, self.font = spec, t0, t1, khung, tg, nen, font_p
        self.b = BO_CUC[khung]
        self.nhan, self.chu = tuple(cfg["mau"]["nhan"]), (255, 255, 255)
        toi = [int(c * 0.35) for c in cfg["mau"]["the_nen"]] if sum(cfg["mau"]["the_nen"]) > 210 else cfg["mau"]["the_nen"]
        self.toi = tuple(int(c) for c in toi)
        self.chuan_bi()

    def chuan_bi(self):
        pass

    def su_kien(self) -> list[tuple[float, str]]:
        return []

    def khung_hinh(self, t: float) -> np.ndarray:
        fr = self.nen.khung(t)
        self.ve(fr, t - self.t0, vao_ra((self.t1 - t) / RA) if self.t1 - t < RA else 1.0)
        return fr

    def dong(self):
        pass


class MoDau(_Co):
    """Tiêu đề lớn, từng từ bật lên; khung đầu tiên đã có chữ để dùng làm ảnh xem trước."""
    tieu_de = False

    def chuan_bi(self):
        b = self.b
        s = self.spec
        self.chip = _chip(s["nhan"], self.font, 44 if self.khung == "short" else 40, self.nhan, self.toi) if s.get("nhan") else None
        co_hinh, doc = bool(s.get("hinh")), self.khung == "short"
        f, ds, lh = vua_khung(s["chu"], self.font, b["maxw"] if doc or not co_hinh else 1130, b["cao"] - (210 if doc else 130), 124 if doc else 112, gian=1.2)
        self.hinh = HinhNet(s["hinh"], 250 if doc else 420, (236, 241, 250), self.nhan) if co_hinh else None
        nb = {re.sub(r"\W", "", w).lower() for w in s.get("noi_bat", [])} - {""}
        self.x0 = b["cx"] - b["maxw"] // 2
        self.y0 = b["cy"] - (len(ds) * lh) // 2 + (90 if co_hinh and doc else 0)
        self.hxy = (self.x0 + 125, self.y0 - 280) if doc else (b["cx"] + b["maxw"] // 2 - 210, b["cy"])
        self.tu, i = [], 0
        for r, dong in enumerate(ds):
            x = self.x0
            for w in dong.split():
                mau = self.nhan if re.sub(r"\W", "", w).lower() in nb else self.chu
                self.tu.append((lop_chu(w, f, mau), x, self.y0 + r * lh, i))
                x += _D.textlength(w + " ", font=f)
                i += 1
        self.day = self.y0 + len(ds) * lh + 34

    def su_kien(self):
        return [(self.t0 + 0.02, "dap")] + ([(self.t1 - 0.15, "luot")])

    def ve(self, fr, lt, ra):
        len_ = (1 - ra) * 120
        for lop, x, y, i in self.tu:
            p = ra_nhanh((lt + 0.18 - i * 0.055) / 0.42)
            if p > 0.01:
                dat(fr, lop, x, y + (1 - p) * 70 - len_, min(1.0, p * 1.4) * ra)
        if self.hinh:
            self.hinh.ve(fr, self.hxy[0], self.hxy[1] - len_, lt - 0.1, ra)
        if self.chip:
            p = ra_nhanh((lt + 0.2) / 0.5)
            self.chip.ve(fr, ra, dx=int(self.x0 - (1 - p) * 300), dy=int(self.y0 - self.chip.h - 34 - len_))
        w = int(self.b["maxw"] * 0.34 * vao_ra((lt - 0.35) / 0.7) * ra)
        if w > 4:
            y = int(self.day - len_)
            cv2.rectangle(fr, (self.x0, y), (self.x0 + w, y + 11), self.nhan[::-1], -1)


_SO = re.compile(r"\d[\d.,]*\d|\d")


def tach_so(s: str) -> tuple[str, str, str]:
    m = _SO.search(s)
    return (s[:m.start()].strip(), m.group(0), s[m.end():].strip()) if m else ("", s, "")


def dem_so(goc: str, p: float) -> str:
    """Giá trị đang đếm tới `goc`, giữ nguyên kiểu phân cách; p>=1 trả đúng chuỗi gốc."""
    if p >= 1 or not re.search(r"\d", goc) or re.fullmatch(r"(19|20)\d\d", goc):
        return goc
    chu_so = re.sub(r"\D", "", goc)
    v = str(int(round(int(chu_so) * p)))
    sau = re.split(r"[.,]", goc)[1:]
    if len(sau) == 1 and len(sau[0]) != 3:            # phần thập phân
        v = v.rjust(len(sau[0]) + 1, "0")
        return v[:-len(sau[0])] + goc[-len(sau[0]) - 1] + v[-len(sau[0]):]
    if sau:
        dau = re.search(r"[.,]", goc).group(0)
        return f"{int(v):,}".replace(",", dau)
    return v


class SoLieu(_Co):
    """Con số lớn đếm lên; phần trăm (<= 100) có vòng đo quanh số."""

    def chuan_bi(self):
        b = self.b
        truoc, self.so, sau = tach_so(str(self.spec["so"]))
        phan_tram = sau.startswith("%") or sau.lower().startswith(("phần trăm", "percent"))
        if phan_tram:
            sau = re.sub(r"^(%|phần trăm|percent)", "", sau, flags=re.I).strip()
        self.hau = "%" if phan_tram else "+" if sau.startswith("+") else ""
        sau = sau.lstrip("+").strip()
        dinh = re.match(r"[A-Za-zÀ-ỹ$€M]*$", truoc) and truoc.upper() == truoc and len(truoc) <= 2
        self.tien = truoc if dinh else ""
        truoc = "" if dinh else truoc
        try:
            gt = float(self.so.replace(",", ".")) if re.fullmatch(r"\d+([.,]\d{1,2})?", self.so) else 999
        except ValueError:
            gt = 999
        self.vong = gt / 100 if phan_tram and gt <= 100 else None
        R = 330 if self.khung == "short" else 235
        maxw = int(R * 1.36) if self.vong is not None else b["maxw"]
        for pt in range(330 if self.khung == "short" else 280, 70, -6):
            self.f = _f(self.font, pt)
            if _D.textlength(self.tien + self.so + self.hau, font=self.f) <= maxw:
                break
        self.R = R
        self.pt = pt
        fn = 62 if self.khung == "short" else 56
        self.l_truoc = lop_chu(truoc, _f(self.font, fn), (205, 216, 235)) if truoc else None
        self.l_sau = None
        if sau:
            f2, ds2, _ = vua_khung(sau, self.font, b["maxw"], 120, 92, 40)
            self.l_sau = lop_chu(" ".join(ds2) if len(ds2) == 1 else sau, f2, self.chu)
        nh = str(self.spec.get("nhan") or "")
        self.l_nhan, self.lh = [], 0
        if nh:
            f3, ds3, self.lh = vua_khung(nh, self.font, b["maxw"], 240, 66 if self.khung == "short" else 58, 36, 1.25)
            self.l_nhan = [lop_chu(x, f3, (222, 230, 244)) for x in ds3]
        # bố cục dọc, canh giữa khối
        self.h_sau = self.l_sau.h + 14 if self.l_sau else 24
        cao = (80 if self.l_truoc else 0) + (2 * R if self.vong is not None else int(pt * 1.16)) + self.h_sau + 46 + len(self.l_nhan) * self.lh
        self.y = b["cy"] - cao // 2
        self._nho: dict[str, object] = {}

    def su_kien(self):
        return [(self.t0 + 0.12, "dem"), (self.t0 + 1.0, "bat")]

    def ve(self, fr, lt, ra):
        b, y = self.b, self.y - (1 - ra) * 90
        p = ra_nhanh((lt - 0.02) / 0.95)
        hien = kep((lt + 0.05) / 0.18) * ra
        if self.l_truoc:
            dat(fr, self.l_truoc, b["cx"] - (self.l_truoc.w - 20) / 2, y, hien)
            y += 80
        chu = self.tien + dem_so(self.so, 1.0 if p > 0.995 else p) + self.hau
        lop = self._nho.get(chu)
        if lop is None:
            if len(self._nho) > 3:
                self._nho.clear()
            lop = self._nho[chu] = lop_chu(chu, self.f, self.nhan)
        tw = lop.w - 20
        if self.vong is not None:
            cy = int(y + self.R)
            day = 34
            cv2.ellipse(fr, (b["cx"], cy), (self.R - day, self.R - day), 0, 0, 360, tuple(int(c * 1.9 + 24) for c in self.toi[::-1]), day, cv2.LINE_AA)
            if hien > 0.5:
                cv2.ellipse(fr, (b["cx"], cy), (self.R - day, self.R - day), -90, 0, 360 * self.vong * vao_ra(lt / 1.25) * ra, self.nhan[::-1], day, cv2.LINE_AA)
            dat(fr, lop, b["cx"] - tw / 2, cy - self.pt * 0.68, hien)
            y += 2 * self.R + 20
        else:
            dat(fr, lop, b["cx"] - tw / 2, y - self.pt * 0.12, hien)
            y += int(self.pt * 1.16)
        if self.l_sau:
            q = ra_nhanh((lt - 0.25) / 0.4)
            dat(fr, self.l_sau, b["cx"] - (self.l_sau.w - 20) / 2, y + (1 - q) * 40, q * ra)
        y += self.h_sau
        w = int(130 * vao_ra((lt - 0.45) / 0.5) * ra)
        if w > 2:
            cv2.rectangle(fr, (b["cx"] - w, int(y)), (b["cx"] + w, int(y) + 9), self.nhan[::-1], -1)
        y += 40
        for i, l in enumerate(self.l_nhan):
            q = ra_nhanh((lt - 0.55 - i * 0.09) / 0.45)
            dat(fr, l, b["cx"] - (l.w - 20) / 2, y + (1 - q) * 34, q * ra)
            y += self.lh


class BanDo(_Co):
    """Một cú máy: thấy toàn bản đồ, rồi phóng mượt (theo log) tới địa điểm, ghim rơi xuống và lan sóng."""

    def chuan_bi(self):
        im = cv2.imread(str(self.spec["anh"]), cv2.IMREAD_COLOR)
        if im is None:
            raise ValueError(f"Không đọc được bản đồ {self.spec['anh']}")
        self.im = im
        self.im_nho = cv2.resize(im, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
        h, w = im.shape[:2]
        self.k0 = max(self.b["W"] / w, self.b["H"] / h)
        self.k1 = self.k0 * float(self.spec.get("zoom", 2.4))
        self.c0, self.d = (w / 2, h / 2), tuple(self.spec["diem"])
        f = _f(self.font, 70 if self.khung == "short" else 62)
        self.ten = _chip(str(self.spec["ten"]), self.font, f.size, self.nhan, self.toi)
        # chừa đủ thời gian nhìn toàn cảnh
        dai = max(self.t1 - self.t0, 1.0)
        self.cho = min(0.7, dai * 0.14)
        self.bay = min(1.6, dai * 0.36)

    def su_kien(self):
        return [(self.t0 + self.cho, "luot"), (self.t0 + self.cho + self.bay * 0.85, "bat")]

    def khung_hinh(self, t):
        W, H, lt = self.b["W"], self.b["H"], t - self.t0
        p = vao_ra((lt - self.cho) / self.bay)
        k = self.k0 * (self.k1 / self.k0) ** p * (1 + 0.012 * max(0.0, lt - self.cho - self.bay))
        # điểm ngắm đi từ giữa khung tới địa điểm, địa điểm dừng ở tâm vùng nội dung
        g = (1 - self.k0 / k) / (1 - self.k0 / self.k1)
        g = kep(g)
        cx, cy = self.c0[0] + (self.d[0] - self.c0[0]) * g, self.c0[1] + (self.d[1] - self.c0[1]) * g
        ox, oy = W / 2, H / 2 + (self.b["cy"] - H / 2) * g
        s = k < 0.75
        src, kk = (self.im_nho, k * 2) if s else (self.im, k)
        q = 0.5 if s else 1.0
        M = np.float32([[kk, 0, ox - kk * cx * q], [0, kk, oy - kk * cy * q]])
        fr = cv2.warpAffine(src, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        x, y = ox + (self.d[0] - cx) * k, oy + (self.d[1] - cy) * k
        tp = lt - self.cho - self.bay * 0.72
        if tp > 0:
            lop = fr.copy()
            for j in range(2):
                u = ((tp * 0.62 + j * 0.5) % 1.0)
                r = 24 + 130 * u
                cv2.circle(lop, (int(x * 16), int(y * 16)), int(r * 16), self.nhan[::-1], max(2, int(12 * (1 - u))), cv2.LINE_AA, 4)
            cv2.addWeighted(lop, 0.6, fr, 0.4, 0, fr)
            roi = bat(tp / 0.4)
            yy = y - (1 - roi) * 260
            cv2.circle(fr, (int(x * 16), int(yy * 16)), 22 * 16, (255, 255, 255), -1, cv2.LINE_AA, 4)
            cv2.circle(fr, (int(x * 16), int(yy * 16)), 14 * 16, self.nhan[::-1], -1, cv2.LINE_AA, 4)
            e = ra_nhanh((tp - 0.2) / 0.4)
            if e > 0.01:
                tx = kep(x - self.ten.w / 2, 40, W - self.ten.w - 40)
                self.ten.ve(fr, e, dx=int(tx), dy=int(y + 52 + (1 - e) * 40))
        return fr


class CauLon(_Co):
    """Cả câu hiện lớn, từng từ sáng theo giọng đọc; hình vẽ nét đi kèm. Không cần phụ đề ở dưới."""
    phu_de = False

    def chuan_bi(self):
        b = self.b
        self.doan = []
        for x in self.tg:
            if self.khung == "short":
                co, hx, hy, tx, tw, th, ptm = 390, b["cx"], b["cy"] - 200, b["cx"] - b["maxw"] // 2, b["maxw"], 560, 84
            else:
                co, hx, hy, tx, tw, th, ptm = 400, 420, b["cy"] + 60, 760, 1020, 640, 78
            f, ds, lh = vua_khung(x["text"], self.font, tw, th, ptm, 44, 1.3)
            y = b["cy"] + 62 if self.khung == "short" else b["cy"] + 60 - len(ds) * lh // 2
            tu = thoi_gian_tu(x["text"], x["start"], x["end"])
            lops, i = [], 0
            for r, dong in enumerate(ds):
                xx = tx
                for w in dong.split():
                    so = bool(re.search(r"\d", w))
                    lops.append((lop_chu(w, f, (112, 130, 166)), lop_chu(w, f, self.nhan if so else self.chu), xx, y + r * lh, tu[i][1]))
                    xx += _D.textlength(w + " ", font=f)
                    i += 1
            self.doan.append((x["start"], x["end"], lops))
        self.hinh = HinhNet(self.spec.get("hinh", "tai_lieu"), co, (236, 241, 250), self.nhan)
        self.hx, self.hy = hx, hy

    def su_kien(self):
        return [(self.t0 + 0.05, "net")]

    def ve(self, fr, lt, ra):
        t = lt + self.t0
        self.hinh.ve(fr, self.hx, self.hy - (1 - ra) * 60, lt + 0.12, ra)
        i = 0
        while i < len(self.doan) - 1 and t >= (self.doan[i][1] + self.doan[i + 1][0]) / 2:
            i += 1
        s0 = self.t0 if i == 0 else (self.doan[i - 1][1] + self.doan[i][0]) / 2
        for j, (mo, sang, x, y, tw) in enumerate(self.doan[i][2]):
            vao = ra_nhanh((t - s0 - j * 0.018) / 0.4)
            yy = y + (1 - vao) * 46 - (1 - ra) * 90
            s = kep((t - tw + 0.06) / 0.14)
            if s < 1:
                dat(fr, mo, x, yy, vao * ra * (1 - s * 0.6))
            if s > 0:
                dat(fr, sang, x, yy - 4 * math.sin(math.pi * s), s * vao * ra)


class MocNam(_Co):
    """Năm hiện lớn, con trỏ trượt trên thước mốc từ mốc trước tới mốc này. Các mốc cách đều (thứ tự, không phải tỉ lệ thời gian)."""

    def chuan_bi(self):
        b, s = self.b, self.spec
        m = re.match(r"([\d,]+(?:st|nd|rd|th)?)\s*(.*)$", str(s["nam"]))
        so, sau = (m.group(1), m.group(2)) if m else (str(s["nam"]), "")
        for pt in range(330 if self.khung == "short" else 300, 90, -6):
            f = _f(self.font, pt)
            if _D.textlength(so, font=f) <= b["maxw"]:
                break
        self.pt, self.l_so = pt, lop_chu(so, f, self.nhan)
        self.l_sau = lop_chu(sau, _f(self.font, 92), self.chu) if sau else None
        self.cac = [str(x) for x in s.get("cac") or [s["nam"]]]
        self.vt = max(0, min(int(s.get("vi_tri", 0)), len(self.cac) - 1))
        fn = _f(self.font, 34)
        self.l_truoc = lop_chu(self.cac[self.vt - 1], fn, (176, 190, 205)) if self.vt else None
        n = max(len(self.cac), 2)
        self.x = [b["cx"] - b["maxw"] / 2 + b["maxw"] * i / (n - 1) for i in range(n)]
        cao = int(pt * 1.1) + (130 if sau else 20) + 120
        self.y = b["cy"] - cao // 2
        self.yt = self.y + int(pt * 1.1) + (130 if sau else 20) + 60

    def su_kien(self):
        return [(self.t0 + 0.1, "luot"), (self.t0 + 0.75, "bat")]

    def ve(self, fr, lt, ra):
        b, dy = self.b, (1 - ra) * 90
        p = ra_nhanh((lt + 0.05) / 0.5)
        dat(fr, self.l_so, b["cx"] - (self.l_so.w - 20) / 2 + (1 - p) * 160, self.y - self.pt * 0.14 - dy, min(1.0, p * 1.3) * ra)
        if self.l_sau:
            q = ra_nhanh((lt - 0.15) / 0.45)
            dat(fr, self.l_sau, b["cx"] - (self.l_sau.w - 20) / 2 + (1 - q) * 100, self.y + self.pt * 1.1 - dy, q * ra)
        if ra < 0.5:
            return
        y = int(self.yt - dy)
        mo = tuple(int(c * 0.45 + 70) for c in self.toi[::-1])
        cv2.line(fr, (int(self.x[0]), y), (int(self.x[-1]), y), mo, 4, cv2.LINE_AA)
        dau = self.x[self.vt - 1] if self.vt else self.x[0]
        x = dau + (self.x[self.vt] - dau) * vao_ra((lt - 0.1) / 0.8)
        cv2.line(fr, (int(self.x[0]), y), (int(x), y), self.nhan[::-1], 7, cv2.LINE_AA)
        for i, xi in enumerate(self.x[:len(self.cac)]):
            cv2.circle(fr, (int(xi), y), 9, self.nhan[::-1] if xi <= x + 1 else mo, -1, cv2.LINE_AA)
        cv2.circle(fr, (int(x * 16), y * 16), 19 * 16, (255, 255, 255), -1, cv2.LINE_AA, 4)
        cv2.circle(fr, (int(x * 16), y * 16), 12 * 16, self.nhan[::-1], -1, cv2.LINE_AA, 4)
        if self.l_truoc:
            tx = kep(self.x[self.vt - 1] - self.l_truoc.w / 2, 30, b["W"] - self.l_truoc.w - 30)
            dat(fr, self.l_truoc, tx + 10, y + 28, ra)


LOP_CANH = {"moc_nam": MocNam, "mo_dau": MoDau, "so_lieu": SoLieu, "ban_do": BanDo, "cau_lon": CauLon}


def tao_canh(spec: dict, t0: float, t1: float, khung: str, cfg: dict, tg: list[dict], kho_nen: dict, font_p: str):
    """Tạo cảnh động. `kho_nen` giữ nền dùng chung giữa các cảnh cùng kiểu."""
    if spec.get("loai") not in LOP_CANH:
        raise ValueError(f"Loại cảnh động không có: {spec.get('loai')}. Có: {', '.join(LOAI)}")
    kieu = spec.get("nen") or "luoi"
    if kieu not in kho_nen:
        b = BO_CUC[khung]
        kho_nen[kieu] = Nen(b["W"], b["H"], cfg, kieu)
    return LOP_CANH[spec["loai"]](spec, t0, t1, khung, cfg, tg, kho_nen[kieu], font_p)
