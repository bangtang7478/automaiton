"""Tự kiểm video sau khi dựng: khung đen, đoạn hình đứng quá lâu, âm thanh câm/vỡ, độ lớn, thời lượng."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path


def kiem_video(mp4: str | Path, *, toi_thieu: float = 0, toi_da: float = 0, dung_hinh_toi_da: float = 4.0) -> dict:
    """Trả về {"loi": [...nghiêm trọng], "canh_bao": [...], "thoi_luong", "lufs", "dinh_db"}."""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(mp4)], capture_output=True, text=True)
    if r.returncode != 0:
        return {"loi": ["không đọc được file video"], "canh_bao": [], "thoi_luong": 0, "lufs": None, "dinh_db": None}
    dai = float(json.loads(r.stdout)["format"]["duration"])
    e = subprocess.run(["ffmpeg", "-v", "info", "-nostats", "-i", str(mp4), "-vf",
                        f"fps=10,scale=270:-2,blackdetect=d=0.5:pix_th=0.06,freezedetect=n=0.0004:d={dung_hinh_toi_da}",
                        "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
    loi, cb = [], []
    for m in re.finditer(r"black_start:([\d.]+) black_end:([\d.]+)", e):
        loi.append(f"khung đen {float(m[1]):.1f}-{float(m[2]):.1f}s")
    for m in re.finditer(r"freeze_start: ([\d.]+)", e):
        cb.append(f"hình đứng yên > {dung_hinh_toi_da:g}s từ {float(m[1]):.1f}s")
    i = re.findall(r"I:\s+(-?[\d.]+|-inf|nan) LUFS", e)
    p = re.findall(r"Peak:\s+(-?[\d.]+|-inf) dBFS", e)
    lufs = float(i[-1]) if i and i[-1] not in ("-inf", "nan") else None
    dinh = float(p[-1]) if p and p[-1] != "-inf" else None
    if lufs is None or lufs < -40:
        loi.append("không có tiếng")
    elif not -19 <= lufs <= -11:
        cb.append(f"độ lớn {lufs:.1f} LUFS lệch mức -14")
    if dinh is not None and dinh > -0.1:
        cb.append(f"đỉnh âm {dinh:.1f} dB có thể vỡ tiếng")
    if toi_thieu and dai < toi_thieu:
        cb.append(f"dài {dai:.1f}s, ngắn hơn {toi_thieu:g}s")
    if toi_da and dai > toi_da:
        cb.append(f"dài {dai:.1f}s, quá {toi_da:g}s")
    return {"loi": loi, "canh_bao": cb, "thoi_luong": round(dai, 2), "lufs": lufs, "dinh_db": dinh}
