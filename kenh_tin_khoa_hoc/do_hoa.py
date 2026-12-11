"""Đồ hoạ tự vẽ (thẻ số, thẻ giải thích) làm hình khi thiếu media đúng sự kiện. Không bao giờ vẽ chữ nguồn."""
from __future__ import annotations

import re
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
    ra = []
    for i in range(so_luong):
        so, nho = ung[i % len(ung)]
        f = ve_the(so, nho, thu_muc / f"the_{i}.jpg", cfg)
        ra.append({"file": f, "loai": "do_hoa", "id": f.name})
    return ra
