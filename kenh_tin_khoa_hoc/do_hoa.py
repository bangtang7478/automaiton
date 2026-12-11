"""Đồ hoạ tự vẽ (thẻ số, thẻ giải thích) làm hình khi thiếu media đúng sự kiện. Không bao giờ vẽ chữ nguồn."""
from __future__ import annotations

import re
import json
import re
import math
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from kenh_chung import cau_hinh as _ch

W, H = 1920, 1080


def _nen(mau_nen: tuple, mau_nhan: tuple) -> Image.Image:
    im = Image.new("RGB", (W, H), mau_nen)
    d = ImageDraw.Draw(im)
    for y in range(H):
        k = y / H
        d.line((0, y, W, y), fill=tuple(int(c * (0.55 + 0.6 * (1 - k))) for c in mau_nen))
    d.rectangle((120, 150, 132, H - 150), fill=mau_nhan)
    return im


def _chia(d, text, f, maxw):
    dong, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= maxw or not cur:
            cur = t
        else:
            dong.append(cur)
            cur = w
    return dong + ([cur] if cur else [])


def ve_the(chu_lon: str, chu_nho: str, out: Path, cfg: dict | None = None) -> Path:
    cfg = cfg or _ch.mac_dinh()
    nhan, nen = tuple(cfg["mau"]["nhan"]), tuple(cfg["mau"]["the_nen"])
    font = _ch.duong_font(cfg)
    im = _nen(nen, nhan)
    d = ImageDraw.Draw(im)
    for pt in range(240, 80, -10):
        f = ImageFont.truetype(font, pt)
        if d.textlength(chu_lon, font=f) <= W - 420:
            break
    d.text((200, 330), chu_lon, font=f, fill=nhan, stroke_width=3, stroke_fill=(0, 0, 0))
    fs = ImageFont.truetype(font, 64)
    y = 330 + int(pt * 1.25)
    for ln in _chia(d, chu_nho, fs, W - 420)[:3]:
        d.text((200, y), ln, font=fs, fill=tuple(cfg["mau"]["the_chu"]))
        y += 84
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "JPEG", quality=90)
    return out


def tao_the(tin: dict, kb: dict | None, thu_muc: Path, so_luong: int, cfg: dict | None = None) -> list[dict]:
    """Thẻ số từ key_number và các câu có con số trong bài nguồn; đủ `so_luong` thẻ thì dừng."""
    thu_muc = Path(thu_muc)
    ung = []
    if kb and kb.get("key_number"):
        ung.append((kb["key_number"], (kb.get("title") or tin["tieu_de"])))
    van = tin.get("van_ban") or ""
    for cau in re.split(r"(?<=[.!?])\s+", van):
        m = re.search(r"(?<![\w-])\d[\d,.]*\s*(?:%|percent|kilometers|miles|meters|years|days|members|projects|papers|km)\b", cau)
        so = m.group(0).strip().rstrip(",.") if m else ""
        if so and not re.fullmatch(r"(19|20)\d\d", so) and 25 < len(cau) < 160 and so not in {u[0] for u in ung}:
            ung.append((so, cau))
    if not ung:
        ung = [((kb or {}).get("thumb_words") or tin["tieu_de"][:30], tin["tieu_de"])]
    ung = ung[:max(so_luong, 1)]
    ra = []
    for i in range(min(so_luong, len(ung))):  # mỗi thẻ một nội dung, không lặp
        so, nho = ung[i]
        f = ve_the(so, nho, thu_muc / f"the_{i}.jpg", cfg)
        ra.append({"file": f, "loai": "do_hoa", "id": f.name})
    return ra


# ---------------------------------------------------------------- bản đồ định vị có hoạt cảnh (cặp bão hai bán cầu)
DU_LIEU_BAN_DO = Path(__file__).with_name("ban_do_data") / "ne_50m_land_an_do_duong.json"
MALDIVES = (3.2, 73.5)   # (vĩ độ, kinh độ) quần đảo Maldives - địa danh, không phải toạ độ bão


def phat_hien_cap_bao(tin: dict) -> tuple[str, str] | None:
    """(bão bắc bán cầu, bão nam bán cầu) nếu bài nói 'X, north of the equator ... Y, south of ...'."""
    van = tin.get("van_ban") or ""
    m = re.search(r"([A-Z][a-z]+), north of the equator.{0,120}?([A-Z][a-z]+), south of", van, re.S)
    return (m.group(1), m.group(2)) if m else None


def _doc_dat() -> list:
    return json.loads(DU_LIEU_BAN_DO.read_text("utf-8"))


def ve_khung_ban_do(t: float, ten_bac: str, ten_nam: str, cfg: dict, size=(1040, 840), dat=None) -> Image.Image:
    """Một khung bản đồ Ấn Độ Dương (lon 55-105E, lat -20..20). Vị trí hai bão là SƠ ĐỒ gần đúng suy từ bài
    (bão bắc ở bắc xích đạo, bão nam ở nam xích đạo, cách nhau ~1.200 km, Kaani-type hướng về Maldives), không phải toạ độ chính xác."""
    Wd, Hd = size
    lon0, lon1, lat0, lat1 = 55.0, 105.0, -20.0, 20.0

    def xy(lon, lat):
        return ((lon - lon0) / (lon1 - lon0) * Wd, (lat1 - lat) / (lat1 - lat0) * Hd)
    nhan, nen = tuple(cfg["mau"]["nhan"]), tuple(cfg["mau"]["the_nen"])
    chu = tuple(cfg["mau"]["the_chu"])
    font = _ch.duong_font(cfg)
    im = Image.new("RGB", size, tuple(int(c * 0.8) for c in nen))
    d = ImageDraw.Draw(im)
    for r in (dat if dat is not None else _doc_dat()):
        pts = [xy(*p) for p in r]
        if len(pts) > 2:
            d.polygon(pts, fill=(58, 74, 96), outline=(120, 140, 165))
    ye = xy(0, 0)[1]
    for x in range(0, Wd, 28):
        d.line((x, ye, x + 14, ye), fill=nhan, width=3)
    fs, fb = ImageFont.truetype(font, 26), ImageFont.truetype(font, 32)
    d.text((16, ye - 34), "EQUATOR", font=fs, fill=nhan)
    d.text((Wd * 0.40, Hd * 0.80), "INDIAN OCEAN", font=fb, fill=(150, 175, 205))
    mx, my = xy(MALDIVES[1], MALDIVES[0])
    d.ellipse((mx - 7, my - 7, mx + 7, my + 7), fill=chu)
    d.text((mx - 150, my - 42), "Maldives", font=fs, fill=chu)
    # hai bão (vị trí sơ đồ): bắc ở ~5N, nam ở ~-6S (cách ~1.200 km), kinh độ gần nhau
    for ten, lat, lon, chieu in ((ten_bac, 5.0, 76.5, +1), (ten_nam, -6.0, 77.5, -1)):
        cx, cy = xy(lon, lat)
        g = ImageDraw.Draw(im, "RGBA")
        g.ellipse((cx - 78, cy - 78, cx + 78, cy + 78), fill=(255, 255, 255, 38))
        for k in range(3):
            a0 = t * 2.2 * chieu + k * 2 * math.pi / 3
            pts = []
            for i in range(0, 25):
                r = 8 + i * 2.8
                a = a0 + chieu * i * 0.17
                pts.append((cx + r * math.cos(a), cy - r * math.sin(a)))
            g.line(pts, fill=(255, 255, 255, 235), width=7)
            (x1, y1), (x2, y2) = pts[-2], pts[-1]
            ang = math.atan2(y2 - y1, x2 - x1)
            for da in (2.6, -2.6):
                g.line((x2, y2, x2 + 20 * math.cos(ang + da), y2 + 20 * math.sin(ang + da)), fill=(255, 255, 255, 235), width=6)
        d.ellipse((cx - 6, cy - 6, cx + 6, cy + 6), fill=nhan)
        d.text((cx + 90, cy - 18), ten, font=fb, fill=nhan, stroke_width=3, stroke_fill=(0, 0, 0))
    d.text((16, 14), "Northern Hemisphere: counterclockwise", font=fs, fill=chu)
    d.text((16, Hd - 44), "Southern Hemisphere: clockwise  (approximate positions)", font=fs, fill=chu)
    return im


def ban_do_cap_bao(tin: dict, out_mp4: Path, cfg: dict | None = None, giay: float = 8.0, fps: int = 20) -> Path | None:
    """Clip bản đồ có hoạt cảnh (mũi tên xoáy ngược chiều nhau); None nếu bài không phải tin cặp bão hai bán cầu."""
    cap = phat_hien_cap_bao(tin)
    if not cap:
        return None
    cfg = cfg or _ch.mac_dinh()
    out_mp4 = Path(out_mp4)
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    dat = _doc_dat()
    with tempfile.TemporaryDirectory(prefix="bando_") as tmp:
        for i in range(int(giay * fps)):
            ve_khung_ban_do(i / fps, cap[0], cap[1], cfg, dat=dat).save(f"{tmp}/f{i:04d}.jpg", quality=88)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", f"{tmp}/f%04d.jpg",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "22", str(out_mp4)], check=True, timeout=300)
    return out_mp4
