"""Dựng video: mỗi ảnh -> 1 clip Ken Burns (cache), ghép concat -c copy, mux audio."""
from __future__ import annotations

import hashlib
import logging
import math
import os
import random
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .cau_hinh import duong_dan

logger = logging.getLogger(__name__)

TIMESCALE = 15360     # cố định cho mọi clip để concat copy không lệch
FADE_GIAY = 0.6
ZOOM_TOI_DA = 0.08    # 1.00 -> 1.08
HIEU_UNG = ("zoom_vao", "zoom_ra", "lia_phai", "lia_trai")


def _chay(lenh: list[str]) -> None:
    r = subprocess.run(lenh, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"{lenh[0]} lỗi (mã {r.returncode}): {r.stderr[-1000:]}")


def _sha_anh(anh: Path) -> str:
    h = hashlib.sha1()
    with open(anh, "rb") as f:
        for khoi in iter(lambda: f.read(1 << 20), b""):
            h.update(khoi)
    return h.hexdigest()


def _bo_loc(hieu_ung: str, n: int, rong: int, cao: int, fps: int, giay: float) -> str:
    """Chuỗi -vf: upscale 2x rồi zoompan (mượt, không rung), fade vào/ra từ đen."""
    r2, c2 = rong * 2, cao * 2
    d = max(n - 1, 1)
    z_max = 1 + ZOOM_TOI_DA
    giua_y = "ih/2-(ih/zoom/2)"
    giua_x = "iw/2-(iw/zoom/2)"
    if hieu_ung == "zoom_vao":
        zp = f"z='1+{ZOOM_TOI_DA}*on/{d}':x='{giua_x}':y='{giua_y}'"
    elif hieu_ung == "zoom_ra":
        zp = f"z='{z_max}-{ZOOM_TOI_DA}*on/{d}':x='{giua_x}':y='{giua_y}'"
    elif hieu_ung == "lia_phai":
        zp = f"z={z_max}:x='(iw-iw/zoom)*on/{d}':y='{giua_y}'"
    else:  # lia_trai
        zp = f"z={z_max}:x='(iw-iw/zoom)*(1-on/{d})':y='{giua_y}'"
    return (f"scale={r2}:{c2}:force_original_aspect_ratio=increase:flags=bicubic,"
            f"crop={r2}:{c2},setsar=1,"
            f"zoompan={zp}:d={n}:s={rong}x{cao}:fps={fps},"
            f"fade=t=in:st=0:d={FADE_GIAY},fade=t=out:st={max(giay - FADE_GIAY, 0):.3f}:d={FADE_GIAY},"
            f"format=yuv420p")


def _tao_clip(anh: Path, dich: Path, hieu_ung: str, v: dict, giay: float) -> Path:
    rong, cao, fps = int(v.get("rong", 1920)), int(v.get("cao", 1080)), int(v.get("fps", 30))
    n = int(round(giay * fps))
    tam = dich.with_name(dich.stem + ".part.mp4")
    _chay(["ffmpeg", "-y", "-v", "error", "-i", str(anh),
           "-vf", _bo_loc(hieu_ung, n, rong, cao, fps, giay),
           "-frames:v", str(n), "-an",
           "-c:v", "libx264", "-preset", str(v.get("preset", "veryfast")), "-crf", str(v.get("crf", 23)),
           "-pix_fmt", "yuv420p", "-r", str(fps), "-g", str(fps * 2), "-threads", "2",
           "-video_track_timescale", str(TIMESCALE), "-movflags", "+faststart", str(tam)])
    tam.replace(dich)
    return dich


def _xep_clip(so_anh: int, so_clip: int) -> list[int]:
    """Chỉ số ảnh cho từng vị trí; lặp vòng, xáo mỗi vòng, không 2 clip giống nhau liền nhau."""
    kq: list[int] = []
    while len(kq) < so_clip:
        vong = list(range(so_anh))
        random.shuffle(vong)
        if kq and so_anh > 1 and vong[0] == kq[-1]:
            vong[0], vong[-1] = vong[-1], vong[0]
        kq.extend(vong)
    return kq[:so_clip]


def _chon_nhac(cfg: dict) -> Path | None:
    thu_muc = cfg.get("video", {}).get("nhac_nen_thu_muc")
    if not thu_muc:
        return None
    d = duong_dan(cfg, thu_muc)
    if not d.is_dir():
        return None
    ds = [p for p in d.iterdir() if p.suffix.lower() in (".mp3", ".m4a")]
    return random.choice(ds) if ds else None


def dung_video(audio: Path, anh: list[Path], ra: Path, cfg, thoi_luong: float) -> Path:
    """Dựng video 1920x1080 dài ~thoi_luong giây từ audio + danh sách ảnh."""
    v = cfg.get("video", {})
    giay = float(cfg.get("anh", {}).get("giay_moi_anh", 12))
    anh = list(dict.fromkeys(Path(a) for a in anh))  # bỏ trùng, giữ thứ tự
    if not anh:
        raise ValueError("Không có ảnh để dựng video")
    ra = Path(ra)
    ra.parent.mkdir(parents=True, exist_ok=True)

    cache = duong_dan(cfg, Path(cfg.get("chung", {}).get("thu_muc_du_lieu", "du_lieu")) / "clip_cache")
    cache.mkdir(parents=True, exist_ok=True)
    tham_so = (f"{v.get('rong', 1920)}x{v.get('cao', 1080)}_{v.get('fps', 30)}_{giay}_"
               f"{v.get('crf', 23)}_{v.get('preset', 'veryfast')}_{TIMESCALE}")

    # 1) mỗi ảnh khác nhau -> 1 clip (có cache), chạy song song
    viec = []
    for a in anh:
        sha = _sha_anh(a)
        hieu_ung = HIEU_UNG[int(sha[0], 16) % len(HIEU_UNG)]
        ma = hashlib.sha1(f"{sha}_{tham_so}_{hieu_ung}".encode()).hexdigest()[:20]
        viec.append((a, cache / f"{ma}.mp4", hieu_ung))
    can_tao = [x for x in viec if not (x[1].exists() and x[1].stat().st_size > 0)]
    logger.info("Clip: %d ảnh, %d cần encode, %d có trong cache", len(viec), len(can_tao), len(viec) - len(can_tao))
    if can_tao:
        so_luong = int(v.get("so_clip_song_song", os.cpu_count() or 2))
        with ThreadPoolExecutor(max_workers=max(1, min(so_luong, len(can_tao)))) as pool:
            for i, _ in enumerate(pool.map(lambda x: _tao_clip(x[0], x[1], x[2], v, giay), can_tao), 1):
                logger.info("Đã encode clip %d/%d", i, len(can_tao))
    clip_file = [x[1] for x in viec]

    # 2) xếp thứ tự clip cho đủ thời lượng + ghép concat copy + mux audio
    so_clip = max(1, math.ceil(thoi_luong / giay))
    thu_tu = _xep_clip(len(clip_file), so_clip)
    nhac = _chon_nhac(cfg)
    with tempfile.TemporaryDirectory(prefix="concat_", dir=ra.parent) as tmp:
        ds = Path(tmp) / "ds.txt"
        ds.write_text("".join("file '{}'\n".format(str(clip_file[i]).replace("'", "'\\''")) for i in thu_tu),
                      encoding="utf-8")
        lenh = ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(ds), "-i", str(audio)]
        if nhac:
            db = float(v.get("am_luong_nhac_db", -24))
            lenh += ["-stream_loop", "-1", "-i", str(nhac)]
            lenh += ["-filter_complex",
                     f"[2:a]volume={db}dB[m];[1:a][m]amix=inputs=2:duration=first:dropout_transition=0,volume=2[a]",
                     "-map", "0:v:0", "-map", "[a]", "-c:a", "aac", "-b:a", "128k"]
            logger.info("Trộn nhạc nền: %s (%s dB)", nhac.name, db)
        else:
            lenh += ["-map", "0:v:0", "-map", "1:a:0"]
            lenh += ["-c:a", "copy"] if Path(audio).suffix.lower() in (".m4a", ".aac") else ["-c:a", "aac", "-b:a", "128k"]
        lenh += ["-c:v", "copy", "-shortest", "-movflags", "+faststart", str(ra)]
        _chay(lenh)
    logger.info("Xong video: %s", ra)
    return ra
