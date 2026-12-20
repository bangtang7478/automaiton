"""Cảnh chung cho mọi Short tài chính: mỗi câu đọc đi kèm một hình động (`kb["hinh"][i]`), nền giấy kế toán như video mẫu.

Kiểu hình (khoá `type`, do kịch bản chọn và đã được kiểm):
  number   {value, label}                        một con số lớn đếm lên
  compare  {a_label, a_value, b_label, b_value}  hai cột so sánh
  list     {items: [<=3 chữ ngắn]}               ba thẻ hiện lần lượt
  split    {total, parts: [{label, value}]}      chia một khoản tiền thành phần
  growth   {start, rate, years, per, final}      đường tăng trưởng (final do code tính sẵn)
  word     {text}                                chữ khoá trên thẻ
  headline {text, tag}                           tiêu đề tin (Short tin tài chính)
Câu đầu luôn là thẻ tiêu đề (`kb["tieu_de"]`), câu cuối là lời kêu gọi theo dõi.
"""
from __future__ import annotations

import math
import re

import cairocffi as cairo

from . import do_vat as V
from . import dung
from .dung import (CAO, DO, FPS, GIAY, MUC, RONG, TRANG, VANG, XANH, chu, hop, kep, lo, muot, nay, nen, ra, rong, the, tron, xep)

XAM = (.42, .48, .46)
NHAT = (.94, .93, .90)


def so(v) -> float:
    """"$2,000" -> 2000, "7%" -> 7, "1.5 million" -> 1500000."""
    s = str(v).lower().replace(",", "")
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    if not m:
        return 0.0
    x = float(m[0])
    for chu_, k in (("trillion", 1e12), ("billion", 1e9), ("million", 1e6), ("thousand", 1e3)):
        if chu_ in s:
            x *= k
    if re.search(r"\d\s?k\b", s):
        x *= 1e3
    return x


def dinh_dang(goc: str, x: float) -> str:
    """Viết x theo đúng kiểu của chuỗi gốc ($, %, số trơn)."""
    s = str(goc)
    if "%" in s:
        return f"{x:.1f}%".replace(".0%", "%")
    tien = "$" in s
    if abs(x) >= 1e6:
        t = f"{x / 1e6:.1f}".rstrip("0").rstrip(".") + "M"
    else:
        t = f"{x:,.0f}"
    return ("$" if tien else "") + t


def vua_co(c, txt, co, w):
    while co > 22 and rong(c, txt, co) > w:
        co *= .93
    return co


def chia_dong(c, txt, co, w):
    dong, cur = [], ""
    for tu in str(txt).split():
        thu = (cur + " " + tu).strip()
        if cur and rong(c, thu, co) > w:
            dong.append(cur); cur = tu
        else:
            cur = thu
    return dong + ([cur] if cur else [])


class CanhChung:
    def __init__(self, kb, tg, cum):
        self.kb = kb
        self.s, self.e = [x["start"] for x in tg], [x["end"] for x in tg]
        self.n = len(tg)
        self.tong = round((self.e[-1] + .45) * FPS) / FPS
        self.hinh = list(kb.get("hinh") or [])
        self.hinh += [{"type": "word", "text": ""}] * (self.n - len(self.hinh))
        self.cum = cum
        self.ket = self.s[-1] - .06

    # ---------------------------------------------------------------- phụ đề (như video mẫu)
    def dat_phu_de(self, doan):
        cum_all = []
        for txt, a, b in doan:
            tu = txt.split(); n = [len(x.strip(".,?!")) + 1.6 for x in tu]; t = a; moc = []
            for x, q in zip(tu, n):
                moc.append((x, t, t + (b - a) * q / sum(n))); t = moc[-1][2]
            cum = []
            for x in moc:
                if cum and (len(cum) == 3 or (len(cum) > 1 and cum[-1][0][-1] in '.?!' and cum[0][0][-1] not in '.?!') or len(" ".join(y[0] for y in cum)) + len(x[0]) > 17):
                    cum_all.append(cum); cum = []
                cum.append(x)
            if cum:
                cum_all.append(cum)
        self.phu_de = [(q[0][1], cum_all[i + 1][0][1] if i + 1 < len(cum_all) else q[-1][2] + .3, q) for i, q in enumerate(cum_all)]

    def _phu_de(self, c, t):
        for a, b, q in self.phu_de:
            if a >= self.s[1] - .05 and a <= t < b:
                co = 86; w = [rong(c, x[0], co) for x in q]; kh = 26; tg = sum(w) + kh * (len(w) - 1)
                if tg > 960:
                    k0 = 960 / tg; co *= k0; w = [x * k0 for x in w]; kh *= k0; tg = 960
                k = .9 + .1 * nay(t, a, .18)
                c.save(); c.translate(540, 372); c.scale(k, k); x = -tg / 2
                for (tu, a0, a1), ww in zip(q, w):
                    if a0 <= t < a1:
                        hop(c, x - 12, -co * .88, ww + 24, co * 1.16, 16); c.set_source_rgb(*VANG); c.fill()
                    chu(c, tu, x, 0, co, MUC, giua=False); x += ww + kh
                c.restore()

    # ---------------------------------------------------------------- nhãn trên cùng
    def _nhan(self, c, t):
        txt = self.kb.get("nhan_tren") or "MONEY TIP"
        m = DO if self.kb.get("loai") == "tin" else XANH
        co = 40; w = rong(c, txt, co) + 56; a = ra(t, .05, .4)
        c.save(); c.translate(540, 176 - 40 * (1 - a)); hop(c, -w / 2, -42, w, 64, 32); c.set_source_rgba(*m, a); c.fill()
        chu(c, txt, 0, 4, co, TRANG, a); c.restore()

    # ---------------------------------------------------------------- câu 0: tiêu đề
    def _tieu_de(self, c, t):
        di = muot(t, self.s[1] - .18, self.s[1] + .12)
        if di >= 1:
            return
        dong = self.kb["tieu_de"]
        c.save(); c.translate(0, -300 * di * di)
        y = 690
        for i, d in enumerate(dong):
            co = vua_co(c, d["chu"], d.get("co", 96), 960)
            k = nay(t, .05 + i * .12, .38)
            c.save(); c.translate(540, y); c.scale(k, k)
            if d.get("nhan"):
                w = rong(c, d["chu"], co); hop(c, -w / 2 - 22, -co * .98, w + 44, co * 1.3, 18); c.set_source_rgba(*VANG, 1 - di); c.fill()
            chu(c, d["chu"], 0, 0, co, MUC, 1 - di); c.restore()
            y += co * 1.32
        # chồng tiền và lọ xu bên dưới, lớn dần
        k = max(.02, ra(t, .3, .6))
        c.translate(0, 700 * di)
        xep(c, 330, 1520, int(1 + 6 * kep((t - .3) / max(.4, self.s[1] - .5))), 1.05 * k)
        lo(c, 760, 1520, 260, 320, .2 + .5 * kep((t - .4) / max(.4, self.s[1] - .4)), t, .5 * k)
        c.restore()

    # ---------------------------------------------------------------- các kiểu hình
    def _number(self, c, h, p, t, t0):
        v = h.get("value", ""); x = so(v); k = nay(t, t0 + .05, .4)
        the(c, 540, 1010, 900, 640, TRANG, 44)
        lab = str(h.get("label", "")).upper()
        if lab:
            co = vua_co(c, lab, 60, 780); chu(c, lab, 540, 830, co, XAM)
        hien = dinh_dang(v, x * ra(t, t0 + .05, .7)) if x else str(v)
        co = vua_co(c, str(v), 230, 800)
        c.save(); c.translate(540, 1120); c.scale(k, k); chu(c, hien, 0, 0, co, XANH, vien=0); c.restore()
        for i in range(7):                                  # xu bắn ra khi số chạy xong
            u = (t - t0 - .65 - i * .06) / .7
            if 0 < u < 1:
                g = i * 2.4
                c.save(); c.translate(540 + 420 * math.cos(g) * u, 1050 - 300 * math.sin(g) * u + 500 * u * u); V.dong_xu(c, 26, math.cos(u * 10 + i)); c.restore()

    def _compare(self, c, h, p, t, t0):
        the(c, 540, 1020, 940, 900, TRANG, 44)
        a, b = so(h.get("a_value")), so(h.get("b_value")); top = max(a, b, 1e-9); y0 = 1350; H = 520
        for i, (lab, gt, x, m) in enumerate(((h.get("a_label", ""), h.get("a_value", ""), 330, DO), (h.get("b_label", ""), h.get("b_value", ""), 750, XANH))):
            k = nay(t, t0 + .1 + i * .35, .45); hh = max(6, H * (so(gt) / top)) * kep(k)
            c.rectangle(x - 120, y0 - hh, 240, hh); c.set_source_rgb(*m); c.fill()
            hop(c, x - 120, y0 - hh - 4, 240, min(40, hh), min(18, hh / 2)); c.fill()
            co = vua_co(c, str(gt), 92, 330); chu(c, dinh_dang(gt, so(gt) * kep(k)) if so(gt) else str(gt), x, y0 - hh - 34, co, m, kep(k * 1.4))
            co = vua_co(c, str(lab).upper(), 50, 380); chu(c, str(lab).upper(), x, y0 + 74, co, MUC)
        c.rectangle(150, y0, 780, 5); c.set_source_rgb(*MUC); c.fill()
        if p > .55 and b != a:                               # chênh lệch
            d = abs(b - a); k = nay(t, t0 + .1 + .55 * (self._dai(t0)), .4)
            txt = ("+" if b > a else "-") + dinh_dang(h.get("b_value", ""), d)
            c.save(); c.translate(540, 660); c.scale(k, k); w = rong(c, txt, 72) + 60; hop(c, -w / 2, -62, w, 88, 44); c.set_source_rgb(*VANG); c.fill(); chu(c, txt, 0, 4, 72, MUC); c.restore()

    def _list(self, c, h, p, t, t0):
        it = [str(x).upper() for x in (h.get("items") or [])][:3]
        d = self._dai(t0)
        for i, x in enumerate(it):
            t1 = t0 + .05 + i * d / max(1, len(it)) * .8; k = nay(t, t1, .4)
            if k <= 1e-3:
                continue
            y = 760 + i * 270
            c.save(); c.translate(540, y); c.scale(k, k); the(c, 0, 0, 900, 220, TRANG, 36)
            c.arc(-350, 0, 62, 0, 7); c.set_source_rgb(*(XANH, VANG, DO)[i % 3]); c.fill(); chu(c, str(i + 1), -350, 30, 80, TRANG if i != 1 else MUC)
            co = vua_co(c, x, 74, 620); chu(c, x, -250, co * .36, co, MUC, giua=False); c.restore()

    def _split(self, c, h, p, t, t0):
        tong = so(h.get("total")); ph = [q for q in (h.get("parts") or []) if isinstance(q, dict)][:4]
        the(c, 540, 1010, 960, 860, TRANG, 44)
        txt = str(h.get("total", "")); co = vua_co(c, txt, 150, 800); chu(c, txt, 540, 790, co, MUC, k=nay(t, t0 + .02, .35))
        x = 110; W = 860; mau = (XANH, VANG, DO, (.25, .45, .75)); d = self._dai(t0)
        for i, q in enumerate(ph):
            w = W * so(q.get("value")) / max(tong, 1e-9); t1 = t0 + .2 + i * d * .7 / max(1, len(ph)); g = ra(t, t1, .45)
            c.rectangle(x, 900, w * g, 190); c.set_source_rgb(*mau[i % 4]); c.fill()
            if g > .3:
                cx = x + w / 2; lab = str(q.get("label", "")).upper(); v = str(q.get("value", ""))
                c.save(); c.translate(cx, 1180 + (i % 2) * 150); a = kep((g - .3) / .5)
                c.move_to(0, -95); c.line_to(0, -40); c.set_line_width(4); c.set_source_rgba(*MUC, a); c.stroke()
                cv = vua_co(c, v, 62, 300); chu(c, v, 0, 10, cv, mau[i % 4], a, vien=10)
                cl = vua_co(c, lab, 40, 300); chu(c, lab, 0, 62, cl, MUC, a); c.restore()
            x += w
        hop(c, 110, 900, 860, 190, 8); c.set_line_width(6); c.set_source_rgb(*MUC); c.stroke()

    def _growth(self, c, h, p, t, t0):
        bd, r, n = so(h.get("start")), so(h.get("rate")) / 100, max(1, int(so(h.get("years")) or 1))
        thang = str(h.get("per", "")).startswith("month")
        def gia_tri(y):
            if thang:
                i = r / 12
                return bd * (((1 + i) ** (12 * y) - 1) / i if i else 12 * y)
            return bd * (1 + r) ** y
        cuoi = gia_tri(n); gop = bd * 12 * n if thang else bd
        the(c, 540, 1030, 960, 940, TRANG, 44)
        X0, Y0, W, H = 150, 1360, 790, 560; d = self._dai(t0); g = ra(t, t0 + .15, max(.8, d * .75))
        for i in range(5):
            c.rectangle(X0, Y0 - i * H / 4, W, 3); c.set_source_rgba(*MUC, .10); c.fill()
        c.move_to(X0, Y0); m = 60
        for j in range(m + 1):
            y = n * j / m * g; c.line_to(X0 + W * j / m * g, Y0 - H * gia_tri(y) / cuoi)
        c.line_to(X0 + W * g, Y0); c.close_path(); c.set_source_rgba(*XANH, .18); c.fill()
        c.move_to(X0, Y0 - H * gia_tri(0) / cuoi)
        for j in range(m + 1):
            y = n * j / m * g; c.line_to(X0 + W * j / m * g, Y0 - H * gia_tri(y) / cuoi)
        c.set_line_width(12); c.set_line_cap(cairo.LINE_CAP_ROUND); c.set_line_join(cairo.LINE_JOIN_ROUND); c.set_source_rgb(*XANH); c.stroke()
        if thang:                                            # phần tự góp, để thấy phần lãi
            c.move_to(X0, Y0); c.line_to(X0 + W * g, Y0 - H * gop * g / cuoi); c.set_dash([18, 14]); c.set_line_width(6); c.set_source_rgb(*XAM); c.stroke(); c.set_dash([])
        hien = gia_tri(n * g); x, y = X0 + W * g, Y0 - H * hien / cuoi
        c.arc(x, y, 18, 0, 7); c.set_source_rgb(*VANG); c.fill()
        txt = dinh_dang("$", hien); co = vua_co(c, txt, 88, 520)
        chu(c, txt, min(x, 760), max(y - 40, 640), co, XANH, vien=14, mv=TRANG)
        chu(c, "0", X0, Y0 + 60, 40, XAM); chu(c, f"{n} YEARS", X0 + W, Y0 + 60, 40, XAM)
        sub = f"{h.get('start')} {'A MONTH' if thang else ''} AT {h.get('rate')}".replace("  ", " ")
        co = vua_co(c, sub, 46, 820); chu(c, sub, 540, 640 if y > 760 else 1470, co, XAM)

    def _word(self, c, h, p, t, t0):
        txt = str(h.get("text") or "").upper()
        if not txt:
            return
        co = 112; dong = chia_dong(c, txt, co, 820)
        while len(dong) > 3 and co > 40:
            co *= .9; dong = chia_dong(c, txt, co, 820)
        hh = len(dong) * co * 1.25 + 160
        the(c, 540, 1000, 940, hh, TRANG, 44)
        y = 1000 - hh / 2 + 80 + co
        for i, d in enumerate(dong):
            k = nay(t, t0 + .05 + i * .1, .38); c.save(); c.translate(540, y); c.scale(k, k)
            if i == len(dong) - 1:
                w = rong(c, d, co); hop(c, -w / 2 - 18, -co * .9, w + 36, co * 1.2, 16); c.set_source_rgb(*VANG); c.fill()
            chu(c, d, 0, 0, co, MUC); c.restore(); y += co * 1.25
        k = ra(t, t0 + .2, .5); xep(c, 540, 1000 + hh / 2 + 330, 3, .9 * k) if k > .05 else None

    def _headline(self, c, h, p, t, t0):
        txt = str(h.get("text") or ""); co = 74; dong = chia_dong(c, txt, co, 800)
        while len(dong) > 5 and co > 40:
            co *= .9; dong = chia_dong(c, txt, co, 800)
        hh = len(dong) * co * 1.28 + 230
        the(c, 540, 1000, 960, hh, TRANG, 40)
        tag = str(h.get("tag") or "MONEY NEWS").upper(); w = rong(c, tag, 38) + 50
        hop(c, 100, 1000 - hh / 2 + 40, w, 60, 30); c.set_source_rgb(*DO); c.fill(); chu(c, tag, 100 + w / 2, 1000 - hh / 2 + 84, 38, TRANG)
        y = 1000 - hh / 2 + 150 + co
        for i, d in enumerate(dong):
            a = kep((t - t0 - .05 - i * .12) / .25); chu(c, d, 110, y, co, MUC, a, giua=False); y += co * 1.28

    def _dai(self, t0):
        i = min(range(self.n), key=lambda k: abs(self.s[k] - t0))
        return max(.6, self.e[i] - self.s[i])

    # ---------------------------------------------------------------- câu cuối: kêu gọi
    def _ket(self, c, t):
        a = muot(t, self.ket, self.ket + .25)
        if a <= 0:
            return
        g = cairo.RadialGradient(540, 1000, 0, 540, 1000, 1700 * a + 1); g.add_color_stop_rgb(0, .07, .56, .35); g.add_color_stop_rgb(1, .03, .36, .23)
        c.save(); c.arc(540, 1000, 1500 * a, 0, 7); c.clip(); c.set_source(g); c.paint()
        for y in range(0, CAO, 64):
            c.rectangle(0, y, RONG, 2.5); c.set_source_rgba(1, 1, 1, .07); c.fill()
        k = nay(t, self.ket + .06, .45)
        c.save(); c.translate(540, 1290); c.scale(k, k); lo(c, 0, 0, 440, 560, .62, t, .7, .03 * math.sin(t * 9)); c.restore()
        for i in range(12):
            u = (t - self.ket - .12 - i * .11) / .55
            if 0 < u < 1:
                c.save(); c.translate(540 + 70 * math.sin(i * 2.3) * (1 - u), 420 + 290 * u * u); V.dong_xu(c, 30, math.cos(u * 9 + i)); c.restore()
        txt = self.kb.get("ket_chu") or "NEW MONEY TIP EVERY DAY"
        co = 88; dong = chia_dong(c, txt, co, 900); y = 300
        for d in dong:
            chu(c, d, 540, y, co, TRANG, k=nay(t, self.ket + .10, .35)); y += co * 1.2
        nut = self.kb.get("ket_nut") or "Follow"
        k2 = nay(t, self.ket + .55, .35) * (1 + .03 * math.sin((t - self.ket) * 8))
        if k2 > .02:
            c.save(); c.translate(540, 1500); c.scale(k2, k2); w = rong(c, nut, 58) + 170; hop(c, -w / 2, -62, w, 124, 62); c.set_source_rgb(*VANG); c.fill()
            c.move_to(-w / 2 + 52, -26); c.line_to(-w / 2 + 96, 0); c.line_to(-w / 2 + 52, 26); c.close_path(); c.set_source_rgb(*MUC); c.fill(); chu(c, nut, 34, 21, 58, MUC); c.restore()
        c.restore()

    VE = {"number": _number, "compare": _compare, "list": _list, "split": _split, "growth": _growth, "word": _word, "headline": _headline}

    def _hinh(self, c, t):
        for i in range(1, self.n - 1):
            t0 = self.s[i] - .12
            t1 = self.s[i + 1] - .12
            if not (t0 - .05 <= t < t1 + .35):
                continue
            vao = ra(t, t0 + .16, .42); di = muot(t, t1, t1 + .24)       # hình cũ ra hẳn rồi hình mới mới vào
            if di >= 1:
                continue
            p = kep((t - self.s[i]) / max(.3, self.e[i] - self.s[i]))
            c.save(); c.translate(-1150 * di * di, 1000 * (1 - vao)); c.push_group()
            f = self.VE.get(self.hinh[i].get("type"), CanhChung._word)
            f(self, c, self.hinh[i], p, t, t0)
            c.pop_group_to_source(); c.paint_with_alpha(1 - di); c.restore()

    def ve(self, c, t):
        s = nen(0); c.set_source_surface(s, -60, -120 - 64 * .35 * t % 64); c.paint()
        z = 1 + .012 * math.sin(t * .9); c.save(); c.translate(540, 960); c.scale(z, z); c.translate(-540, -960)
        self._nhan(c, t); self._tieu_de(c, t); self._hinh(c, t)
        if t < self.ket + .05:
            self._phu_de(c, t)
        c.restore(); self._ket(c, t)

    def su_kien(self):
        r = [(.05, "dap", .5)] + [(.3 + i * .12, "tien", .3) for i in range(4)]
        for i in range(1, self.n - 1):
            t0 = self.s[i] - .12; ty = self.hinh[i].get("type")
            r.append((t0, "luot", .55))
            if ty == "number":
                r += [(t0 + .7 + j * .07, "xu", .35) for j in range(4)] + [(t0 + .1, "thu_ngan", .4)]
            elif ty == "compare":
                r += [(t0 + .1, "not0", .4), (t0 + .45, "not2", .4)]
            elif ty == "list":
                d = self._dai(t0); r += [(t0 + .05 + j * d / 3 * .8, f"not{j}", .4) for j in range(3)]
            elif ty == "split":
                r += [(t0 + .2 + j * .25, "tien", .45) for j in range(3)]
            elif ty == "growth":
                r += [(t0 + .15 + j * .25, f"not{j}", .35) for j in range(5)]
            else:
                r.append((t0 + .1, "bat", .45))
        return r + [(self.ket, "luot", .7), (self.ket + .2, "chuong", .35)] + [(self.ket + .6 + i * .22, "xu", .28) for i in range(5)] + [(self.ket + .57, "bat", .5)]


dung.KIEU["chung"] = CanhChung
