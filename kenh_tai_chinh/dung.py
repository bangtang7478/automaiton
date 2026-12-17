"""Dựng Short tài chính bằng hình động tiền và con số (không có nhân vật), nền giấy kế toán.

Mỗi khung là hàm thuần của thời gian t. Đầu vào: `kb` (xem kich_ban_mau.json) và mốc câu từ giọng đọc.
Kiểu truyện đang có: "dao_thu_tu" (cùng số tiền, đảo thứ tự tiêu và để dành).
"""
from __future__ import annotations

import math
import os
import subprocess
from functools import lru_cache
from pathlib import Path

import cairocffi as cairo
import cv2
import numpy as np

from . import do_vat as V
from . import phong_chu

RONG, CAO, FPS = 1080, 1920, 30
MUC, GIAY, XANH, DO, VANG, TRANG = (.07, .13, .12), (.965, .945, .89), (.05, .50, .31), (.87, .24, .18), (.97, .72, .16), (1, 1, 1)
NGANG = (.866, .5, -.866, .5)              # phép chiếu nghiêng cho xấp tiền


def kep(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def muot(t, a, b):
    p = kep((t - a) / (b - a)) if b > a else float(t >= a)
    return p * p * (3 - 2 * p)


def ra(t, a, d):
    return 1 - (1 - kep((t - a) / d)) ** 4


def nay(t, t0, d=.40):
    p = kep((t - t0) / d)
    return 1e-3 if t < t0 else max(1e-3, 1 + 2.3 * (p - 1) ** 3 + 1.3 * (p - 1) ** 2)


def tron(a, b, p):
    return tuple(x + (y - x) * p for x, y in zip(a, b))


@lru_cache(1)
def font():
    return phong_chu.mat_chu(Path(__file__).resolve().parents[1] / "kenh_chung" / "phong_chu" / "BeVietnamPro-ExtraBold.ttf")


def hop(c, x, y, w, h, r):
    c.new_sub_path(); c.arc(x + w - r, y + r, r, -math.pi / 2, 0); c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi); c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi); c.close_path()


def chu(c, txt, x, y, co, m=MUC, al=1.0, giua=True, vien=0, mv=GIAY, k=1.0, goc=0.0):
    c.save(); c.translate(x, y); c.rotate(goc); c.scale(k, k); c.set_font_face(font()); c.set_font_size(co)
    e = c.text_extents(txt); c.move_to(-(e[2] / 2 + e[0]) if giua else 0, 0); c.text_path(txt)
    if vien:
        c.set_line_join(cairo.LINE_JOIN_ROUND); c.set_line_width(vien); c.set_source_rgba(*mv, al); c.stroke_preserve()
    c.set_source_rgba(*m, al); c.fill(); c.restore(); return e[4]


def rong(c, txt, co):
    c.set_font_face(font()); c.set_font_size(co); return c.text_extents(txt)[4]


def usd(v):
    return f"${v:,.0f}"


def the(c, x, y, w, h, m=TRANG, r=34, vien=None, bong=1.0):
    hop(c, x - w / 2 + 0, y - h / 2 + 14, w, h, r); c.set_source_rgba(.20, .16, .06, .16 * bong); c.fill()
    hop(c, x - w / 2, y - h / 2, w, h, r); c.set_source_rgb(*m); c.fill_preserve()
    if vien: c.set_line_width(6); c.set_source_rgb(*vien); c.stroke()
    c.new_path()


# ---------- xấp tiền nhìn nghiêng ----------
A, BR, DAY = 150, 76, 24                   # nửa dài, nửa rộng, độ dày một cọc


def coc_tien(c, x, y, goc=0.0, k=1.0, m=(.45, .80, .52)):
    """Một cọc tiền có băng giấy; (x, y) là tâm mặt trên."""
    c.save(); c.translate(x, y); c.rotate(goc); c.scale(k, k)
    P = lambda a, b, z=0: (a * .80 - b * .80, a * .40 + b * .40 + z)
    def mat(ps, mm):
        c.move_to(*ps[0]); [c.line_to(*q) for q in ps[1:]]; c.close_path(); c.set_source_rgb(*mm); c.fill()
    toi, vua = tuple(v * .52 for v in m), tuple(v * .70 for v in m)
    mat([P(-A, BR), P(A, BR), P(A, BR, DAY), P(-A, BR, DAY)], vua); mat([P(A, BR), P(A, -BR), P(A, -BR, DAY), P(A, BR, DAY)], toi)
    c.set_line_width(1.6); c.set_source_rgba(.03, .25, .14, .35)
    for z in (6, 12, 18): c.move_to(*P(-A, BR, z)); c.line_to(*P(A, BR, z)); c.line_to(*P(A, -BR, z)); c.stroke()
    mat([P(-A, -BR), P(A, -BR), P(A, BR), P(-A, BR)], m)
    c.save(); c.transform(cairo.Matrix(.80, .40, -.80, .40, 0, 0))
    hop(c, -A + 12, -BR + 11, 2 * A - 24, 2 * BR - 22, 8); c.set_line_width(5); c.set_source_rgb(.10, .42, .26); c.stroke()
    c.arc(0, 0, 37, 0, 7); c.set_source_rgb(.83, .95, .80); c.fill(); chu(c, "$", 0, 20, 56, (.10, .42, .26))
    c.restore()
    for s in (-1, 1):
        q = 62 * s; mat([P(q - 13, -BR), P(q + 13, -BR), P(q + 13, BR), P(q - 13, BR)], (.97, .90, .70)); mat([P(q - 13, BR), P(q + 13, BR), P(q + 13, BR, DAY), P(q - 13, BR, DAY)], (.80, .70, .46))
    c.restore()


def xep(c, x, day, n, k=1.0, lun=0.0):
    """Chồng n cọc, `day` là đáy chồng."""
    if n > 0:
        c.save(); c.translate(x, day - 6 * k); c.scale(1.35 * k, .42 * k); c.arc(0, 0, 150, 0, 7); c.restore(); c.set_source_rgba(.2, .16, .06, .16); c.fill()
    for i in range(n):
        coc_tien(c, x + 5 * math.sin(i * 2.4) * k, day - (74 + (i + 1) * DAY * (1 - lun)) * k, 0, k)


def lo(c, x, day, w, h, muc, t, sang=0.0, rung=0.0):
    """Lọ thuỷ tinh đựng xu: muc 0..1."""
    c.save(); c.translate(x, day); c.rotate(rung)
    if sang > 0:
        g = cairo.RadialGradient(0, -h / 2, 10, 0, -h / 2, h); g.add_color_stop_rgba(0, 1, .80, .25, .55 * sang); g.add_color_stop_rgba(1, 1, .80, .25, 0); c.arc(0, -h / 2, h, 0, 7); c.set_source(g); c.fill()
    hop(c, -w / 2, -h, w, h, w * .16); c.set_source_rgba(.70, .88, .90, .40); c.fill()
    c.save(); hop(c, -w / 2 + 9, -h + 9, w - 18, h - 18, w * .13); c.clip()
    r = w * .105; hg = int(muc * (h - 20) / (r * 1.15)) + 1 if muc > 0 else 0
    for j in range(hg):
        for i in range(6):
            xx = (i - 2.5) * r * 1.75 + (r * .85 if j % 2 else 0) + 3 * math.sin(i * 7 + j * 3); yy = -14 - r * .7 - j * r * 1.15
            if -yy > muc * (h - 20) + r: continue
            c.save(); c.translate(xx, yy); c.rotate(math.sin(i * 5 + j * 9) * .5); c.scale(1, .72); c.arc(0, 0, r, 0, 7); c.restore(); c.set_source_rgb(.98, .76, .20); c.fill_preserve(); c.set_line_width(3.5); c.set_source_rgb(.76, .50, .06); c.stroke()
    c.restore()
    hop(c, -w / 2, -h, w, h, w * .16); c.set_line_width(7); c.set_source_rgba(.22, .42, .45, .85); c.stroke()
    hop(c, -w / 2 + 20, -h + 28, 14, h * .55, 7); c.set_source_rgba(1, 1, 1, .6); c.fill()
    hop(c, -w * .43, -h - 24, w * .86, 32, 10); c.set_source_rgb(.16, .33, .36); c.fill(); hop(c, -w * .17, -h - 19, w * .34, 9, 4); c.set_source_rgb(.05, .13, .15); c.fill()
    c.restore()


def bieu_tuong(c, ten, x, y, k=1.0, m=MUC):
    """Nhà, bát ăn, vé xem phim: nét đơn giản."""
    c.save(); c.translate(x, y); c.scale(k, k); c.set_source_rgb(*m); c.set_line_join(cairo.LINE_JOIN_ROUND); c.set_line_cap(cairo.LINE_CAP_ROUND)
    if ten == "RENT":
        c.move_to(-42, -2); c.line_to(0, -40); c.line_to(42, -2); c.set_line_width(11); c.stroke(); c.rectangle(-28, -2, 56, 40); c.fill(); c.rectangle(-8, 14, 16, 24); c.set_source_rgb(*TRANG); c.fill()
    elif ten == "FOOD":
        c.arc(0, 0, 38, 0, math.pi); c.close_path(); c.fill(); c.rectangle(-18, 36, 36, 6); c.fill(); c.set_line_width(6)
        for i in (-16, 0, 16): c.move_to(i, -12); c.curve_to(i - 10, -22, i + 10, -28, i, -40); c.stroke()
    else:
        c.rotate(-.18); hop(c, -44, -26, 88, 52, 8); c.fill(); c.set_source_rgb(*TRANG); c.arc(-44, 0, 10, 0, 7); c.fill(); c.arc(44, 0, 10, 0, 7); c.fill()
        c.move_to(-8, -13); c.line_to(16, 0); c.line_to(-8, 13); c.close_path(); c.fill()
    c.restore()


@lru_cache(2)
def nen(ngoai):
    """Giấy kế toán: kẻ ngang nhạt, lề đỏ, vân giấy, tối nhẹ bốn góc."""
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, RONG + 120, CAO + 400); c = cairo.Context(s); W, H = RONG + 120, CAO + 400
    c.set_source_rgb(*GIAY); c.paint()
    for y in range(0, H, 64): c.rectangle(0, y, W, 2.5); c.set_source_rgba(.25, .55, .50, .20); c.fill()
    for x in (112, 122): c.rectangle(x, 0, 2.5, H); c.set_source_rgba(.85, .25, .2, .26); c.fill()
    for x in (820, 1010): c.rectangle(x, 0, 2, H); c.set_source_rgba(.25, .55, .50, .15); c.fill()
    s.flush(); a = np.frombuffer(s.get_data(), np.uint8).reshape(H, W, 4); g = np.random.default_rng(2)
    v = cv2.resize(g.integers(0, 14, (H // 2, W // 2), np.uint8), (W, H), interpolation=cv2.INTER_LINEAR); a[:, :, :3] = cv2.subtract(a[:, :, :3], cv2.merge([v, v, v])); s.mark_dirty()
    return s


class DaoThuTu:
    def __init__(self, kb, tg, cum):
        self.kb, self.s, self.e = kb, [x["start"] for x in tg], [x["end"] for x in tg]
        s, e = self.s, self.e
        self.tong = round((e[-1] + .30) * FPS) / FPS
        c3 = [q[1] for q in cum[2]]; self.chi, self.het = c3[:3], c3[3] + .12
        self.lat = s[3] + .30; self.bo = cum[4][0][1] + .05; self.tieu = cum[4][1][1] + .08
        self.lon = s[5] - .05; self.hoi = s[6] - .06
        self.N = 10; self.moi = kb["luong"] / self.N

    # ---- phụ đề ----
    def dat_phu_de(self, doan):
        cum_all = []
        for txt, a, b in doan:
            tu = txt.split(); n = [len(x.strip(".,?!")) + 1.6 for x in tu]; t = a; moc = []
            for x, q in zip(tu, n): moc.append((x, t, t + (b - a) * q / sum(n))); t = moc[-1][2]
            cum = []
            for x in moc:
                if cum and (len(cum) == 3 or (len(cum) > 1 and cum[-1][0][-1] in '.?!' and cum[0][0][-1] not in '.?!') or len(" ".join(y[0] for y in cum)) + len(x[0]) > 17): cum_all.append(cum); cum = []
                cum.append(x)
            cum_all.append(cum)
        self.phu_de = [(q[0][1], cum_all[i + 1][0][1] if i + 1 < len(cum_all) else q[-1][2] + .3, q) for i, q in enumerate(cum_all)]

    def _phu_de(self, c, t):
        for a, b, q in self.phu_de:
            if a >= self.s[1] - .05 and a <= t < b:
                co = 86; w = [rong(c, x[0], co) for x in q]; kh = 26; tg = sum(w) + kh * (len(w) - 1); k = .9 + .1 * nay(t, a, .18)
                c.save(); c.translate(540, 372); c.scale(k, k); x = -tg / 2
                for (tu, a0, a1), ww in zip(q, w):
                    if a0 <= t < a1: hop(c, x - 12, -76, ww + 24, 100, 16); c.set_source_rgb(*VANG); c.fill()
                    chu(c, tu, x, 0, co, MUC, giua=False); x += ww + kh
                c.restore()

    # ---- cảnh 1: lương vơi dần theo ngày ----
    def _tuan(self, c, t):
        kb = self.kb; a = 1 - muot(t, self.s[1] - .16, self.s[1] + .06)
        if a <= 0: return
        c.save(); c.translate(0, -260 * (1 - a) ** 2)
        for i, d in enumerate(kb["tieu_de"]):
            k = 1 + .05 * math.exp(-t * 7)
            if d.get("nhan"):
                w = rong(c, d["chu"], d["co"]); hop(c, 540 - w / 2 - 22, 378 - 96, (w + 44) * 1, 122, 18); c.set_source_rgba(*VANG, a); c.fill()
            chu(c, d["chu"], 540, (252, 378, 494)[i], d["co"], MUC, a, k=k)
        c.restore()
        t0, t1 = .42, 2.02; ngay = kep((t - t0) / (t1 - t0)) * 5; ty = kep((t - t0) / (t1 - t0))
        con = self.N - int(ty * self.N + 1e-6); y0 = 1300
        c.save(); c.translate(0, 900 * (1 - a) ** 2)
        xep(c, 540, y0, con, 1.25)
        for i in range(self.N):                # từng cọc bay đi
            u = (t - t0 - (i + 1) * (t1 - t0) / self.N) / .42
            if 0 <= u < 1:
                s = -1 if i % 2 else 1
                coc_tien(c, 540 + s * 760 * u * (.4 + .6 * u), y0 - (74 + (self.N - i) * DAY) * 1.25 - 260 * math.sin(math.pi * min(1, u * .8)), s * u * 1.1, 1.25 * (1 - .25 * u))
        v = self.kb["luong"] * (1 - ty); m = DO if ty > .75 else XANH; rg = 9 * math.exp(-max(0, t - t1) * 8) * math.sin(t * 70) if t > t1 else 0
        if con: chu(c, usd(round(v / 50) * 50), 540, y0 - (74 + con * DAY) * 1.25 - 150, 128, m, vien=22)
        else:
            c.save(); c.translate(540 + rg, 1130); k = nay(t, t1, .3); c.scale(k, k); chu(c, "$0", 0, 60, 300, DO, vien=26); c.restore()
        for i, n in enumerate(kb["nhan"]["ngay"]):
            x = 172 + i * 184; on = i == min(4, int(ngay)); qua = i < min(4, int(ngay))
            kk = 1 + .10 * on; m0 = DO if on and i == 4 else VANG if on else TRANG
            c.save(); c.translate(x, 1455); c.scale(kk, kk); the(c, 0, 0, 164, 130, m0, 24); c.rectangle(-82, -65, 164, 0); chu(c, n, 0, 18, 50, TRANG if on and i == 4 else MUC, .38 if qua else 1)
            if qua: c.move_to(-50, 32); c.line_to(50, -32); c.set_line_width(9); c.set_line_cap(cairo.LINE_CAP_ROUND); c.set_source_rgb(*DO); c.stroke()
            c.restore()
        c.restore()

    # ---- cảnh 2-5: hai ô thứ tự ----
    def _vi_tri(self, t):
        """Tâm y và cỡ của ô SPEND, ô SAVE (đổi chỗ khi đảo thứ tự)."""
        p = muot(t, self.lat, self.lat + .55); v = math.sin(math.pi * p)
        y1, y2 = 985, 1395
        vao = lambda d: 1 - ra(t, self.s[1] - .02 + d, .45)
        a = (540 - 46 * v, y1 + (y2 - y1) * p + 900 * vao(.10), 1 - .14 * v)
        b = (540 + 46 * v, y2 + (y1 - y2) * p + 900 * vao(.24), 1 + .06 * v)
        return a, b, p

    def _o(self, c, pos, so, ten, m):
        x, y, k = pos; c.save(); c.translate(x, y); c.scale(k, k); the(c, 0, 0, 930, 376, TRANG, 40)
        c.save(); hop(c, -465, -188, 930, 376, 40); c.clip(); c.rectangle(-465, -188, 118, 376); c.set_source_rgb(*m); c.fill(); c.restore()
        chu(c, so, -406, 30, 92, TRANG); chu(c, ten, -318, -112, 56, m, giua=False); return c

    def _hai_o(self, c, t):
        if t < self.s[1] - .05 or t > self.hoi + .1: return
        kb = self.kb; a, b, p = self._vi_tri(t); sau = t > self.lat + .27
        di = muot(t, self.lon, self.lon + .42)        # ô SPEND rơi khỏi khung, ô SAVE nhường chỗ biểu đồ
        # lương trên cùng
        y0 = 760; vao = 1 - ra(t, self.s[1] - .05, .4)
        lan = [x[k] for x in kb["chi"] for k in ("truoc",)]; con = kb["luong"]; dem = con
        if not sau:
            for g, m in zip(lan, self.chi): dem -= g * muot(t, m, m + .30)
        else:
            dem = con * ra(t, self.lat + .30, .3) - kb["de_danh"] * muot(t, self.bo, self.bo + .4) - (con - kb["de_danh"]) * muot(t, self.tieu, self.tieu + .62)
        n = math.ceil(dem / self.moi - 1e-6)
        ve = []
        def spend():
            c.save(); c.translate(0, 1300 * di); self._o(c, a, "2" if sau else "1", kb["nhan"]["tieu"], DO if not sau else (.28, .36, .40))
            for i, q in enumerate(kb["chi"]):
                x = -205 + i * 250; t1 = self.chi[i] + .22 if not sau else self.tieu + .20 + i * .13; gt = q["sau" if sau else "truoc"]
                day = kep((t - t1) / .2) if (t > self.chi[i] if not sau else t > self.tieu) else 0
                kk = 1 + .13 * math.exp(-max(0, t - t1) * 9) * (t > t1)
                c.save(); c.translate(x, 50); c.scale(kk, kk); hop(c, -113, -108, 226, 216, 26); c.set_source_rgb(*tron((.94, .93, .90), (1, .86, .82) if not sau else (.86, .93, .88), day)); c.fill()
                bieu_tuong(c, q["mon"], 0, -44, .95, tron((.62, .64, .62), DO if not sau else XANH, day)); chu(c, q["mon"], 0, 42, 38, MUC, .55 + .45 * day)
                chu(c, usd(gt * kep((t - t1) / .25)) if day else "$0", 0, 92, 46, tron((.62, .64, .62), DO if not sau else XANH, day)); c.restore()
            c.restore(); c.restore()
        def save():
            if t > self.lon + .02: return
            self._o(c, b, "1" if sau else "2", kb["nhan"]["de"], XANH if sau else (.28, .36, .40))
            d = kb["de_danh"] * muot(t, self.bo + .25, self.bo + .70) if sau else 0
            rung = .07 * math.exp(-max(0, t - self.het) * 5) * math.sin((t - self.het) * 40) if t > self.het and not sau else .03 * math.sin((t - self.bo) * 40) * math.exp(-abs(t - self.bo - .5) * 6) * sau
            lo(c, 285, 150, 200, 238, .62 * d / kb["de_danh"], t, muot(t, self.bo + .4, self.bo + .7) * .9 if sau else 0, rung)
            kk = nay(t, self.het, .3) if t > self.het and not sau else 1
            chu(c, usd(d), -90, 92, 150, DO if t > self.het and not sau else XANH if d > 1 else (.62, .64, .62), k=kk); c.restore()
            if t > self.het + .1 and not sau:
                for i in range(2):
                    u = t - self.het - .12 - i * .25
                    if u > 0: c.save(); c.translate(b[0] + 290 + 70 * math.sin(u * 4 + i * 2), b[1] - 130 - 230 * u); c.scale(1.3, 1.3); V.ngai(c, t + i); c.restore()
        (spend(), save()) if p > 0 else (save(), spend())
        # chồng lương vẽ sau cùng để tiền rơi phủ lên ô
        c.save(); c.translate(-1150 * di, -900 * vao)
        xep(c, 300, y0 - 20, n, .82)
        if n == 0 and t < self.lon: c.save(); c.translate(300, y0 - 70); c.scale(1.5, .5); c.arc(0, 0, 95, 0, 7); c.restore(); c.set_dash([16, 14]); c.set_line_width(5); c.set_source_rgba(*DO, .7); c.stroke(); c.set_dash([])
        chu(c, kb["nhan"]["luong"], 500, y0 - 165, 46, (.36, .44, .42), giua=False); chu(c, usd(round(dem / 10) * 10), 496, y0 - 48, 124, DO if dem < 1 else XANH, giua=False)
        c.restore()
        # cọc tiền bay vào ô
        def bay(t0, xd, yd, so, gian=.05, d=.36):
            for j in range(so):
                u = (t - t0 - j * gian) / d
                if 0 < u < 1:
                    e = u * u * (3 - 2 * u); coc_tien(c, 300 + (xd - 300) * e, 640 + (yd - 640) * e * e - (190 if yd < 1000 and xd > 700 else 130) * math.sin(math.pi * u), u * 1.6 * (1 if xd > 300 else -1), .72 - .34 * u)
        if not sau:
            for i, m in enumerate(self.chi): bay(m - .08, a[0] - 205 + i * 250, a[1] + 20, (6, 3, 2)[i], .035)
        elif t < self.lon:
            bay(self.bo - .02, b[0] + 285, b[1] - 110, 4, .06, .42)
            for i in range(3): bay(self.tieu - .06 + i * .13, a[0] - 205 + i * 250, a[1] + 20, (5, 2, 1)[i], .04)
        # mũi tên đảo chiều
        u = t - self.lat + .22
        if 0 < u < 1.1:
            al = (1 - muot(u, .75, 1.1)) * muot(u, 0, .12); c.save(); c.translate(540, 1190); c.rotate(math.pi * muot(u, .05, .75)); c.scale(1.1, 1.1)
            for h in (0, math.pi):
                c.save(); c.rotate(h); c.new_path(); c.arc(0, 0, 92, -.9, 1.05); c.set_line_width(26); c.set_line_cap(cairo.LINE_CAP_ROUND); c.set_source_rgba(*VANG, al); c.stroke()
                x, y = 92 * math.cos(1.1), 92 * math.sin(1.1); c.move_to(x - 48, y + 30); c.line_to(x + 34, y - 30 + 26); c.line_to(x - 26, y - 44); c.close_path(); c.fill(); c.restore()
            c.restore()

    # ---- cảnh 6: giữ lại được, tăng theo từng kỳ lương ----
    def _bieu_do(self, c, t):
        a = muot(t, self.lon + .05, self.lon + .4)
        if a <= 0: return
        kb = self.kb; di = muot(t, self.hoi, self.hoi + .35); c.save(); c.translate(0, 1100 * (1 - a) - 0 * di)
        the(c, 540, 1010, 950, 1000, TRANG, 44); y0 = 1390; L = kb["nhan"]
        for i in range(5):
            c.rectangle(120, y0 - i * 165, 840, 3); c.set_source_rgba(.07, .13, .12, .10); c.fill()
        n = 5; t0 = self.lon + .38
        for i in range(n):
            k = nay(t, t0 + i * .25, .34); hh = (i + 1) * 128 * k; x = 190 + i * 175
            if k > 0:
                g = cairo.LinearGradient(0, y0 - hh, 0, y0); g.add_color_stop_rgb(0, .10, .66, .41); g.add_color_stop_rgb(1, *XANH)
                c.rectangle(x - 62, y0 - hh + 20, 124, max(0, hh - 20)); c.set_source(g); c.fill(); hop(c, x - 62, y0 - hh, 124, min(60, max(1, hh)), min(20, max(.5, hh / 2))); c.set_source_rgb(.10, .66, .41); c.fill()
                chu(c, usd((i + 1) * kb["de_danh"]), x, y0 - hh - 22, 48, MUC, kep(k), k=min(1, k))
            chu(c, str(i + 1), x, y0 + 58, 44, (.42, .48, .46))
        chu(c, L["ky"], 540, y0 + 104, 34, (.42, .48, .46))
        w = 840 * ra(t, t0 - .1, 1.2); c.move_to(120, y0 - 6); c.line_to(120 + w, y0 - 6); c.set_line_width(12); c.set_source_rgb(*DO); c.stroke()
        for i, (txt, m) in enumerate(((f"{L['sau']}: save first", XANH), (f"{L['truoc']}: $0 saved", DO))):
            hop(c, 120, 566 + i * 66, 40, 40, 10); c.set_source_rgb(*m); c.fill(); chu(c, txt, 180, 602 + i * 66, 44, m, giua=False)
        c.restore()

    # ---- cảnh 7: câu hỏi kéo sang video dài ----
    def _hoi(self, c, t):
        a = muot(t, self.hoi, self.hoi + .22)
        if a <= 0: return
        g = cairo.RadialGradient(540, 1000, 0, 540, 1000, 1700 * a + 1); g.add_color_stop_rgb(0, .07, .56, .35); g.add_color_stop_rgb(1, .03, .36, .23)
        c.save(); c.arc(540, 1000, 1500 * a, 0, 7); c.clip(); c.set_source(g); c.paint()
        for y in range(0, CAO, 64): c.rectangle(0, y, RONG, 2.5); c.set_source_rgba(1, 1, 1, .07); c.fill()
        lac = .035 * math.sin(t * 9) * math.exp(-max(0, t - self.hoi - .3) * 1.5); k = nay(t, self.hoi + .06, .45)
        c.save(); c.translate(540, 1290); c.scale(k, k); lo(c, 0, 0, 440, 560, .62, t, .7, lac); chu(c, "?%", 0, -190, 250, MUC, vien=30, mv=TRANG, k=1 + .03 * math.sin(t * 6)); c.restore()
        for i in range(12):
            u = (t - self.hoi - .12 - i * .11) / .55
            if 0 < u < 1: c.save(); c.translate(540 + 70 * math.sin(i * 2.3) * (1 - u), 420 + 290 * u * u); V.dong_xu(c, 30, math.cos(u * 9 + i)); c.restore()
        L = self.kb["nhan"]; chu(c, L["hoi"], 540, 300, 92, TRANG, k=nay(t, self.hoi + .10, .35))
        k2 = nay(t, self.hoi + .62, .35) * (1 + .03 * math.sin((t - self.hoi) * 8))
        if k2 > .02:
            c.save(); c.translate(540, 1440); c.scale(k2, k2); w = rong(c, L["ket"], 58) + 170; hop(c, -w / 2, -62, w, 124, 62); c.set_source_rgb(*VANG); c.fill()
            c.move_to(-w / 2 + 52, -26); c.line_to(-w / 2 + 96, 0); c.line_to(-w / 2 + 52, 26); c.close_path(); c.set_source_rgb(*MUC); c.fill(); chu(c, L["ket"], 34, 21, 58, MUC); c.restore()
        c.restore()

    def ve(self, c, t):
        s = nen(0); c.set_source_surface(s, -60, -120 - 64 * .35 * t % 64); c.paint()
        # máy quay thở nhẹ, giật nhẹ khi tiền rơi
        giat = sum(math.exp(-(t - m) * 11) * math.sin((t - m) * 55) for m in (*[x + .25 for x in self.chi], self.bo + .3) if t > m) * 5
        z = 1 + .012 * math.sin(t * .9); c.save(); c.translate(540, 960 + giat); c.scale(z, z); c.translate(-540, -960)
        self._tuan(c, t); self._hai_o(c, t); self._bieu_do(c, t)
        if t < self.hoi + .05: self._phu_de(c, t)
        c.restore(); self._hoi(c, t)

    def su_kien(self):
        r = [(.05, "dap", .5)] + [(.42 + (i + 1) * .16, "tien", .42) for i in range(10)] + [(2.02, "dap", .8), (2.05, "xiu", .30)]
        r += [(self.s[1] - .05, "luot", .7), (self.s[1] + .25, "bat", .4)]
        for m in self.chi: r += [(m, "tien", .5), (m + .22, "thu_ngan", .55)]
        r += [(self.het, "xiu", .55), (self.het, "dap", .4), (self.lat - .1, "luot", .9), (self.lat + .48, "dap", .6), (self.bo, "tien", .4)]
        r += [(self.bo + .3 + i * .09, "xu", .5) for i in range(4)] + [(self.bo + .62, "chuong", .4), (self.tieu, "tien", .5)] + [(self.tieu + .2 + i * .13, "bat", .4) for i in range(3)]
        r += [(self.lon, "luot", .6)] + [(self.lon + .38 + i * .25, f"not{i}", .42) for i in range(5)]
        return r + [(self.hoi, "luot", .7), (self.hoi + .2, "chuong", .35)] + [(self.hoi + .6 + i * .22, "xu", .28) for i in range(5)] + [(self.hoi + .62, "bat", .5)]


KIEU = {"dao_thu_tu": DaoThuTu}


def dung(canh, am_thanh, tep, *, crf=17, nhan=None):
    """Vẽ song song theo số lõi CPU rồi ghép với âm thanh."""
    tep = Path(tep); nhan = nhan or os.cpu_count() or 1; n = round(canh.tong * FPS); moc = [round(i * n / nhan) for i in range(nhan + 1)]; tam, con = [], []
    for i in range(nhan):
        f = tep.with_suffix(f".p{i}.mp4"); tam.append(f); pid = os.fork()
        if pid == 0:
            ma = 1
            try:
                s = cairo.ImageSurface(cairo.FORMAT_RGB24, RONG, CAO)
                p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{RONG}x{CAO}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "fast", "-crf", str(crf), "-pix_fmt", "yuv420p", "-threads", "1", str(f)], stdin=subprocess.PIPE)
                for k in range(moc[i], moc[i + 1]):
                    canh.ve(cairo.Context(s), k / FPS); s.flush(); p.stdin.write(bytes(s.get_data()))
                p.stdin.close(); ma = p.wait()
            except BaseException:
                import traceback; traceback.print_exc()
            finally:
                os._exit(ma)
        con.append(pid)
    if any([os.waitpid(p, 0)[1] for p in con]): raise RuntimeError("Vẽ khung hình lỗi")
    ds = tep.with_suffix(".txt"); ds.write_text("".join(f"file '{f.resolve()}'\n" for f in tam))
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(ds), "-i", str(am_thanh), "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", str(canh.tong), "-movflags", "+faststart", str(tep)], check=True)
    for f in (*tam, ds): f.unlink()
    return tep
