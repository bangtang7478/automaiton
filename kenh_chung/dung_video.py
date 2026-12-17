"""Dựng video từ danh sách cảnh: ảnh (Ken Burns) hoặc clip video + giọng đọc + phụ đề + đồ hoạ.

Khổ `short` 1080x1920 (dọc) và `dai` 1920x1080 (ngang). Mỗi cảnh là dict:

    {"media": "anh.jpg" | "clip.mp4",
     "cau": ["Câu 1.", "Câu 2."],            # các câu đọc trong cảnh (khớp thứ tự với thời gian giọng đọc)
     "the_so": "42%",                        # (tuỳ chọn) thẻ số bật lên
     "tieu_de_chuong": "Chương 1: ...",      # (tuỳ chọn) biển tiêu đề chương ở đầu cảnh
     "lower_third": "Tên|Chức danh",         # (tuỳ chọn) chữ góc dưới trái; hoặc {"dong1","dong2"}
     "moc_thoi_gian": [{"moc":"1914","nhan":"Chiến tranh bùng nổ"}, ...],   # (tuỳ chọn) đồ hoạ mốc thời gian
     "bat_dau": 0.0}                         # (tuỳ chọn) giây bắt đầu trong clip

Cảnh đồ hoạ động: thay "media" bằng "dong" (xem `do_hoa_dong`). Mục [phong_cach] trong cấu hình bật/tắt chuyển cảnh,
phụ đề sáng theo từ, ảnh tràn khung lia máy và hiệu ứng âm thanh.

KHÔNG vẽ chữ ghi nguồn lên hình (khoá "nguon" nếu có bị bỏ qua).
Dựng bằng OpenCV (uint8) + ffmpeg pipe; xuất mp4 h264 yuv420p AAC.
"""
from __future__ import annotations

import logging
import math
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import cau_hinh as _ch

log = logging.getLogger("kenh_chung.dung_video")

KHO = {
    "short": dict(W=1080, H=1920, box=(1040, 840), box_cy=830, tieu_de_y=150, tieu_de_maxw=940,
                  sub_cy=1425, sub_pt=58, sub_maxw=900, the_cy=1225, the_pt=64, the_maxw=780,
                  lt_x=50, lt_y=1090, lt_pt=46, chuong_cy=470, chuong_pt=54, chuong_maxw=880,
                  moc_y=980, moc_w=980, moc_toi_da=4, moc_pt=34),
    "dai": dict(W=1920, H=1080, box=(1920, 1080), box_cy=540, tieu_de_y=0, tieu_de_maxw=1500,
                sub_cy=960, sub_pt=46, sub_maxw=1500, the_cy=330, the_pt=84, the_maxw=900,
                lt_x=90, lt_y=700, lt_pt=46, chuong_cy=540, chuong_pt=72, chuong_maxw=1500,
                moc_y=50, moc_w=1700, moc_toi_da=6, moc_pt=30),
}
ZOOM = 1.08
CUA_SO_ANH = (1080, 1560, 780)   # Short: ảnh phủ từ mép trên tới dưới phụ đề (rộng, cao, tâm y)
CUA_SO_RONG = (1080, 1000, 820)  # ảnh rất rộng (panorama): cửa sổ thấp hơn để còn thấy nội dung
CAT_PHU = 3.4                    # ảnh giữ lâu hơn mức này thì tự đổi cỡ cảnh
XFADE = 0.3
DUOI_VIDEO = {".mp4", ".mov", ".webm", ".mkv", ".avi", ".m4v"}


# ---------------------------------------------------------------- chữ và lớp phủ
def _font(duong: str, pt: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(duong, pt)


def _ngat_dong(d: ImageDraw.ImageDraw, text: str, f, maxw: int) -> list[str]:
    dong, cur = [], ""
    for w in text.replace("· ", "· ").split(" "):
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= maxw or not cur:
            cur = t
        else:
            dong.append(cur)
            cur = w
    if cur:
        dong.append(cur)
    return dong


_TMP = ImageDraw.Draw(Image.new("RGB", (4, 4)))

# Từ "yếu": không để một đoạn phụ đề kết thúc ở các từ này (treo giữa cụm từ).
_TU_YEU = {
    "a", "an", "the", "of", "to", "in", "on", "at", "for", "with", "from", "by", "and", "or", "but",
    "as", "than", "that", "which", "who", "its", "their", "his", "her", "our", "your", "is", "are",
    "was", "were", "be", "about", "into",
    "của", "và", "các", "những", "một", "với", "cho", "tại", "từ", "là", "được", "bị", "để", "trong",
    "khi", "nhưng", "hay", "hoặc", "theo", "về", "đã", "đang", "sẽ", "này", "đó", "ở", "ra", "lên",
}


def _cum_tu(text: str) -> list[str]:
    """Tách câu thành cụm tại dấu câu (giữ dấu ở cuối cụm)."""
    import re
    parts = re.split(r"(?<=[,;:—–])\s+", text.strip())
    return [p for p in parts if p]


def chia_doan_phu_de(text: str, do_dai, maxw: int, so_dong: int = 2) -> list[list[str]]:
    """Chia câu thành các đoạn (mỗi đoạn ≤ so_dong dòng) ưu tiên ngắt ở ranh giới cụm từ.
    do_dai(s) -> độ rộng pixel. Không đoạn nào kết thúc bằng từ yếu (of, the, của, và...) nếu tránh được."""
    def vua(chuoi: str) -> bool:
        tam = _ngat_dong_ham(chuoi, do_dai, maxw)
        return len(tam) <= so_dong

    def diem_cat(tu: list[str]) -> int:
        """Chỗ cắt một cụm quá dài: gần giữa nhất mà phần đầu vừa khung; tránh từ yếu và tránh tách số khỏi đơn vị."""
        n = len(tu)
        while n > 1 and not vua(" ".join(tu[:n])):
            n -= 1
        giua = (len(tu) + 1) // 2 if vua(" ".join(tu[(len(tu) + 1) // 2:])) else n
        tot = None
        for m in range(1, min(n, len(tu) - 1) + 1):
            cuoi = tu[m - 1].lower().strip(",.")
            phat = (4 if cuoi in _TU_YEU else 0) + (6 if re.search(r"\d$", cuoi) else 0) \
                + (3 if tu[m - 1][:1].isupper() and tu[m][:1].isupper() else 0) + abs(m - min(giua, n))
            if tot is None or phat < tot[0]:
                tot = (phat, m)
        return tot[1]

    # 1) gom cụm theo dấu câu, tham lam
    doan_chu: list[str] = []
    cur = ""
    for cum in _cum_tu(text):
        thu = (cur + " " + cum).strip()
        if vua(thu):
            cur = thu
            continue
        if cur and len(cum.split()) < 3:     # đuôi một hai từ: gộp vào đoạn trước rồi chia lại cho cân
            cum, cur = thu, ""
        if cur:
            doan_chu.append(cur)
        cur = cum
        while not vua(cur):
            tu = cur.split(" ")
            if len(tu) < 2:
                break
            m = diem_cat(tu)
            doan_chu.append(" ".join(tu[:m]))
            cur = " ".join(tu[m:])
    if cur:
        doan_chu.append(cur)
    return [_ngat_dong_ham(s, do_dai, maxw) for s in doan_chu]


def _ngat_dong_ham(text: str, do_dai, maxw: int) -> list[str]:
    dong, cur = [], ""
    for w in text.split(" "):
        t = (cur + " " + w).strip()
        if do_dai(t) <= maxw or not cur:
            cur = t
        else:
            dong.append(cur)
            cur = w
    if cur:
        dong.append(cur)
    return dong


class Lop:
    """Ảnh RGBA nhỏ chuyển thành premult BGR + alpha nghịch (uint8) để ghép nhanh bằng OpenCV."""

    def __init__(self, img: Image.Image, x: int, y: int):
        a = np.array(img.convert("RGBA"))
        rgb = a[..., :3].astype(np.float32)
        al = a[..., 3:4].astype(np.float32) / 255.0
        self.pm = np.ascontiguousarray((rgb * al)[..., ::-1].astype(np.uint8))
        self.inv = np.ascontiguousarray(np.repeat(255 - a[..., 3:4], 3, axis=2))
        self.x, self.y = x, y
        self.h, self.w = a.shape[:2]

    def ve(self, frame: np.ndarray, a: float = 1.0, dx: int = 0, dy: int = 0) -> None:
        if a <= 0.01:
            return
        H, W = frame.shape[:2]
        x0, y0 = self.x + dx, self.y + dy
        cx0, cy0 = max(0, x0), max(0, y0)
        cx1, cy1 = min(W, x0 + self.w), min(H, y0 + self.h)
        if cx1 <= cx0 or cy1 <= cy0:
            return
        sl = (slice(cy0 - y0, cy1 - y0), slice(cx0 - x0, cx1 - x0))
        pm, inv = self.pm[sl], self.inv[sl]
        if a < 0.99:
            pm = cv2.convertScaleAbs(pm, alpha=a)
            inv = (255 - cv2.convertScaleAbs(255 - inv, alpha=a))
        roi = frame[cy0:cy1, cx0:cx1]
        roi[:] = cv2.add(cv2.multiply(roi, inv, scale=1 / 255.0), pm)

    def ve_giua(self, frame: np.ndarray, cx: int, cy: int, k: float) -> None:
        """Vẽ lớp phóng/thu theo hệ số k, căn giữa tại (cx, cy) (hiệu ứng bật lên)."""
        w, h = max(2, int(self.w * k)), max(2, int(self.h * k))
        pm = cv2.resize(self.pm, (w, h), interpolation=cv2.INTER_LINEAR)
        inv = cv2.resize(self.inv, (w, h), interpolation=cv2.INTER_LINEAR)
        x0, y0 = cx - w // 2, cy - h // 2
        H, W = frame.shape[:2]
        cx0, cy0, cx1, cy1 = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
        if cx1 <= cx0 or cy1 <= cy0:
            return
        sl = (slice(cy0 - y0, cy1 - y0), slice(cx0 - x0, cx1 - x0))
        roi = frame[cy0:cy1, cx0:cx1]
        roi[:] = cv2.add(cv2.multiply(roi, inv[sl], scale=1 / 255.0), pm[sl])


def _lop_tieu_de(text: str, font_p: str, accent, k: dict) -> Lop:
    W = k["W"]
    maxw = k["tieu_de_maxw"]
    for sz in range(66, 38, -2):
        f = _font(font_p, sz)
        dong = _ngat_dong(_TMP, text, f, maxw)
        lh = int(sz * 1.22)
        if len(dong) * lh <= 175:
            break
    bh = len(dong) * lh + 36
    img = Image.new("RGBA", (W, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    y = 6
    for ln in dong:
        tw = d.textlength(ln, font=f)
        d.text(((W - tw) / 2, y), ln, font=f, fill=(255, 255, 255, 255),
               stroke_width=max(4, sz // 12), stroke_fill=(0, 0, 0, 255))
        y += lh
    d.rounded_rectangle((W / 2 - 90, bh - 16, W / 2 + 90, bh - 7), radius=5, fill=tuple(accent) + (255,))
    return Lop(img, 0, k["tieu_de_y"] + max(0, (235 - len(dong) * lh) // 2))


def _lop_tieu_de_dai(text: str, font_p: str, accent, k: dict) -> Lop:
    """Tiêu đề video ngang: dải mờ giữa khung, hiện ở vài giây đầu."""
    W, H = k["W"], k["H"]
    for sz in range(96, 44, -4):
        f = _font(font_p, sz)
        dong = _ngat_dong(_TMP, text, f, k["tieu_de_maxw"])
        if len(dong) <= 2:
            break
    lh = int(sz * 1.25)
    bh = len(dong) * lh + 70
    img = Image.new("RGBA", (W, bh), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, W, bh), fill=(0, 0, 0, 150))
    d.rectangle((0, 0, W, 8), fill=tuple(accent) + (255,))
    y = 32
    for ln in dong:
        tw = d.textlength(ln, font=f)
        d.text(((W - tw) / 2, y), ln, font=f, fill=(255, 255, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0, 255))
        y += lh
    return Lop(img, 0, int(H * 0.40 - bh / 2))


def _lop_phu_de(text: str, font_p: str, k: dict, t0: float, t1: float) -> list[tuple[float, float, Lop]]:
    """Chia câu thành các đoạn tối đa 2 dòng; thời gian chia theo tỉ lệ ký tự."""
    W = k["W"]
    f = _font(font_p, k["sub_pt"])
    doan = chia_doan_phu_de(text, lambda s: _TMP.textlength(s, font=f), k["sub_maxw"])
    tong = sum(len(" ".join(c)) for c in doan) or 1
    lh = int(k["sub_pt"] * 1.24)
    kq, t = [], t0
    for c in doan:
        dur = (t1 - t0) * len(" ".join(c)) / tong
        bh = len(c) * lh + 40
        img = Image.new("RGBA", (W, bh), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        tw = max(d.textlength(x, font=f) for x in c)
        d.rounded_rectangle((W / 2 - tw / 2 - 34, 0, W / 2 + tw / 2 + 34, bh - 1), radius=28, fill=(0, 0, 0, 150))
        y = 18
        for x in c:
            lw = d.textlength(x, font=f)
            d.text(((W - lw) / 2, y), x, font=f, fill=(255, 255, 255, 255), stroke_width=2, stroke_fill=(0, 0, 0, 255))
            y += lh
        kq.append((t, t + dur, Lop(img, 0, k["sub_cy"] - bh // 2)))
        t += dur
    return kq


class PhuDeSang:
    """Một đoạn phụ đề (<= 2 dòng): từ đang đọc tô màu nhấn. Lớp chữ chỉ tạo khi đổi từ nên tốn ít bộ nhớ."""

    def __init__(self, dong: list[str], font_p: str, k: dict, moc: list[float], accent):
        self.dong, self.font_p, self.k, self.moc, self.accent = dong, font_p, k, moc, tuple(accent)
        self.i, self.lop = -1, None

    def _tao(self, i: int) -> Lop:
        k, f = self.k, _font(self.font_p, self.k["sub_pt"])
        lh = int(k["sub_pt"] * 1.3)
        rong = max(_TMP.textlength(x, font=f) for x in self.dong)
        w, bh = int(rong) + 68, len(self.dong) * lh + 36
        img = Image.new("RGBA", (w, bh), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((0, 0, w - 1, bh - 1), radius=18, fill=(6, 10, 20, 196))
        y, n = 10, 0
        for x in self.dong:
            xx = (w - d.textlength(x, font=f)) / 2
            for tu in x.split():
                d.text((xx, y), tu, font=f, fill=(self.accent if n == i else (255, 255, 255)) + (255,))
                xx += d.textlength(tu + " ", font=f)
                n += 1
            y += lh
        return Lop(img, (k["W"] - w) // 2, k["sub_cy"] - bh // 2)

    def ve(self, fr, t: float) -> None:
        i = 0
        while i < len(self.moc) - 1 and t >= self.moc[i + 1]:
            i += 1
        if i != self.i:
            self.lop, self.i = self._tao(i), i
        self.lop.ve(fr)


def _lop_phu_de_sang(text: str, font_p: str, k: dict, t0: float, t1: float, accent) -> list:
    """Như `_lop_phu_de` nhưng mỗi đoạn biết thời điểm của từng từ."""
    from .do_hoa_dong import can_dong, thoi_gian_tu
    f = _font(font_p, k["sub_pt"])
    doan = chia_doan_phu_de(text, lambda s: _TMP.textlength(s, font=f), k["sub_maxw"])
    tu = thoi_gian_tu(text, t0, t1)
    kq, i = [], 0
    for c in doan:
        c = can_dong(" ".join(c), f, k["sub_maxw"])      # hai dòng dài gần bằng nhau
        n = sum(len(x.split()) for x in c)
        nhom = tu[i:i + n]
        i += n
        if nhom:
            kq.append((nhom[0][1], nhom[-1][2], PhuDeSang(c, font_p, k, [x[1] for x in nhom], accent)))
    return kq


def _lop_the_so(text: str, font_p: str, mau: dict, k: dict) -> Lop:
    for sz in range(k["the_pt"], 30, -2):
        f = _font(font_p, sz)
        if _TMP.textlength(text, font=f) <= k["the_maxw"]:
            break
    tw = _TMP.textlength(text, font=f)
    pw, ph = int(sz * 0.9), int(sz * 0.55)
    w, h = int(tw + 2 * pw), int(sz * 1.2 + 2 * ph)
    img = Image.new("RGBA", (w + 8, h + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((4, 4, w + 3, h + 3), radius=h // 2 - 6, fill=tuple(mau["the_nen"]) + (245,),
                        outline=tuple(mau["the_vien"]) + (255,), width=7)
    d.text((4 + pw, 4 + ph - 2), text, font=f, fill=tuple(mau["the_chu"]) + (255,))
    return Lop(img, 0, 0)


def _lop_chuong(text: str, font_p: str, accent, k: dict) -> Lop:
    W = k["W"]
    f = _font(font_p, k["chuong_pt"])
    dong = _ngat_dong(_TMP, text, f, k["chuong_maxw"])
    lh = int(k["chuong_pt"] * 1.3)
    tw = max(_TMP.textlength(x, font=f) for x in dong)
    w, h = int(tw + 110), len(dong) * lh + 50
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=18, fill=(8, 8, 12, 205))
    d.rounded_rectangle((0, 0, 16, h - 1), radius=8, fill=tuple(accent) + (255,))
    y = 25
    for x in dong:
        d.text((60, y), x, font=f, fill=(255, 255, 255, 255))
        y += lh
    return Lop(img, (W - w) // 2, k["chuong_cy"] - h // 2)


def _tach_lower_third(lt) -> tuple[str, str]:
    if isinstance(lt, dict):
        return str(lt.get("dong1", "")), str(lt.get("dong2", ""))
    s = str(lt)
    a, _, b = s.partition("|")
    return a.strip(), b.strip()


def _lop_lower_third(lt, font_p: str, accent, k: dict) -> Lop:
    d1, d2 = _tach_lower_third(lt)
    f1, f2 = _font(font_p, k["lt_pt"]), _font(font_p, int(k["lt_pt"] * 0.68))
    w = int(max(_TMP.textlength(d1, font=f1), _TMP.textlength(d2, font=f2) if d2 else 0) + 70)
    h = int(k["lt_pt"] * 1.3) + (int(k["lt_pt"] * 0.95) if d2 else 0) + 30
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, w - 1, h - 1), fill=(0, 0, 0, 185))
    d.rectangle((0, 0, 12, h - 1), fill=tuple(accent) + (255,))
    d.text((34, 12), d1, font=f1, fill=(255, 255, 255, 255))
    if d2:
        d.text((34, 12 + int(k["lt_pt"] * 1.25)), d2, font=f2, fill=tuple(accent) + (255,))
    return Lop(img, k["lt_x"], k["lt_y"])


def _lop_moc(moc: list, font_p: str, accent, k: dict) -> list[Lop]:
    """Đồ hoạ mốc thời gian: trả về N lớp, lớp i chứa i mốc đầu (vị trí cố định, mốc mới nhất nổi bật)."""
    W = k["W"]
    ds = []
    for m in moc[:k["moc_toi_da"]]:
        if isinstance(m, dict):
            ds.append((str(m.get("moc", "")), str(m.get("nhan", ""))))
        else:
            ds.append((str(m[0]), str(m[1]) if len(m) > 1 else ""))
    n = len(ds)
    if n == 0:
        return []
    pw = k["moc_w"]
    pt = k["moc_pt"]
    f_moc, f_nhan = _font(font_p, int(pt * 1.25)), _font(font_p, int(pt * 0.78))
    cot = pw / n
    nhan_dong = [_ngat_dong(_TMP, nh, f_nhan, int(cot - 20))[:3] for _, nh in ds]
    cao_nhan = int(pt * 0.78 * 1.25)
    h = 40 + int(pt * 1.25 * 1.3) + 60 + max(len(x) for x in nhan_dong) * cao_nhan + 20
    kq = []
    for i in range(1, n + 1):
        img = Image.new("RGBA", (pw, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((0, 0, pw - 1, h - 1), radius=22, fill=(0, 0, 0, 170))
        yl = 40 + int(pt * 1.25 * 1.3) + 22
        d.line((cot / 2, yl, pw - cot / 2, yl), fill=(255, 255, 255, 120), width=4)
        d.line((cot / 2, yl, cot / 2 + cot * (i - 1), yl), fill=tuple(accent) + (255,), width=6)
        for j in range(i):
            cx = cot / 2 + cot * j
            moi = j == i - 1
            r = 15 if moi else 10
            d.ellipse((cx - r, yl - r, cx + r, yl + r), fill=tuple(accent) + (255,) if moi else (255, 255, 255, 255))
            tw = d.textlength(ds[j][0], font=f_moc)
            d.text((cx - tw / 2, 18), ds[j][0], font=f_moc, fill=tuple(accent) + (255,) if moi else (255, 255, 255, 235))
            yy = yl + 24
            for ln in nhan_dong[j]:
                lw = d.textlength(ln, font=f_nhan)
                d.text((cx - lw / 2, yy), ln, font=f_nhan, fill=(255, 255, 255, 255))
                yy += cao_nhan
        kq.append(Lop(img, (W - pw) // 2, k["moc_y"]))
    return kq


def _ease_out_back(x: float) -> float:
    c1, c3 = 1.70158, 2.70158
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


# ---------------------------------------------------------------- nguồn media
def la_clip(duong: str | Path) -> bool:
    return Path(duong).suffix.lower() in DUOI_VIDEO


def _doc_anh(duong: str) -> np.ndarray:
    im = cv2.imread(str(duong), cv2.IMREAD_COLOR)
    if im is None:
        try:
            p = Image.open(duong).convert("RGB")
            im = cv2.cvtColor(np.array(p), cv2.COLOR_RGB2BGR)
        except Exception as e:  # noqa: BLE001
            raise ValueError(f"Không đọc được ảnh {duong}: {e}") from e
    return im


class _Clip:
    """Đọc clip tuần tự theo thời gian cục bộ của cảnh; hết clip thì lặp lại, clip dài thì cắt."""

    def __init__(self, duong: str, bat_dau: float = 0.0):
        self.cap = cv2.VideoCapture(str(duong))
        if not self.cap.isOpened():
            raise ValueError(f"Không mở được clip {duong}")
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 25.0
        if self.fps < 1 or self.fps > 240:
            self.fps = 25.0
        self.rong = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self.cao = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        n = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        self.so_khung = n if n > 0 else None
        self.bat_dau = int(bat_dau * self.fps)
        self.vi_tri = -1          # chỉ số khung vừa đọc
        self.cuoi = None
        ok, f = self.cap.read()
        if not ok:
            raise ValueError(f"Clip rỗng {duong}")
        self.vi_tri = 0
        self.cuoi = f
        if self.bat_dau > 0:
            self._tua(self.bat_dau)

    def _tua(self, idx: int) -> None:
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, f = self.cap.read()
        if ok:
            self.cuoi, self.vi_tri = f, idx

    def khung(self, lt: float) -> np.ndarray:
        idx = self.bat_dau + int(max(0.0, lt) * self.fps)
        if self.so_khung and idx >= self.so_khung:
            span = max(1, self.so_khung - self.bat_dau)
            idx = self.bat_dau + (idx - self.bat_dau) % span
        if idx < self.vi_tri:
            self._tua(idx)
        while self.vi_tri < idx:
            ok, f = self.cap.read()
            if not ok:  # hết clip (số khung không chắc): lặp lại từ đầu đoạn
                if self.vi_tri <= self.bat_dau:
                    break
                self.so_khung = self.vi_tri + 1
                self._tua(self.bat_dau)
                idx = self.bat_dau
                break
            self.vi_tri += 1
            self.cuoi = f
        return self.cuoi

    def dong(self) -> None:
        self.cap.release()


def _nen_mo(im: np.ndarray, W: int, H: int, ti: int = 4, sigma: float = 6) -> np.ndarray:
    """Nền: ảnh phủ kín khung, làm mờ ở độ phân giải thấp, tối đi, tối thêm ở rìa trên/dưới cho chữ dễ đọc."""
    ih, iw = im.shape[:2]
    sc = max(W / iw, H / ih)
    nho = cv2.resize(im, (max(1, int(iw * sc / ti)), max(1, int(ih * sc / ti))), interpolation=cv2.INTER_AREA)
    sh, sw = nho.shape[:2]
    tw, th = max(1, W // ti), max(1, H // ti)
    x0, y0 = max(0, (sw - tw) // 2), max(0, (sh - th) // 2)
    nho = cv2.resize(nho[y0:y0 + th, x0:x0 + tw], (tw, th))
    nho = cv2.GaussianBlur(nho, (0, 0), sigma * 4 / ti)
    bg = cv2.resize(nho, (W, H), interpolation=cv2.INTER_LINEAR)
    return cv2.convertScaleAbs(bg, alpha=0.42, beta=0)


def _gradient(W: int, H: int) -> np.ndarray:
    g = np.ones((H, 1), np.float32)
    a, b = int(H * 0.27), int(H * 0.72)
    g[:a] = np.linspace(0.55, 1.0, a)[:, None]
    g[b:] = np.linspace(1.0, 0.55, H - b)[:, None]
    return np.repeat(np.repeat((g * 255).astype(np.uint8), W, axis=1)[..., None], 3, axis=2)


def _hinh_hoc(mw: int, mh: int, khung: str) -> tuple[str, int, int, int]:
    """Chọn cách đặt media: ('toan'|'phu'|'vua', rộng, cao, tâm_y).
    toan = phủ kín cả khung; phu = cắt kín vùng khung giữa; vua = vừa trong khung (nền mờ hai bên)."""
    k = KHO[khung]
    W, H = k["W"], k["H"]
    bw, bh = k["box"]
    ar = mw / mh
    if khung == "short" and ar < 0.75:
        return "toan", W, H, H // 2
    ty = ar / (bw / bh)
    if 0.8 <= ty <= 1.25:
        return "phu", bw, bh, k["box_cy"]
    fit = min(bw / mw, bh / mh)
    return "vua", int(mw * fit), int(mh * fit), k["box_cy"]


class _Canh:
    phu_de = tieu_de = True

    def __init__(self, spec: dict, t0: float, t1: float, idx: int, khung: str, tran: bool = False):
        self.t0, self.t1, self.idx, self.khung = t0, t1, idx, khung
        k = KHO[khung]
        self.W, self.H = k["W"], k["H"]
        self.clip = None
        media = spec["media"]
        if la_clip(media):
            self.clip = _Clip(media, float(spec.get("bat_dau", 0.0)))
            mw, mh = self.clip.rong, self.clip.cao
            self.im = None
        else:
            self.im = _doc_anh(media)
            mh, mw = self.im.shape[:2]
        self.che_do, self.w0, self.h0, cy = _hinh_hoc(mw, mh, khung)
        ar = mw / mh
        if tran and khung == "short" and self.che_do != "toan" and ar <= 2.4:
            self.che_do, (self.w0, self.h0, cy) = "lia", (CUA_SO_ANH if ar <= 1.9 else CUA_SO_RONG)
        elif tran and khung == "dai" and self.im is not None and 1.25 <= ar <= 2.6:
            self.che_do = "lia"
            self.w0, self.h0, cy = k["W"], k["H"], k["H"] // 2
        self.x0, self.y0 = (self.W - self.w0) // 2, cy - self.h0 // 2
        self.grad = _gradient(self.W, self.H) if self.che_do == "toan" or (self.che_do == "lia" and khung == "short") else None
        self.can_nen = self.w0 < self.W or self.h0 < self.H
        self.vien = self.can_nen and khung == "short" and self.che_do != "lia"
        if self.im is not None:
            self._chuan_bi_anh(mw, mh)
        else:
            self.bg = None
        self.zoom_in = idx % 2 == 0
        self.pan = (-1) ** (idx // 2) * 14

    def _cat_theo_ty_le(self, im: np.ndarray, rw: int, rh: int) -> np.ndarray:
        ih, iw = im.shape[:2]
        if iw / ih > rw / rh:
            nw = int(ih * rw / rh)
            x = (iw - nw) // 2
            return im[:, x:x + nw]
        nh = int(iw * rh / rw)
        y = (ih - nh) // 2
        return im[y:y + nh]

    def _chuan_bi_anh(self, mw: int, mh: int) -> None:
        im = self.im
        self.bg = self._lam_nen(im) if self.can_nen else None
        if self.che_do == "lia":
            # giữ nguyên bề ngang ảnh để lia máy; độ phân giải đủ cho cỡ cảnh cận 1.35x (không phóng quá cỡ gốc 1.6x)
            can = max(self.w0 / mw, self.h0 / mh)
            sc = can * min(1.35, max(1.0, 1.6 / can))
            self.src = cv2.resize(im, (max(self.w0, round(mw * sc)), max(self.h0, round(mh * sc))),
                                  interpolation=cv2.INTER_AREA if sc < 1 else cv2.INTER_CUBIC)
            self.im = None
            return
        goc = self._cat_theo_ty_le(im, self.w0, self.h0) if self.che_do != "vua" else im
        iw = goc.shape[1]
        he_so = self.w0 * ZOOM / iw
        self.src = cv2.resize(goc, (int(self.w0 * ZOOM) + 2, int(self.h0 * ZOOM) + 2),
                              interpolation=cv2.INTER_AREA if he_so < 1 else cv2.INTER_CUBIC)
        self.im = None

    def _lam_nen(self, im: np.ndarray, ti: int = 4, sigma: float = 6) -> np.ndarray:
        bg = _nen_mo(im, self.W, self.H, ti, sigma)
        g = _gradient(self.W, self.H)
        return cv2.multiply(bg, g, scale=1 / 255.0)

    def khung_hinh(self, t: float) -> np.ndarray:
        W, H = self.W, self.H
        if self.clip is not None:
            return self._khung_clip(t)
        out = self.bg.copy() if self.bg is not None else np.empty((H, W, 3), np.uint8)
        if self.che_do == "lia":
            return self._khung_lia(out, t)
        d = max(self.t1 - self.t0, 0.1)
        p = min(1.0, max(0.0, (t - self.t0) / d))
        s = 1.0 + (ZOOM - 1.0) * (p if self.zoom_in else 1 - p)
        bh, bw = self.src.shape[:2]
        k = s / ZOOM
        cx = bw / 2 + self.pan * (p - 0.5) * 2 * (1 if self.zoom_in else -1)
        M = np.float32([[k, 0, self.w0 / 2 - k * cx], [0, k, self.h0 / 2 - k * bh / 2]])
        roi = out[self.y0:self.y0 + self.h0, self.x0:self.x0 + self.w0]
        roi[:] = cv2.warpAffine(self.src, M, (self.w0, self.h0), flags=cv2.INTER_LINEAR,
                                borderMode=cv2.BORDER_REPLICATE)
        return self._hoan_thien(out)

    def _khung_lia(self, out: np.ndarray, t: float) -> np.ndarray:
        """Ảnh tràn khung, máy lia/đẩy chậm; cảnh dài tự cắt xen toàn - cận để hình không đứng lâu."""
        d = max(self.t1 - self.t0, 0.1)
        n = max(1, round(d / CAT_PHU))
        lt = min(max(t - self.t0, 0.0), d - 1e-3)
        i = min(n - 1, int(lt / d * n))
        u = lt / d * n - i
        u = 0.5 * u + 0.5 * u * u * (3 - 2 * u)
        sh, sw = self.src.shape[:2]
        k0 = max(self.w0 / sw, self.h0 / sh)
        can = (i + self.idx) % 2 == 1 and n > 1
        k = k0 * ((1.30 + 0.05 * u) if can else (1.0 + 0.045 * (u if self.zoom_in else 1 - u)))
        le = max(0.0, sw - self.w0 / k)
        a, b = ((0.12, 0.62) if (i + self.idx) % 4 < 2 else (0.88, 0.38)) if not can else ((0.62, 0.5) if i % 4 < 2 else (0.38, 0.5))
        x0 = le * (a + (b - a) * u)
        y0 = max(0.0, sh - self.h0 / k) * (0.42 if can else 0.5)
        M = np.float32([[k, 0, -k * x0], [0, k, -k * y0]])
        out[self.y0:self.y0 + self.h0, self.x0:self.x0 + self.w0] = cv2.warpAffine(
            self.src, M, (self.w0, self.h0), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        return self._hoan_thien(out)

    def _khung_clip(self, t: float) -> np.ndarray:
        f = self.clip.khung(t - self.t0)
        ih, iw = f.shape[:2]
        out = self._lam_nen(f, ti=8, sigma=5) if self.can_nen else np.empty((self.H, self.W, 3), np.uint8)
        hinh = f if self.che_do == "vua" else self._cat_theo_ty_le(f, self.w0, self.h0)
        hinh = cv2.resize(hinh, (self.w0, self.h0),
                          interpolation=cv2.INTER_AREA if hinh.shape[1] > self.w0 else cv2.INTER_LINEAR)
        out[self.y0:self.y0 + self.h0, self.x0:self.x0 + self.w0] = hinh
        return self._hoan_thien(out)

    def _hoan_thien(self, out: np.ndarray) -> np.ndarray:
        if self.grad is not None:
            out = cv2.multiply(out, self.grad, scale=1 / 255.0)
        if self.vien:
            cv2.rectangle(out, (self.x0 - 1, self.y0 - 1), (self.x0 + self.w0, self.y0 + self.h0),
                          (255, 255, 255), 2)
        return out

    def dong(self) -> None:
        if self.clip is not None:
            self.clip.dong()


# ---------------------------------------------------------------- chuyển cảnh
def _truot(a: np.ndarray, b: np.ndarray, p: float, doc: bool) -> np.ndarray:
    """Cảnh mới đẩy cảnh cũ đi (dọc hoặc ngang)."""
    H, W = a.shape[:2]
    p = 4 * p ** 3 if p < 0.5 else 1 - (-2 * p + 2) ** 3 / 2
    n = int(round((H if doc else W) * p))
    if n <= 0:
        return a
    if n >= (H if doc else W):
        return b
    return np.vstack([a[n:], b[:n]]) if doc else np.hstack([a[:, n:], b[:, :n]])


def _phong(a: np.ndarray, b: np.ndarray, p: float) -> np.ndarray:
    """Lao vào cảnh cũ rồi hiện cảnh mới."""
    H, W = a.shape[:2]
    k = 1 + 0.35 * p * p
    M = np.float32([[k, 0, W / 2 * (1 - k)], [0, k, H / 2 * (1 - k)]])
    al = min(1.0, max(0.0, (p - 0.25) / 0.6))
    return cv2.addWeighted(cv2.warpAffine(a, M, (W, H)), 1 - al, b, al, 0)


def _chuyen(a, b, p: float, kieu: str, khung: str) -> np.ndarray:
    if kieu == "truot":
        return _truot(a, b, p, khung == "short")
    if kieu == "phong":
        return _phong(a, b, p)
    return cv2.addWeighted(a, 1 - p, b, p, 0)


def _kieu_chuyen(i: int, truoc: dict, sau: dict, bat: bool) -> str:
    """Giữa hai cảnh động cùng nền: không cần (nội dung tự ra/vào). Còn lại xen kẽ theo thứ tự cảnh."""
    if not bat:
        return "hoa"
    if truoc.get("dong") and sau.get("dong") and "ban_do" not in (truoc["dong"]["loai"], sau["dong"]["loai"]) \
            and (truoc["dong"].get("nen") or "luoi") == (sau["dong"].get("nen") or "luoi"):
        return ""
    return ("truot", "phong", "hoa")[i % 3]


# ---------------------------------------------------------------- hàm chính
def uoc_luong_thoi_gian(cau: list[str], lang: str = "en") -> list[dict]:
    """Ước lượng thời gian đọc (khi dựng thử không có giọng)."""
    kq, t = [], 0.4
    for s in cau:
        n = len(s.split())
        d = max(n / (4.5 if lang == "vi" else 2.6), 1.5)
        kq.append({"text": s, "start": round(t, 3), "end": round(t + d, 3)})
        t += d + 0.35
    return kq


def gom_cau(canh: list[dict]) -> list[str]:
    """Danh sách câu theo thứ tự của mọi cảnh (đưa vào giong_doc.doc)."""
    return [c for cn in canh for c in cn.get("cau", [])]


def _mau(cfg: dict) -> dict:
    return cfg["mau"]


def dung(canh: list[dict], audio: str | Path | None, thoi_gian: list[dict], out_mp4: str | Path, *,
         khung: str = "short", cfg: dict | None = None, tieu_de: str | None = None,
         nhac_nen: bool = True, nhuong=None, tien_do=None) -> Path:
    """Dựng video.

    - `canh`: danh sách cảnh (xem docstring mô-đun); tổng số câu `cau` phải bằng `len(thoi_gian)`.
    - `audio`: wav giọng đọc (None = im lặng, dùng khi dựng thử); `thoi_gian`: kết quả `giong_doc.doc`.
    - `khung`: "short" 1080x1920 | "dai" 1920x1080.
    - `tieu_de`: tiêu đề video (Short: hiện suốt phía trên; dài: hiện vài giây đầu).
    - `nhuong`: hàm gọi mỗi ~2 giây video khi dựng (vd `khoa.nhuong_uu_tien`) để tạm dừng nhường kênh ưu tiên.
    - `tien_do`: hàm `f(so_khung_xong, tong_khung)`.
    Trả về đường dẫn mp4 (h264 yuv420p + AAC).
    """
    if khung not in KHO:
        raise ValueError("khung phải là 'short' hoặc 'dai'")
    if not canh:
        raise ValueError("Không có cảnh nào")
    cfg = cfg or _ch.mac_dinh()
    k = KHO[khung]
    W, H = k["W"], k["H"]
    fps = int(cfg["video"].get("fps", 30))
    mau = _mau(cfg)
    accent = tuple(mau["nhan"])
    font_p = _ch.duong_font(cfg)
    tong_cau = len(gom_cau(canh))
    if tong_cau != len(thoi_gian):
        raise ValueError(f"Số câu trong cảnh ({tong_cau}) khác số mục thời gian ({len(thoi_gian)})")
    for cn in canh:
        if not cn.get("cau"):
            raise ValueError("Mỗi cảnh cần ít nhất một câu trong 'cau'")
        if not cn.get("dong") and not Path(cn["media"]).exists():
            raise FileNotFoundError(cn["media"])

    pc = cfg.get("phong_cach", {})
    sang_tu = pc.get("phu_de_sang_tu", True)
    from . import am_thanh, do_hoa_dong
    kho_nen: dict = {}
    duoi = 1.0 if khung == "dai" else 0.5
    tong = thoi_gian[-1]["end"] + duoi
    so_khung = int(math.ceil(tong * fps))

    # khoảng thời gian từng cảnh và đồ hoạ
    cac_canh: list[_Canh] = []
    sub, the, chuong, lt, moc = [], [], [], [], []
    i0 = 0
    for ci, cn in enumerate(canh):
        n = len(cn["cau"])
        tg = thoi_gian[i0:i0 + n]
        i0 += n
        s0 = 0.0 if ci == 0 else None
        cac_canh.append((cn, tg, s0))
    # biên cảnh: giữa khoảng lặng của câu cuối cảnh trước và câu đầu cảnh sau
    bien = [0.0]
    for ci in range(1, len(cac_canh)):
        bien.append((cac_canh[ci - 1][1][-1]["end"] + cac_canh[ci][1][0]["start"]) / 2)
    bien.append(tong)
    canh_obj: list[_Canh] = []
    try:
        for ci, (cn, tg, _) in enumerate(cac_canh):
            s0, s1 = bien[ci], bien[ci + 1]
            if cn.get("dong"):
                canh_obj.append(do_hoa_dong.tao_canh(cn["dong"], s0, s1, khung, cfg, tg, kho_nen, font_p))
            else:
                canh_obj.append(_Canh(cn, s0, s1, ci, khung, tran=pc.get("anh_tran", True)))
            for x in tg if cfg["video"].get("phu_de", True) and canh_obj[-1].phu_de else []:
                sub += (_lop_phu_de_sang(x["text"], font_p, k, x["start"], x["end"], accent) if sang_tu
                        else _lop_phu_de(x["text"], font_p, k, x["start"], x["end"]))
            if cn.get("the_so"):
                the.append((tg[0]["start"] + 0.2, tg[-1]["end"] + 0.1, _lop_the_so(str(cn["the_so"]), font_p, mau, k)))
            if cn.get("tieu_de_chuong") and not cn.get("dong"):
                chuong.append((s0 + 0.15, min(s0 + 3.6, s1), _lop_chuong(str(cn["tieu_de_chuong"]), font_p, accent, k)))
            if cn.get("lower_third"):
                lt.append((s0 + 0.6, min(s0 + 5.2, s1), _lop_lower_third(cn["lower_third"], font_p, accent, k)))
            if cn.get("moc_thoi_gian"):
                lops = _lop_moc(cn["moc_thoi_gian"], font_p, accent, k)
                a, b = tg[0]["start"], tg[-1]["end"]
                moc.append((a, b + 0.2, lops))
    except Exception:
        for c in canh_obj:
            c.dong()
        raise

    lop_td = None
    if tieu_de:
        lop_td = _lop_tieu_de(tieu_de, font_p, accent, k) if khung == "short" else _lop_tieu_de_dai(tieu_de, font_p, accent, k)

    # âm thanh
    tmp = tempfile.mkdtemp(prefix="dung_video_")
    co_giong = bool(audio)
    try:
        if not audio:
            audio = os.path.join(tmp, "lang.wav")
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                            "-t", f"{tong:.2f}", audio], check=True)
        kieu = [_kieu_chuyen(i, canh[i], canh[i + 1], pc.get("chuyen_canh", True)) for i in range(len(canh) - 1)]
        su_kien = [(c.t1 - XFADE, "luot") for c, kc in zip(canh_obj, kieu) if kc in ("truot", "phong")]
        for c in canh_obj:
            su_kien += c.su_kien() if hasattr(c, "su_kien") else []
        db = float(cfg["video"].get("am_luong_nhac_db", -30))
        sfx = pc.get("hieu_ung_am", True)
        if nhac_nen or (sfx and su_kien):
            nen_wav = am_thanh.tao_nen(tong, su_kien, os.path.join(tmp, "nen.wav"), goc=float(mau["hop_am"][0]),
                                       nhac=nhac_nen, db_nhac=db + 18, sfx=sfx)
            # nhạc tự hạ khi có giọng; giọng -16 LUFS nâng 2 dB cho mức -14 của YouTube
            fc = ("[1:a]aresample=44100,aformat=channel_layouts=stereo,volume=2dB,apad,asplit[v][k];"
                  "[2:a][k]sidechaincompress=threshold=0.04:ratio=3:attack=15:release=350[m];"
                  "[v][m]amix=inputs=2:duration=shortest:normalize=0,alimiter=limit=0.84:level=false[a]")
            ngoai = ["-i", str(nen_wav)]
        else:
            fc = "[1:a]aresample=44100,apad[a]"
            ngoai = []
        out_mp4 = Path(out_mp4)
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}",
               "-r", str(fps), "-i", "-", "-i", str(audio), *ngoai, "-filter_complex", fc,
               "-map", "0:v", "-map", "[a]", "-t", f"{tong:.2f}",
               "-c:v", "libx264", "-preset", cfg["video"].get("preset", "veryfast"),
               "-crf", str(cfg["video"].get("crf", 23)), "-pix_fmt", "yuv420p", "-r", str(fps),
               "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out_mp4)]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        t_bat = time.time()
        si = 0
        try:
            for n in range(so_khung):
                t = n / fps
                while si < len(canh_obj) - 1 and t >= canh_obj[si].t1:
                    si += 1
                sc = canh_obj[si]
                fr = sc.khung_hinh(t)
                if si < len(canh_obj) - 1 and t > sc.t1 - XFADE and kieu[si]:
                    fr = _chuyen(fr, canh_obj[si + 1].khung_hinh(t), (t - (sc.t1 - XFADE)) / XFADE, kieu[si], khung)
                a_td = 1.0
                if not sc.tieu_de:                     # cảnh mở đầu tự có tiêu đề lớn: tiêu đề nhỏ chỉ hiện từ cảnh sau
                    a_td = 0.0
                elif si and not canh_obj[si - 1].tieu_de:
                    a_td = min(1.0, (t - sc.t0) / 0.35)
                if khung == "dai" and canh[0].get("dong"):
                    a_td = 0.0
                _ve_do_hoa(fr, t, khung, lop_td, sub, the, chuong, lt, moc, k, a_td)
                p.stdin.write(fr.tobytes())
                if n % (fps * 2) == 0:
                    if nhuong:
                        nhuong()
                    if tien_do:
                        tien_do(n, so_khung)
            p.stdin.close()
        except BrokenPipeError:
            pass
        finally:
            ma = p.wait()
        if ma != 0:
            raise RuntimeError(f"ffmpeg lỗi (mã {ma}) khi dựng {out_mp4}")
        log.info("Đã dựng %s: %.1fs video, mất %.1fs, %d cảnh", out_mp4, tong, time.time() - t_bat, len(canh_obj))
        if pc.get("tu_kiem", True):
            from . import kiem_hinh
            kq = kiem_hinh.kiem_video(out_mp4)
            loi = [x for x in kq["loi"] if co_giong or x != "không có tiếng"]
            for x in kq["canh_bao"]:
                log.warning("Tự kiểm %s: %s", out_mp4.name, x)
            if loi:
                raise RuntimeError(f"Video không đạt tự kiểm: {'; '.join(loi)}")
    finally:
        for c in canh_obj:
            c.dong()
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
    return out_mp4


def _ve_do_hoa(fr, t, khung, lop_td, sub, the, chuong, lt, moc, k, a_td: float = 1.0) -> None:
    W, H = k["W"], k["H"]
    if lop_td is not None:
        if khung == "short":
            lop_td.ve(fr, a_td)
        elif t < 5.0 and a_td > 0:
            a = min(1.0, t / 0.4, (5.0 - t) / 0.5)
            lop_td.ve(fr, a)
    for s0, s1, L in moc:
        if s0 <= t < s1:
            lops = L
            tt = (t - s0) / max(s1 - s0 - 0.2, 0.1)
            i = min(len(lops) - 1, int(tt * len(lops)))
            a = min(1.0, (t - s0) / 0.3, (s1 - t) / 0.3)
            lops[max(i, 0)].ve(fr, a)
    for s0, s1, L in lt:
        if s0 <= t < s1:
            a = min(1.0, (t - s0) / 0.35, (s1 - t) / 0.35)
            dx = int(-(1 - min(1.0, (t - s0) / 0.35)) * 200)
            L.ve(fr, a, dx=dx)
    for s0, s1, L in chuong:
        if s0 <= t < s1:
            a = min(1.0, (t - s0) / 0.3, (s1 - t) / 0.3)
            L.ve(fr, a)
    for s0, s1, L in sub:
        if s0 <= t < s1:
            L.ve(fr, t) if isinstance(L, PhuDeSang) else L.ve(fr)
            break
    for s0, s1, L in the:
        dt = t - s0
        if dt < 0 or t > s1:
            continue
        kk = _ease_out_back(min(1.0, dt / 0.38))
        ra = s1 - t
        if ra < 0.15:
            kk *= max(0.0, ra / 0.15)
        if kk > 0.02:
            L.ve_giua(fr, W // 2, k["the_cy"], kk)


def lam_video(canh: list[dict], out_mp4: str | Path, *, khung: str = "short", cfg: dict | None = None,
              tieu_de: str | None = None, lang: str | None = None, voice: str | None = None,
              out_wav: str | Path | None = None, **kw) -> dict:
    """Tiện ích: đọc giọng cho toàn bộ `cau` của các cảnh rồi dựng. Trả về {"video","audio","thoi_gian","thoi_luong"}."""
    from . import giong_doc
    cfg = cfg or _ch.mac_dinh()
    out_mp4 = Path(out_mp4)
    out_wav = Path(out_wav) if out_wav else out_mp4.with_suffix(".wav")
    g = cfg["giong"]
    tg = giong_doc.doc(gom_cau(canh), lang or g.get("lang") or cfg["kenh"]["ngon_ngu"],
                       voice or g.get("voice") or None, out_wav, toc_do=g.get("toc_do", 1.0),
                       khoang_lang=g.get("khoang_lang_giay", 0.25), phat_am=g.get("phat_am") or None)
    dung(canh, out_wav, tg, out_mp4, khung=khung, cfg=cfg, tieu_de=tieu_de, **kw)
    return {"video": out_mp4, "audio": out_wav, "thoi_gian": tg, "thoi_luong": tg[-1]["end"]}
