"""Dựng video: mỗi ảnh -> clip đẩy máy chậm (cache), hoà hình giữa hai ảnh, mở đầu có tên truyện, ghép concat -c copy.

Để vẫn ghép bằng `-c copy` (nhanh, nhẹ CPU), mỗi ảnh được mã hoá thành ba đoạn: đầu | thân | đuôi. Chỉ phần giao giữa
đuôi ảnh trước và đầu ảnh sau phải mã hoá thêm (1,2 giây mỗi cặp, có cache)."""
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
CHONG_GIAY = 1.2      # thời gian hoà giữa hai ảnh
ZOOM_TOI_DA = 0.05    # đẩy chậm 5%: đủ sống mà không gây chú ý khi nghe truyện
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


def _bo_loc(hieu_ung: str, n: int, rong: int, cao: int, fps: int) -> str:
    """Chuỗi lọc: phóng 2x rồi zoompan (mượt, không rung), tối nhẹ bốn góc, màu sâu hơn một chút."""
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
            f"eq=contrast=1.04:saturation=1.08,vignette=angle=PI/5.5,format=yuv420p")


def _ma_hoa(v: dict, crf: int | None = None) -> list[str]:
    fps = int(v.get("fps", 30))
    return ["-an", "-c:v", "libx264", "-preset", str(v.get("preset", "veryfast")), "-crf", str(v.get("crf", 23) if crf is None else crf),
            "-pix_fmt", "yuv420p", "-r", str(fps), "-g", str(fps * 2), "-threads", "2",
            "-video_track_timescale", str(TIMESCALE), "-movflags", "+faststart"]


def _so_khung(v: dict, giay: float) -> tuple[int, int]:
    """(tổng khung của một ảnh gồm cả phần chồng, số khung chồng)."""
    fps = int(v.get("fps", 30))
    c = int(round(min(CHONG_GIAY, giay / 3) * fps))
    return int(round(giay * fps)) + c, c


def _ten_doan(goc: Path) -> list[Path]:
    return [goc.with_name(f"{goc.stem}_{x}.mp4") for x in ("dau", "than", "duoi")]


def _co(p: Path) -> bool:
    return p.exists() and p.stat().st_size > 0


def _tao_clip(anh: Path, dich: Path, hieu_ung: str, v: dict, giay: float) -> Path:
    """Mã hoá một ảnh thành ba file <dich>_dau/_than/_duoi.mp4 trong một lần chạy."""
    rong, cao, fps = int(v.get("rong", 1920)), int(v.get("cao", 1080)), int(v.get("fps", 30))
    n, c = _so_khung(v, giay)
    khoang = [(0, c), (c, n - c), (n - c, n)]
    loc = f"[0:v]{_bo_loc(hieu_ung, n, rong, cao, fps)},split=3[a][b][d]"
    loc += "".join(f";[{x}]trim=start_frame={i}:end_frame={j},setpts=PTS-STARTPTS[{x}o]" for x, (i, j) in zip("abd", khoang))
    dichs = _ten_doan(dich)
    tams = [p.with_name(p.stem + ".part.mp4") for p in dichs]
    lenh = ["ffmpeg", "-y", "-v", "error", "-i", str(anh), "-filter_complex", loc]
    for x, (i, j), t in zip("abd", khoang, tams):
        lenh += ["-map", f"[{x}o]", "-frames:v", str(j - i), *_ma_hoa(v, None if x == "b" else 18), str(t)]
    _chay(lenh)
    for t, p in zip(tams, dichs):
        t.replace(p)
    return dich


def _tao_giao(a: Path, b: Path, dich: Path, v: dict, c: int) -> Path:
    """Hoà đuôi ảnh `a` vào đầu ảnh `b` (c khung)."""
    tam = dich.with_name(dich.stem + ".part.mp4")
    _chay(["ffmpeg", "-y", "-v", "error", "-i", str(_ten_doan(a)[2]), "-i", str(_ten_doan(b)[0]), "-filter_complex",
           f"[0:v][1:v]xfade=transition=fade:duration={c / int(v.get('fps', 30)):.4f}:offset=0,format=yuv420p[o]", "-map", "[o]", "-frames:v", str(c), *_ma_hoa(v), str(tam)])
    tam.replace(dich)
    return dich


def _lop_mo_dau(tieu_de: str, ten_kenh: str, font: Path, thu_muc: Path, rong: int, cao: int) -> list[tuple[Path, float]]:
    """Các lớp PNG của phần mở đầu: [(file, giây xuất hiện)] - dải tối, tên kênh, từng dòng tên truyện."""
    from PIL import Image, ImageDraw, ImageFont
    k = cao / 1080
    ve = ImageDraw.Draw(Image.new("RGB", (4, 4)))
    for pt in range(132, 60, -4):
        f = ImageFont.truetype(str(font), int(pt * k))
        dong, cur = [], ""
        for w in tieu_de.split():
            if cur and ve.textlength(f"{cur} {w}", font=f) > rong * 0.74:
                dong.append(cur)
                cur = w
            else:
                cur = f"{cur} {w}".strip()
        dong.append(cur)
        if len(dong) <= 3:
            break
    lh, x = int(pt * 1.24 * k), int(130 * k)
    y = int(cao * 0.86) - lh * len(dong)
    kq = []

    def luu(im, giay):
        p = thu_muc / f"mo_{len(kq)}.png"
        im.save(p, compress_level=1)
        kq.append((p, giay))
    dai = Image.new("L", (1, cao), 0)
    for i in range(cao):
        dai.putpixel((0, i), int(205 * max(0.0, (i / cao - 0.30) / 0.70) ** 1.3))
    nen = Image.new("RGBA", (rong, cao), (4, 8, 14, 0))
    nen.putalpha(dai.resize((rong, cao)))
    luu(nen, 0.0)
    im = Image.new("RGBA", (rong, cao), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    fn = ImageFont.truetype(str(font), int(44 * k))
    d.text((x, y - int(84 * k)), ten_kenh, font=fn, fill=(255, 214, 130, 255))
    luu(im, 0.5)
    for i, t in enumerate(dong):
        im = Image.new("RGBA", (rong, cao), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((x, y + i * lh), t, font=f, fill=(255, 255, 255, 255))
        luu(im, 1.1 + 0.28 * i)
    return kq


def _tao_mo_dau(anh: Path, dich: Path, hieu_ung: str, v: dict, giay: float, tieu_de: str, ten_kenh: str, font: Path) -> Path:
    """Đoạn đầu video (đầu + thân của ảnh thứ nhất) có tên kênh và tên truyện hiện dần rồi tan trước khi đổi ảnh."""
    rong, cao, fps = int(v.get("rong", 1920)), int(v.get("cao", 1080)), int(v.get("fps", 30))
    n, c = _so_khung(v, giay)
    het = (n - c) / fps
    tan = max(2.0, het - 1.6)
    lop = _lop_mo_dau(tieu_de, ten_kenh, font, dich.parent, rong, cao)
    lenh = ["ffmpeg", "-y", "-v", "error", "-i", str(anh)]
    loc = f"[0:v]{_bo_loc(hieu_ung, n, rong, cao, fps)},trim=end_frame={n - c},setpts=PTS-STARTPTS[v0]"
    for i, (p, t0) in enumerate(lop, 1):
        lenh += ["-loop", "1", "-framerate", str(fps), "-t", f"{het:.3f}", "-i", str(p)]
        loc += (f";[{i}:v]format=rgba,fade=t=in:st={t0}:d=0.8:alpha=1,fade=t=out:st={tan:.2f}:d=1.2:alpha=1[l{i}]"
                f";[v{i - 1}][l{i}]overlay=x=0:y='{0 if i == 1 else 34}*pow(1-min(1,max(0,(t-{t0})/0.9)),3)':eval=frame[v{i}]")
    loc += f";[v{len(lop)}]format=yuv420p[o]"
    _chay([*lenh, "-filter_complex", loc, "-map", "[o]", "-frames:v", str(n - c), *_ma_hoa(v), str(dich)])
    return dich


def _xep_clip(so_anh: int, so_clip: int) -> list[int]:
    """Chỉ số ảnh cho từng vị trí: hai thứ tự xáo khác nhau luân phiên (số cặp giao ảnh hữu hạn nên cache được),
    không 2 clip giống nhau liền nhau."""
    if so_anh < 4:
        kq: list[int] = []
        while len(kq) < so_clip:
            vong = list(range(so_anh))
            random.shuffle(vong)
            if kq and so_anh > 1 and vong[0] == kq[-1]:
                vong[0], vong[-1] = vong[-1], vong[0]
            kq.extend(vong)
        return kq[:so_clip]
    a = list(range(so_anh))
    b = a[:]
    random.shuffle(a)
    while True:
        random.shuffle(b)
        if b[0] != a[-1] and b[-1] != a[0]:
            break
    return [((a, b)[(i // so_anh) % 2])[i % so_anh] for i in range(so_clip)]


def _chon_nhac(cfg: dict) -> Path | None:
    thu_muc = cfg.get("video", {}).get("nhac_nen_thu_muc")
    if not thu_muc:
        return None
    d = duong_dan(cfg, thu_muc)
    if not d.is_dir():
        return None
    ds = [p for p in d.iterdir() if p.suffix.lower() in (".mp3", ".m4a")]
    return random.choice(ds) if ds else None


def dung_video(audio: Path, anh: list[Path], ra: Path, cfg, thoi_luong: float, tieu_de: str | None = None) -> Path:
    """Dựng video 1920x1080 dài ~thoi_luong giây từ audio + danh sách ảnh. Có `tieu_de` thì mở đầu hiện tên truyện."""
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
               f"{v.get('crf', 23)}_{v.get('preset', 'veryfast')}_{TIMESCALE}_hoa{CHONG_GIAY}_{ZOOM_TOI_DA}")

    # 1) mỗi ảnh khác nhau -> 1 clip (có cache), chạy song song
    viec = []
    for a in anh:
        sha = _sha_anh(a)
        hieu_ung = HIEU_UNG[int(sha[0], 16) % len(HIEU_UNG)]
        ma = hashlib.sha1(f"{sha}_{tham_so}_{hieu_ung}".encode()).hexdigest()[:20]
        viec.append((a, cache / f"{ma}.mp4", hieu_ung))
    can_tao = [x for x in viec if not all(_co(p) for p in _ten_doan(x[1]))]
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
    if tieu_de and len(anh) > 1:
        from .thumbnail import chon_anh_bia
        dep = anh.index(Path(chon_anh_bia(anh)))     # ảnh đẹp nhất (cũng là ảnh thumbnail) mở đầu video
        dau0 = thu_tu[0]
        thu_tu = [dep if i == dau0 else dau0 if i == dep else i for i in thu_tu]
    _, c = _so_khung(v, giay)
    giao = {}
    for x, y in zip(thu_tu, thu_tu[1:]):
        if (x, y) not in giao:
            p = cache / f"giao_{clip_file[x].stem}_{clip_file[y].stem}.mp4"
            giao[(x, y)] = p if _co(p) else _tao_giao(clip_file[x], clip_file[y], p, v, c)
    logger.info("Hoà hình: %d cặp ảnh", len(giao))
    nhac = _chon_nhac(cfg)
    with tempfile.TemporaryDirectory(prefix="concat_", dir=ra.parent) as tmp:
        ds = Path(tmp) / "ds.txt"
        dau, than, _ = _ten_doan(clip_file[thu_tu[0]])
        doan = [dau, than]
        if tieu_de and cfg.get("video", {}).get("mo_dau_tieu_de", True):
            a0, _, hu = viec[thu_tu[0]]
            from .thumbnail import _tim_font
            font = _tim_font(cfg)
            doan = [_tao_mo_dau(a0, Path(tmp) / "mo_dau.mp4", hu, v, giay, tieu_de, cfg.get("kenh", {}).get("ten_kenh", ""), font)]
        for x, y in zip(thu_tu, thu_tu[1:]):
            doan += [giao[(x, y)], _ten_doan(clip_file[y])[1]]
        ds.write_text("".join("file '{}'\n".format(str(p.resolve()).replace("'", "'\\''")) for p in doan), encoding="utf-8")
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
