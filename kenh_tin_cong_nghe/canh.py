"""Cảnh đồ hoạ riêng của kênh công nghệ, cắm thêm vào kenh_chung.do_hoa_dong:

    {"loai": "cua_so",  "kieu": "chat"|"ma"|"web"}          câu đọc gõ dần trong một cửa sổ ứng dụng tự vẽ
    {"loai": "so_sanh", "cot": [["Before", "20%", 20], ["Now", "35%", 35]]}   hai cột lớn lên từ số trong câu
    {"loai": "chip"}                                         con chip có xung chạy trên mạch
    {"loai": "mang", "canh_bao": true}                       mạng máy, một nút đỏ lan sang nút bên cạnh
    {"loai": "tac_dong", "nhan": "WHAT IT MEANS FOR YOU"}     câu nói tin này ảnh hưởng gì đến người xem

Không vẽ logo hay giao diện thật của hãng nào.
"""
from __future__ import annotations

import math
import random
import re

import cv2

from kenh_chung import bien_tap, do_hoa_dong as dh

# ---------------------------------------------------------------- hình nét thêm cho công nghệ
HINH_THEM = {
    "chip": [dh._hop(0.26, 0.26, 0.74, 0.74), dh._hop(0.4, 0.4, 0.6, 0.6)] + [[(x, a), (x, b)] for x in (0.36, 0.5, 0.64) for a, b in ((0.08, 0.26), (0.74, 0.92))]
    + [[(a, y), (b, y)] for y in (0.36, 0.5, 0.64) for a, b in ((0.08, 0.26), (0.74, 0.92))],
    "robot": [dh._hop(0.2, 0.32, 0.8, 0.78), [(0.5, 0.32), (0.5, 0.16)], dh._cung(0.5, 0.12, 0.04), dh._cung(0.37, 0.51, 0.06), dh._cung(0.63, 0.51, 0.06), [(0.36, 0.67), (0.64, 0.67)],
              [(0.2, 0.46), (0.1, 0.46), (0.1, 0.64), (0.2, 0.64)], [(0.8, 0.46), (0.9, 0.46), (0.9, 0.64), (0.8, 0.64)]],
    "khoa": [dh._hop(0.2, 0.44, 0.8, 0.9), [(0.32, 0.44), (0.32, 0.3)] + dh._cung(0.5, 0.3, 0.18, 180, 360) + [(0.68, 0.44)], dh._cung(0.5, 0.62, 0.06), [(0.5, 0.68), (0.5, 0.78)]],
    "canh_bao": [[(0.5, 0.1), (0.94, 0.86), (0.06, 0.86), (0.5, 0.1)], [(0.5, 0.36), (0.5, 0.62)], dh._cung(0.5, 0.73, 0.025)],
    "dien_thoai": [dh._hop(0.28, 0.06, 0.72, 0.94), [(0.42, 0.13), (0.58, 0.13)], [(0.44, 0.86), (0.56, 0.86)], [(0.37, 0.3), (0.63, 0.3)], [(0.37, 0.42), (0.56, 0.42)]],
    "dam_may": [dh._cung(0.32, 0.56, 0.18, 90, 270) + dh._cung(0.48, 0.38, 0.2, 190, 330) + dh._cung(0.72, 0.54, 0.17, 280, 450) + [(0.32, 0.74)], [(0.5, 0.92), (0.5, 0.56)], [(0.4, 0.66), (0.5, 0.56), (0.6, 0.66)]],
    "xe": [[(0.06, 0.66), (0.06, 0.5), (0.22, 0.46), (0.34, 0.28), (0.68, 0.28), (0.82, 0.46), (0.94, 0.5), (0.94, 0.66), (0.06, 0.66)], dh._cung(0.26, 0.68, 0.09), dh._cung(0.74, 0.68, 0.09), [(0.51, 0.28), (0.51, 0.46)],
           [(0.22, 0.46), (0.82, 0.46)]],
    "mat": [[(0.04, 0.5)] + [(0.04 + 0.92 * i / 30, 0.5 - 0.27 * math.sin(math.pi * i / 30)) for i in range(31)] + [(0.96 - 0.92 * i / 30, 0.5 + 0.27 * math.sin(math.pi * i / 30)) for i in range(31)],
            dh._cung(0.5, 0.5, 0.15), dh._cung(0.5, 0.5, 0.04)],
    "may_chu": [dh._hop(0.16, y, 0.84, y + 0.22) for y in (0.12, 0.39, 0.66)] + [[(0.26, y), (0.48, y)] for y in (0.23, 0.5, 0.77)] + [dh._cung(0.73, y, 0.025) for y in (0.23, 0.5, 0.77)],
}
dh.HINH.update(HINH_THEM)

TU_HINH = [
    ("khoa", "password, passwords, passkey, passkeys, encryption, encrypted, privacy, private, personal data, login, sign in, signed in, account, accounts"),
    ("canh_bao", "breach, hacked, hackers, attack, attackers, attacks, malware, ransomware, phishing, scam, scams, exploit, vulnerability, flaw, warning, warned, warns, risk, risks, stolen, harm, harmful, danger"),
    ("can_ly", "court, lawsuit, sued, sues, judge, ruling, regulator, regulators, regulation, law, laws, antitrust, settlement, fined, fine, ftc, european commission, commission, penalty"),
    ("chip", "chip, chips, gpu, gpus, processor, processors, semiconductor, semiconductors, silicon, nvidia, tsmc, memory"),
    ("robot", "robot, robots, humanoid, chatbot, chatbots, assistant, agent, agents, ai model, ai models, artificial intelligence, ai"),
    ("xe", "car, cars, vehicle, vehicles, robotaxi, robotaxis, self-driving, tesla, waymo, driver, drivers"),
    ("dien_thoai", "phone, phones, smartphone, smartphones, iphone, android, app, apps, mobile, tiktok, instagram, whatsapp, notifications, scrolling"),
    ("mat", "surveillance, camera, cameras, glasses, smart glasses, facial recognition, watch, tracking, screen time, attention"),
    ("may_chu", "data center, data centers, server, servers, infrastructure, hosting, database, storage"),
    ("dam_may", "cloud, upload, uploads, sync, backup, online service"),
    ("tien", "billion, million, revenue, funding, price, prices, cost, costs, pay, subscription, investors, valuation, money, dollars"),
    ("truong", "school, schools, student, students, teacher, teachers, children, kids, teenagers, minors"),
    ("nhom_nguoi", "users, people, customers, workers, employees, jobs, team"),
    ("kinh_lup", "search, researchers, research, study, investigation, found, discovered, search results"),
    ("bieu_do", "growth, increase, increased, grew, rose, fell, percent, faster, market"),
    ("dia_cau", "world, global, europe, european, countries, china, internet, web"),
    ("lich", "week, month, year, next year, january, february, deadline, date, days"),
    ("loi_noi", "said, says, told, statement, spokesperson, according, announced"),
    ("may_tinh", "computer, computers, software, windows, browser, laptop, desktop, code, developers, program"),
    ("khien", "safety, protect, protection, security, secure, update, patch, defense"),
    ("bat_tay", "partnership, partner, deal, agreement, acquisition, acquire, merger"),
]
_BANG = [(h, [re.compile(r"(?<!\w)" + re.escape(t.strip()) + r"(?!\w)", re.I) for t in ds.split(",")]) for h, ds in TU_HINH]


def chon_hinh(cau: str, da_dung: list[str] | tuple = ()) -> str:
    """Hình khớp câu theo từ khoá công nghệ; không có thì rơi về bảng chung. Tránh hình của hai cảnh gần nhất."""
    tot = []
    for uu, (h, bang) in enumerate(_BANG):
        vt = [m.start() for p in bang if (m := p.search(cau))]
        if vt:
            tot.append((-len(vt), uu // 6, min(vt), h))
    gan = list(da_dung)[-2:]
    for *_, h in sorted(tot):
        if h not in gan:
            return h
    return bien_tap.chon_hinh(cau, da_dung)


# ---------------------------------------------------------------- tiện ích vẽ
def _bgr(m):
    return tuple(int(c) for c in m[::-1])


def _tron(fr, x0, y0, x1, y1, r, mau, day=-1):
    """Hình chữ nhật bo góc."""
    x0, y0, x1, y1, r = int(x0), int(y0), int(x1), int(y1), int(r)
    if day < 0:
        cv2.rectangle(fr, (x0 + r, y0), (x1 - r, y1), mau, -1)
        cv2.rectangle(fr, (x0, y0 + r), (x1, y1 - r), mau, -1)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r), (x0 + r, y1 - r), (x1 - r, y1 - r)):
            cv2.circle(fr, (cx, cy), r, mau, -1, cv2.LINE_AA)
        return
    cv2.line(fr, (x0 + r, y0), (x1 - r, y0), mau, day, cv2.LINE_AA)
    cv2.line(fr, (x0 + r, y1), (x1 - r, y1), mau, day, cv2.LINE_AA)
    cv2.line(fr, (x0, y0 + r), (x0, y1 - r), mau, day, cv2.LINE_AA)
    cv2.line(fr, (x1, y0 + r), (x1, y1 - r), mau, day, cv2.LINE_AA)
    for cx, cy, g in ((x0 + r, y0 + r, 180), (x1 - r, y0 + r, 270), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90)):
        cv2.ellipse(fr, (cx, cy), (r, r), 0, g, g + 90, mau, day, cv2.LINE_AA)


class _CauGo(dh._Co):
    """Nền chung cho cảnh mang cả câu đọc: từng từ hiện theo giọng, nên không cần phụ đề ở dưới."""
    phu_de = False

    def _xep(self, x0, y0, w, h, pt_max, pt_min=40, giua_doc=True):
        self.doan = []
        for s in self.tg:
            f, ds, lh = dh.vua_khung(s["text"], self.font, w, h, pt_max, pt_min, 1.3)
            y = y0 + (max(0, (h - len(ds) * lh) // 2) if giua_doc else 0)
            tu = dh.thoi_gian_tu(s["text"], s["start"], s["end"])
            lops, i = [], 0
            for r, d in enumerate(ds):
                xx = x0
                for t in d.split():
                    lops.append((dh.lop_chu(t, f, self.nhan if re.search(r"\d", t) else self.chu), xx, y + r * lh, tu[i][1], dh._D.textlength(t, font=f), lh))
                    xx += dh._D.textlength(t + " ", font=f)
                    i += 1
            self.doan.append((s["start"], s["end"], lops))

    def _hien(self, t):
        i = 0
        while i < len(self.doan) - 1 and t >= (self.doan[i][1] + self.doan[i + 1][0]) / 2:
            i += 1
        return self.doan[i][2]


class CuaSo(_CauGo):
    """Cửa sổ ứng dụng tự vẽ: chat (bong bóng), ma (dòng lệnh), web (trình duyệt có ổ khoá)."""

    def chuan_bi(self):
        b, doc = self.b, self.khung == "short"
        self.kieu = self.spec.get("kieu", "chat")
        w, h = (b["maxw"], 900) if doc else (1460, 640)
        self.o = (b["cx"] - w // 2, b["cy"] - h // 2 + (40 if doc else 30), b["cx"] + w // 2, b["cy"] + h // 2 + (40 if doc else 30))
        x0, y0, x1, y1 = self.o
        le = 70
        tren = 110 + (120 if self.kieu == "chat" else 40)
        self._xep(x0 + le + (28 if self.kieu == "chat" else 0), y0 + tren + 20, w - 2 * le - 56, h - tren - 90, 76 if doc else 70)
        self.nen_o = tuple(int(c * 0.55 + 14) for c in self.toi[::-1])
        self.thanh = tuple(int(c * 0.8 + 34) for c in self.toi[::-1])
        self.bong = tuple(int(c * 0.9 + 46) for c in self.toi[::-1])

    def su_kien(self):
        return [(self.t0 + 0.05, "luot")]

    def ve(self, fr, lt, ra):
        x0, y0, x1, y1 = self.o
        p = dh.ra_nhanh((lt + 0.1) / 0.45)
        dy = int((1 - p) * 120 - (1 - ra) * 120)
        if p * ra < 0.05:
            return
        _tron(fr, x0 + 14, y0 + dy + 20, x1 + 14, y1 + dy + 20, 34, tuple(int(c * 0.4) for c in self.nen_o))
        _tron(fr, x0, y0 + dy, x1, y1 + dy, 34, self.nen_o)
        _tron(fr, x0, y0 + dy, x1, y0 + dy + 84, 34, self.thanh)
        cv2.rectangle(fr, (int(x0), int(y0 + dy + 50)), (int(x1), int(y0 + dy + 84)), self.thanh, -1)
        for i, m in enumerate(((95, 95, 250), (70, 190, 250), (110, 200, 110))):
            cv2.circle(fr, (int(x0 + 48 + i * 42), int(y0 + dy + 42)), 13, m, -1, cv2.LINE_AA)
        t = self.t0 + lt
        tu = self._hien(t)
        if self.kieu == "web":
            _tron(fr, x0 + 200, y0 + dy + 20, x1 - 40, y0 + dy + 64, 22, self.nen_o)
            kx, ky = int(x0 + 232), int(y0 + dy + 43)
            cv2.rectangle(fr, (kx - 8, ky - 2), (kx + 8, ky + 11), self.nhan[::-1], -1, cv2.LINE_AA)
            cv2.ellipse(fr, (kx, ky - 3), (6, 8), 0, 180, 360, self.nhan[::-1], 3, cv2.LINE_AA)
            cv2.line(fr, (kx + 30, ky + 2), (int(kx + 30 + 320 * dh.vao_ra(lt / 0.8)), ky + 2), self.bong, 10, cv2.LINE_AA)
        elif self.kieu == "chat":
            # bong bóng người hỏi (vạch mờ), rồi bong bóng trả lời chứa câu đọc
            w = int((x1 - x0) * 0.36)
            _tron(fr, x1 - 50 - w, y0 + dy + 112, x1 - 50, y0 + dy + 178, 30, _bgr([int(c * 0.75) for c in self.nhan]))
            cv2.line(fr, (int(x1 - 20 - w), int(y0 + dy + 145)), (int(x1 - 20 - w + (w - 70) * dh.vao_ra(lt / 0.5)), int(y0 + dy + 145)), self.toi[::-1], 10, cv2.LINE_AA)
            _tron(fr, x0 + 50, y0 + dy + 206, x1 - 90, y1 + dy - 50, 34, self.bong)
        else:
            cv2.rectangle(fr, (int(x0 + 34), int(y0 + dy + 118)), (int(x0 + 42), int(y1 + dy - 44)), self.nhan[::-1], -1)
        cuoi = None
        for lop, x, y, tw, rong, lh in tu:
            q = dh.kep((t - tw + 0.08) / 0.1)
            if q > 0:
                dh.dat(fr, lop, x, y + dy, q * ra * p)
                cuoi = (x + rong, y + dy, lh)
        if cuoi and int(lt * 2.4) % 2 == 0 and ra > 0.9:
            cv2.rectangle(fr, (int(cuoi[0] + 12), int(cuoi[1] + cuoi[2] * 0.12)), (int(cuoi[0] + 20), int(cuoi[1] + cuoi[2] * 0.8)), self.nhan[::-1], -1)


class TacDong(_CauGo):
    """Câu trả lời "tin này ảnh hưởng gì đến bạn": nhãn cố định của kênh, vạch màu dọc, câu lớn."""

    def chuan_bi(self):
        b, doc = self.b, self.khung == "short"
        self.chip = dh._chip(self.spec.get("nhan", "WHAT IT MEANS FOR YOU"), self.font, 46 if doc else 42, self.nhan, self.toi)
        self.x0 = b["cx"] - b["maxw"] // 2
        self.y0 = b["cy"] - (130 if doc else 220)          # bản dọc: chừa chỗ cho tiêu đề cố định phía trên
        self.h = 620 if doc else 480
        self.hinh = dh.HinhNet(self.spec.get("hinh", "nhom_nguoi"), 230 if doc else 340, (236, 241, 250), self.nhan)
        self.hxy = (b["cx"] + b["maxw"] // 2 - (130 if doc else 180), self.y0 - (150 if doc else 0) + (0 if doc else self.h // 2 + 40))
        self._xep(self.x0 + 54, self.y0 + 20, b["maxw"] - 54 - (0 if doc else 430), self.h, 88 if doc else 78, giua_doc=False)

    def su_kien(self):
        return [(self.t0 + 0.05, "bat")]

    def ve(self, fr, lt, ra):
        p = dh.ra_nhanh((lt + 0.12) / 0.45)
        dy = int(-(1 - ra) * 90)
        self.chip.ve(fr, ra * p, dx=int(self.x0 - (1 - p) * 260), dy=int(self.y0 - self.chip.h - 40 + dy))
        t = self.t0 + lt
        tu = self._hien(t)
        day = max(y + lh for _, _, y, _, _, lh in tu)
        cao = int((day - self.y0 - 10) * dh.vao_ra(lt / 0.6) * ra)
        if cao > 4:
            cv2.rectangle(fr, (int(self.x0), int(self.y0 + 14 + dy)), (int(self.x0 + 12), int(self.y0 + 14 + dy + cao)), self.nhan[::-1], -1)
        for lop, x, y, tw, _, _ in tu:
            q = dh.ra_nhanh((t - tw + 0.1) / 0.3)
            if q > 0.02:
                dh.dat(fr, lop, x, y + (1 - q) * 30 + dy, q * ra)
        self.hinh.ve(fr, self.hxy[0], self.hxy[1] + dy, lt - 0.1, ra)


class SoSanh(dh._Co):
    """Hai cột lớn lên theo tỉ lệ thật của hai số trong câu."""

    def chuan_bi(self):
        b, doc = self.b, self.khung == "short"
        self.cot = [(str(n), str(chu), float(v)) for n, chu, v in self.spec["cot"]][:2]
        self.cao = 520 if doc else 400
        self.rong = 250 if doc else 300
        self.day = b["cy"] + (330 if doc else 250)
        kc = 420 if doc else 560
        self.x = [b["cx"] - kc // 2, b["cx"] + kc // 2]
        mx = max(v for *_, v in self.cot) or 1
        self.ty = [max(v / mx, 0.03) for *_, v in self.cot]
        self.l_so = [dh.lop_chu(c[1], dh.vua_khung(c[1], self.font, 400, 110, 92, 44)[0], self.nhan if i else self.chu) for i, c in enumerate(self.cot)]
        self.l_ten = [dh.lop_chu(c[0], dh._f(self.font, 44), (200, 212, 230)) for c in self.cot]
        self.mo = tuple(int(c * 0.6 + 62) for c in self.toi[::-1])

    def su_kien(self):
        return [(self.t0 + 0.15, "luot"), (self.t0 + 0.6, "dem")]

    def ve(self, fr, lt, ra):
        dy = -(1 - ra) * 100
        for i, (x, ty) in enumerate(zip(self.x, self.ty)):
            p = dh.ra_nhanh((lt - 0.1 - i * 0.45) / 0.8)
            h = int(self.cao * ty * p * ra)
            y1 = int(self.day + dy)
            if h > 44:
                _tron(fr, x - self.rong // 2, y1 - h, x + self.rong // 2, y1, 20, self.nhan[::-1] if i else self.mo)
            elif h > 2:
                cv2.rectangle(fr, (int(x - self.rong // 2), y1 - h), (int(x + self.rong // 2), y1), self.nhan[::-1] if i else self.mo, -1)
            dh.dat(fr, self.l_so[i], x - self.l_so[i].w / 2 + 10, y1 - h - 130, min(1, p * 1.5) * ra)
            dh.dat(fr, self.l_ten[i], x - self.l_ten[i].w / 2 + 10, y1 + 18, min(1, p * 1.5) * ra)
        cv2.line(fr, (int(self.x[0] - self.rong), int(self.day + dy + 3)), (int(self.x[1] + self.rong), int(self.day + dy + 3)), (205, 190, 175), 4, cv2.LINE_AA)


class Chip(dh._Co):
    """Con chip lớn, xung sáng chạy ra theo các đường mạch."""

    def chuan_bi(self):
        b, doc = self.b, self.khung == "short"
        self.r = 170 if doc else 150
        R = 470 if doc else 620
        RY = 560 if doc else 360
        rd = random.Random(7)
        self.duong = []
        for k in range(28):
            canh, v = k % 4, (k // 4 - 3) * 0.28
            if canh in (0, 2):
                s = 1 if canh == 0 else -1
                x0, y0 = b["cx"] + s * self.r, b["cy"] + v * self.r
                xm = b["cx"] + s * (self.r + rd.uniform(50, 170))
                y1 = b["cy"] + v * self.r * rd.uniform(2.2, 4.2) * RY / 560
                self.duong.append([(x0, y0), (xm, y0), (xm + s * abs(y1 - y0) * 0.6, y1), (b["cx"] + s * R, y1)])
            else:
                s = 1 if canh == 1 else -1
                x0, y0 = b["cx"] + v * self.r, b["cy"] + s * self.r
                ym = b["cy"] + s * (self.r + rd.uniform(30, 110))
                x1 = b["cx"] + v * self.r * rd.uniform(1.8, 3.6)
                self.duong.append([(x0, y0), (x0, ym), (x1, ym + s * abs(x1 - x0) * 0.6), (x1, b["cy"] + s * RY)])
        self.pha = [rd.random() for _ in self.duong]
        self.mo = tuple(int(c * 0.6 + 58) for c in self.toi[::-1])

    def su_kien(self):
        return [(self.t0 + 0.1, "net")]

    @staticmethod
    def _diem(d, u):
        L = [math.dist(a, b) for a, b in zip(d, d[1:])]
        s = u * sum(L)
        for a, b, l in zip(d, d[1:], L):
            if s <= l:
                k = s / max(l, 1e-6)
                return a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k
            s -= l
        return d[-1]

    def ve(self, fr, lt, ra):
        b = self.b
        p = dh.vao_ra(lt / 0.9) * ra
        for d, ph in zip(self.duong, self.pha):
            n = [self._diem(d, p * i / 18) for i in range(19)]
            cv2.polylines(fr, [(dh.np.float32(n) * 16).astype("int32")], False, self.mo, 5, cv2.LINE_AA, 4)
            if p > 0.98:
                u = (lt * 0.55 + ph) % 1.0
                x, y = self._diem(d, u)
                cv2.circle(fr, (int(x), int(y)), 9, self.nhan[::-1], -1, cv2.LINE_AA)
        k = dh.bat(dh.kep((lt + 0.1) / 0.4)) * (0.6 + 0.4 * ra)
        r = int(self.r * k)
        if r > 40:
            _tron(fr, b["cx"] - r, b["cy"] - r, b["cx"] + r, b["cy"] + r, 26, tuple(int(c * 0.5 + 24) for c in self.toi[::-1]))
            _tron(fr, b["cx"] - r, b["cy"] - r, b["cx"] + r, b["cy"] + r, 26, self.nhan[::-1], 7)
            q = int(r * (0.46 + 0.05 * math.sin(lt * 4)))
            _tron(fr, b["cx"] - q, b["cy"] - q, b["cx"] + q, b["cy"] + q, 14, self.nhan[::-1])


class Mang(dh._Co):
    """Mạng các máy; `canh_bao`: một nút đổi đỏ rồi lan theo đường nối."""

    def chuan_bi(self):
        b, doc = self.b, self.khung == "short"
        rd = random.Random(str(self.spec.get("hat", 3)))
        W, H = (b["maxw"], 1000) if doc else (b["maxw"], 660)
        cot, hang = (4, 5) if doc else (7, 4)
        self.nut = [(b["cx"] - W / 2 + W * (i + 0.5) / cot + rd.uniform(-34, 34), b["cy"] - H / 2 + H * (j + 0.5) / hang + rd.uniform(-30, 30)) for j in range(hang) for i in range(cot)]
        self.noi = []
        for i, a in enumerate(self.nut):
            gan = sorted(range(len(self.nut)), key=lambda j: math.dist(a, self.nut[j]))[1:4]
            self.noi += [(min(i, j), max(i, j)) for j in gan]
        self.noi = sorted(set(self.noi))
        goc = len(self.nut) // 2
        self.xa = {goc: 0}
        hd = [goc]
        while hd:
            i = hd.pop(0)
            for a, c in self.noi:
                j = c if a == i else a if c == i else None
                if j is not None and j not in self.xa:
                    self.xa[j] = self.xa[i] + 1
                    hd.append(j)
        self.do = (70, 70, 240)
        self.mo = tuple(int(c * 0.6 + 66) for c in self.toi[::-1])

    def su_kien(self):
        return [(self.t0 + 0.1, "net")] + ([(self.t0 + 0.9, "dap")] if self.spec.get("canh_bao") else [])

    def ve(self, fr, lt, ra):
        p = dh.vao_ra(lt / 0.8) * ra
        cb = self.spec.get("canh_bao")
        lan = (lt - 0.8) / 0.75

        def hong(i):
            return cb and self.xa.get(i, 99) <= min(lan, 3) and lan >= 0
        for a, c in self.noi:
            x0, y0 = self.nut[a]
            x1, y1 = self.nut[c]
            d = hong(a) and hong(c)
            cv2.line(fr, (int(x0), int(y0)), (int(x0 + (x1 - x0) * p), int(y0 + (y1 - y0) * p)), self.do if d else self.mo, 6 if d else 4, cv2.LINE_AA)
            if not d and p > 0.98:
                u = (lt * 0.5 + (a * 7 % 10) / 10) % 1
                cv2.circle(fr, (int(x0 + (x1 - x0) * u), int(y0 + (y1 - y0) * u)), 6, (235, 235, 235), -1, cv2.LINE_AA)
        for i, (x, y) in enumerate(self.nut):
            q = dh.bat(dh.kep((lt - i * 0.02) / 0.4)) * ra
            r = int(30 * max(q, 0))
            if r < 3:
                continue
            h = hong(i)
            if h:
                cv2.circle(fr, (int(x), int(y)), int(r + 12 + 7 * math.sin(lt * 6 + i)), self.do, 3, cv2.LINE_AA)
            cv2.circle(fr, (int(x), int(y)), r, self.do if h else self.nhan[::-1], -1, cv2.LINE_AA)
            cv2.circle(fr, (int(x), int(y)), max(r - 12, 1), (255, 255, 255) if h else self.toi[::-1], -1, cv2.LINE_AA)


dh.LOP_CANH.update({"cua_so": CuaSo, "tac_dong": TacDong, "so_sanh": SoSanh, "chip": Chip, "mang": Mang})

# ---------------------------------------------------------------- chọn cảnh cho từng câu
_V = r"(?P<{0}d>[$€£]?)(?P<{0}>\d[\d,]*(?:\.\d+)?)\s*(?P<{0}u>%|percent|billion|million|thousand|trillion|hours|minutes|seconds|years|days|months|times)?"
_TU_DEN = re.compile(r"\bfrom\s+(?:about |around |roughly |nearly )?" + _V.format("a") + r"\s+(?:to|up to|down to)\s+(?:about |around |roughly |nearly |over |more than )?" + _V.format("b"), re.I)
_SO_VOI = re.compile(_V.format("b") + r"[^.;]{0,50}?,?\s+(?:up|down|compared (?:to|with))\s+(?:from\s+)?(?:about |around |roughly |nearly )?" + _V.format("a"), re.I)
_BAC = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12}


def tim_so_sanh(cau: str) -> list[list] | None:
    """Câu có hai số cùng đơn vị kiểu "from X to Y", "Y, up from X" -> [["Before","X",x],["Now","Y",y]]; năm thì bỏ."""
    m = _TU_DEN.search(cau) or _SO_VOI.search(cau)
    if not m:
        return None
    ua, ub = (m["au"] or "").lower(), (m["bu"] or "").lower()
    da, db = m["ad"], m["bd"]
    if not ua and ub and (ub in _BAC or ub in ("%", "percent")):
        ua = ub
    loai = lambda u: "%" if u in ("%", "percent") else "to" if u in _BAC else u  # noqa: E731
    if loai(ua) != loai(ub) or (da or db) and (da or db) != (db or da):
        return None
    a, b = (float(m[x].replace(",", "")) * _BAC.get(u, 1) for x, u in (("a", ua), ("b", ub)))
    if not ua and not da and (1900 < a < 2100 or 1900 < b < 2100) or a == b or min(a, b) <= 0 or max(a, b) / min(a, b) > 60:
        return None
    d = da or db
    chu = lambda s, u: f"{d}{s}" + ("%" if u in ("%", "percent") else f" {u}" if u else "")  # noqa: E731
    return [["Before", chu(m["a"], ua), a], ["Now", chu(m["b"], ub), b]]


_CHAT = re.compile(r"\b(chatbots?|chatgpt|gemini|claude|copilot|assistant|prompts?|ask(s|ed|ing)?|answers?|conversation|voice mode|messages?|chats?|language models?)\b", re.I)
_MA = re.compile(r"\b(code|coding|developers?|programm\w+|open.source|software|api|algorithm|script|model weights)\b", re.I)
_WEB = re.compile(r"\b(search( results| engine)?|browsers?|websites?|web ?pages?|online|signed in|log(ged)? (in|out)|internet|accounts?|settings)\b", re.I)
_CHIP = re.compile(r"\b(chips?|gpus?|processors?|semiconductors?|silicon|data ?centers?|computing power)\b", re.I)
_TANCONG = re.compile(r"\b(hack(ed|ers?|ing)?|breach(ed|es)?|malware|ransomware|attack(s|ed|ers?)?|spyware|botnet|phishing|infect(ed|s)?|compromised|stolen|intrusion)\b", re.I)
_MANG = re.compile(r"\b(networks?|servers?|systems?|connected|devices|computers)\b", re.I)


def canh_cho_cau(cau: str, gan: list[str], da_hinh: list[str], *, tac_dong: bool = False) -> dict:
    """Cảnh đồ hoạ khớp câu. `gan`: loại của các cảnh vừa rồi (để không lặp liền nhau)."""
    n = len(cau.split())

    def moi(loai, k=2):
        return loai not in gan[-k:]
    ss = tim_so_sanh(cau)
    if ss and moi("so_sanh", 1):
        return {"loai": "so_sanh", "cot": ss}
    if tac_dong and moi("tac_dong", 1) and n <= 30:
        h = chon_hinh(cau, da_hinh)
        return {"loai": "tac_dong", "hinh": h}
    s = bien_tap.tim_so_en(cau)
    if s and moi("so_lieu", 1):
        return {"loai": "so_lieu", "so": s[0], "nhan": s[1]}
    if _TANCONG.search(cau) and moi("mang", 4):
        return {"loai": "mang", "canh_bao": True, "hat": n}
    if _CHIP.search(cau) and moi("chip", 5):
        return {"loai": "chip"}
    if n <= 32 and moi("cua_so", 2):
        for kieu, mau in (("chat", _CHAT), ("ma", _MA), ("web", _WEB)):
            if mau.search(cau):
                return {"loai": "cua_so", "kieu": kieu}
    if _MANG.search(cau) and moi("mang", 5):
        return {"loai": "mang", "canh_bao": False, "hat": n}
    return {"loai": "cau_lon", "hinh": chon_hinh(cau, da_hinh)}
