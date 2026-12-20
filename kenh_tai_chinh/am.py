"""Hiệu ứng và nhạc nền tự tổng hợp (không dùng mẫu có bản quyền), trộn với giọng đọc."""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

from kenh_chung import am_thanh as A

SR = A.SR


def _t(d):
    return np.arange(int(d * SR)) / SR


def _chuong(f, d, tat, hai=((1, 1), (2.76, .5), (5.4, .25))):
    t = _t(d)
    return sum(k * np.sin(2 * np.pi * f * h * t) * np.exp(-t * tat * h ** .5) for h, k in hai) * np.minimum(1, t / .002)


def hieu_ung(ten: str) -> np.ndarray:
    g = np.random.default_rng(abs(sum(map(ord, ten))))
    if ten == "tien":          # giấy bạc sột soạt
        t = _t(.16); x = A._loc(g.standard_normal(len(t)), 1800, 9000) * np.exp(-t * 26) * (1 + .7 * np.sin(2 * np.pi * 38 * t)); return x / np.abs(x).max() * .30
    if ten == "thu_ngan":      # máy tính tiền: tách + chuông
        x = np.zeros(int(.6 * SR)); t = _t(.03); x[:len(t)] += g.standard_normal(len(t)) * np.exp(-t * 180) * .35
        y = _chuong(1568, .55, 9) * .16 + _chuong(2093, .55, 9) * .12; i = int(.04 * SR); x[i:i + len(y)] += y[:len(x) - i]; return x
    if ten == "xu":
        return _chuong(2350, .35, 15, ((1, 1), (1.5, .6), (2.9, .35))) * .20
    if ten == "chuong":
        return _chuong(1046, .9, 5, ((1, 1), (2, .35), (1.5, .4))) * .22
    if ten == "xiu":           # tụt hơi: hai nốt trượt xuống
        t = _t(.55); f = 330 * 2 ** (-t * 1.5); p = 2 * np.pi * np.cumsum(f) / SR; return (np.sin(p) + .4 * np.sin(2 * p) + .2 * np.sin(3 * p)) * np.sin(np.pi * t / .55) ** .6 * .18
    if ten.startswith("not"):  # thang âm đi lên cho biểu đồ
        return _chuong(523.25 * 2 ** ([0, 2, 4, 7, 12][int(ten[3:])] / 12), .5, 8, ((1, 1), (2, .3), (3, .12))) * .26
    return A.hieu_ung(ten)


def tron(giong_wav, su_kien, tong: float, ra: str | Path, *, db_nhac=-9.0, lufs=-14.0) -> Path:
    """Giọng + nhạc (tự hạ khi có giọng) + hiệu ứng, chuẩn hoá độ to."""
    n = int(tong * SR)
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", str(giong_wav), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"], capture_output=True, check=True)
    v = np.zeros(n, np.float32); q = np.frombuffer(p.stdout, np.float32)[:n]; v[:len(q)] = q
    h = int(.05 * SR); bao = np.sqrt(np.convolve(v ** 2, np.ones(h) / h, "same")); ha = 1 - .5 * np.clip(bao / .05, 0, 1); ha = np.convolve(ha, np.ones(h * 3) / (h * 3), "same")
    m = A.vong_nhac(110.0); m = np.tile(m, (n // len(m) + 1, 1))[:n] * 10 ** (db_nhac / 20) * A._bao(n, .05, .7)[:, None] * ha[:, None]
    fx = np.zeros(n)
    for t, ten, to in su_kien:
        x = hieu_ung(ten) * to; i = max(0, int(t * SR)); x = x[:max(0, n - i)]; fx[i:i + len(x)] += x
    tong_am = m + (v * 1.25 + fx * .8)[:, None]
    ra = Path(ra)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "f32le", "-ac", "2", "-ar", str(SR), "-i", "-", "-af", f"loudnorm=I={lufs}:TP=-1.5:LRA=9", "-ar", "48000", str(ra)], input=tong_am.astype("<f4").tobytes(), check=True)
    return ra
