"""Nhạc nền và hiệu ứng tự tổng hợp bằng numpy (không dùng mẫu có bản quyền)."""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

SR = 44100
BPM = 100


def _bao(n: int, vao: float, ra: float) -> np.ndarray:
    e = np.ones(n, np.float32)
    a, b = min(n, int(vao * SR)), min(n, int(ra * SR))
    if a:
        e[:a] = np.linspace(0, 1, a)
    if b:
        e[-b:] *= np.linspace(1, 0, b)
    return e


def _loc(x: np.ndarray, thap: float, cao: float) -> np.ndarray:
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X = np.fft.rfft(x)
    X *= 1 / (1 + (f / cao) ** 4) * (1 - 1 / (1 + (f / max(thap, 1)) ** 4))
    return np.fft.irfft(X, len(x)).astype(np.float32)


def vong_nhac(goc: float = 98.0) -> np.ndarray:
    """Vòng 8 ô nhịp: nền hợp âm, trầm nhịp đều, nốt gảy thưa. Nối vòng không hở."""
    beat = 60 / BPM
    n = int(round(beat * 32 * SR))
    ra = np.zeros((n, 2), np.float32)
    g = np.random.default_rng(3)

    def cong(i0, x, trai=1.0, phai=1.0):
        idx = (np.arange(len(x)) + int(i0 * SR)) % n
        np.add.at(ra[:, 0], idx, x * trai)
        np.add.at(ra[:, 1], idx, x * phai)
    # bậc so với gốc (nửa cung): vi - IV - I - V của giọng trưởng tương đối
    for k, (tram, hop) in enumerate([(0, (0, 3, 7, 10)), (-4, (0, 4, 7, 11)), (3, (0, 4, 7, 14)), (-2, (0, 4, 7, 9))]):
        t0 = k * 8 * beat
        m = int((8 * beat + 0.8) * SR)
        t = np.arange(m) / SR
        for j, h in enumerate(hop):
            f = goc * 2 * 2 ** ((tram + h) / 12)
            x = sum(np.sin(2 * np.pi * f * q * d * t + j) / q ** 2 for q in (1, 2, 3) for d in (0.998, 1.002))
            cong(t0, (x * _bao(m, 0.8, 0.9) * 0.035).astype(np.float32), 1 - 0.22 * (j % 2), 0.78 + 0.22 * (j % 2))
        for b in range(16):                           # trầm móc đơn
            m2 = int(beat * 0.46 * SR)
            t2 = np.arange(m2) / SR
            f = goc * 2 ** (tram / 12)
            cong(t0 + b * beat / 2, (np.sin(2 * np.pi * f * t2) * np.exp(-t2 * 7) * (0.16 if b % 4 == 0 else 0.085)).astype(np.float32))
        for b in (1.5, 3, 4.5, 6, 7):
            m3 = int(1.4 * SR)
            t3 = np.arange(m3) / SR
            f = goc * 4 * 2 ** ((tram + hop[int(g.integers(4))]) / 12)
            x = (np.sin(2 * np.pi * f * t3) + 0.3 * np.sin(4 * np.pi * f * t3)) * np.exp(-t3 * 4.2) * 0.06
            cong(t0 + b * beat, x.astype(np.float32), 0.5 + 0.5 * g.random(), 0.5 + 0.5 * g.random())
    return ra / (np.abs(ra).max() + 1e-6) * 0.5


def hieu_ung(loai: str) -> np.ndarray:
    g = np.random.default_rng(11)
    if loai == "luot":
        n = int(0.42 * SR)
        t = np.linspace(0, 1, n)
        x = _loc(g.standard_normal(n), 350, 2600) * np.sin(np.pi * t) ** 2.2
        return x / np.abs(x).max() * 0.16
    if loai == "net":
        n = int(0.7 * SR)
        t = np.linspace(0, 1, n)
        x = _loc(g.standard_normal(n), 1800, 6500) * np.sin(np.pi * t) ** 1.2 * (0.6 + 0.4 * np.sin(2 * np.pi * 13 * t))
        return x / np.abs(x).max() * 0.045
    if loai == "bat":
        t = np.arange(int(0.2 * SR)) / SR
        return (np.sin(2 * np.pi * (520 * t + 900 * t ** 2)) * np.exp(-t * 26) * 0.2).astype(np.float32)
    if loai == "dem":
        n = int(0.95 * SR)
        x = np.zeros(n, np.float32)
        k = np.arange(int(0.012 * SR)) / SR
        hat = np.sin(2 * np.pi * 2100 * k) * np.exp(-k * 420)
        for i in range(17):
            p = int(n * (1 - (1 - i / 17) ** 0.5))
            x[p:p + len(hat)] += hat[:max(0, n - p)] * 0.09
        return x
    t = np.arange(int(0.55 * SR)) / SR                # "dap": tiếng đập trầm
    return (np.sin(2 * np.pi * (46 * t + 9 * (1 - np.exp(-t * 18)))) * np.exp(-t * 8) * 0.5).astype(np.float32)


def tao_nen(tong: float, su_kien: list[tuple[float, str]], out_wav: str | Path, *, goc: float = 98.0,
            nhac: bool = True, db_nhac: float = -8.0, sfx: bool = True) -> Path:
    """Ghi wav stereo gồm nhạc nền (lặp, mở/tắt dần) và hiệu ứng đúng thời điểm."""
    n = int(tong * SR)
    ra = np.zeros((n, 2), np.float32)
    if nhac:
        v = vong_nhac(goc) * 10 ** (db_nhac / 20)
        for i in range(0, n, len(v)):
            ra[i:i + len(v)] += v[:n - i]
        ra *= _bao(n, 0.4, min(1.6, tong / 3))[:, None]
    if sfx:
        kho = {}
        for t, loai in su_kien:
            x = kho.setdefault(loai, hieu_ung(loai))
            i = max(0, int(t * SR))
            if i < n:
                ra[i:i + len(x)] += x[:n - i, None]
    out_wav = Path(out_wav)
    with wave.open(str(out_wav), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(ra, -1, 1) * 32767).astype("<i2").tobytes())
    return out_wav
