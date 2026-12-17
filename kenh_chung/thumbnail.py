"""Thumbnail 1280x720: ảnh nền + chữ lớn 2-5 từ viền đậm, màu nhấn theo kênh."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from . import cau_hinh as _ch

R, C = 1280, 720


def rut_gon_chu(chu: str, toi_da: int = 5) -> str:
    """Giữ tối đa `toi_da` từ đầu tiên, viết hoa."""
    tu = chu.replace("\n", " ").split()
    return " ".join(tu[:toi_da]).upper()


def _phu_kin(im: Image.Image, rong: int, cao: int) -> Image.Image:
    sc = max(rong / im.width, cao / im.height)
    im = im.resize((max(rong, round(im.width * sc)), max(cao, round(im.height * sc))), Image.LANCZOS)
    x, y = (im.width - rong) // 2, (im.height - cao) // 2
    return im.crop((x, y, x + rong, y + cao))


def _chia_dong(d: ImageDraw.ImageDraw, tu: list[str], f, maxw: int) -> list[str]:
    dong, cur = [], ""
    for w in tu:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= maxw or not cur:
            cur = t
        else:
            dong.append(cur)
            cur = w
    if cur:
        dong.append(cur)
    return dong


def tao(anh_nen: str | Path | None, chu: str, out_jpg: str | Path, cfg: dict | None = None, *,
        mau_nhan: tuple | list | None = None, so_tu_nhan: int = 1) -> Path:
    """Tạo thumbnail.

    - `anh_nen`: ảnh nền (None = nền tối theo màu kênh).
    - `chu`: 2-5 từ (dài hơn bị cắt còn 5 từ).
    - `mau_nhan`: RGB; mặc định cfg["mau"]["nhan"]. `so_tu_nhan` từ cuối được tô màu nhấn.
    Ghi JPEG dưới 2 MB, trả về đường dẫn.
    """
    cfg = cfg or _ch.mac_dinh()
    rong, cao = cfg["thumbnail"].get("rong", R), cfg["thumbnail"].get("cao", C)
    nhan = tuple(mau_nhan or cfg["mau"]["nhan"])
    tu = rut_gon_chu(chu, cfg["thumbnail"].get("toi_da_tu", 5)).split()
    if not tu:
        raise ValueError("Chữ thumbnail rỗng")
    if anh_nen and Path(anh_nen).exists():
        nen = _phu_kin(Image.open(anh_nen).convert("RGB"), rong, cao)
        nen = ImageEnhance.Contrast(ImageEnhance.Color(nen).enhance(1.25)).enhance(1.12)
    else:
        nen = Image.new("RGB", (rong, cao), tuple(int(c * 0.25) for c in nhan))
    # tối dần từ trái để chữ nổi
    lop = Image.new("RGBA", (rong, cao), (0, 0, 0, 0))
    dl = ImageDraw.Draw(lop)
    for x in range(rong):
        a = int(190 * max(0.0, 1 - x / (rong * 0.85)))
        dl.line((x, 0, x, cao), fill=(0, 0, 0, a))
    nen = Image.alpha_composite(nen.convert("RGBA"), lop).convert("RGB")
    d = ImageDraw.Draw(nen)
    font_p = _ch.duong_font(cfg)
    maxw, maxh = int(rong * 0.62), int(cao * 0.8)
    for sz in range(230, 60, -6):
        f = ImageFont.truetype(font_p, sz)
        dong = _chia_dong(d, tu, f, maxw)
        lh = int(sz * 1.12)
        if len(dong) <= 3 and len(dong) * lh <= maxh and all(d.textlength(x, font=f) <= maxw for x in dong):
            break
    tong_h = len(dong) * lh
    y = (cao - tong_h) // 2
    n_nhan = max(0, min(so_tu_nhan, len(tu)))
    tu_idx = 0
    vien = max(6, sz // 14)
    for ln in dong:
        x = int(rong * 0.05)
        for w in ln.split():
            mau = nhan if tu_idx >= len(tu) - n_nhan else (255, 255, 255)
            d.text((x, y), w, font=f, fill=mau, stroke_width=vien, stroke_fill=(0, 0, 0))
            x += d.textlength(w + " ", font=f)
            tu_idx += 1
        y += lh
    out_jpg = Path(out_jpg)
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    for q in (92, 85, 75, 65):
        nen.save(out_jpg, "JPEG", quality=q, optimize=True)
        if out_jpg.stat().st_size < 1_900_000:
            break
    return out_jpg


def tao_do_hoa(chu: str, hinh: str, out_jpg: str | Path, cfg: dict | None = None, *, phu: str = "") -> Path:
    """Thumbnail sáng cho tin không có ảnh: nền màu nhấn, chữ đậm bên trái (không cắt cụt), hình vẽ nét lớn bên phải."""
    import cv2
    import numpy as np

    from .do_hoa_dong import HinhNet, vua_khung
    cfg = cfg or _ch.mac_dinh()
    nhan = tuple(cfg["mau"]["nhan"])
    toi = tuple(int(c) for c in cfg["mau"]["the_nen"]) if sum(cfg["mau"]["the_nen"]) < 210 else (24, 28, 40)
    font = _ch.duong_font(cfg)
    im = np.full((C, R, 3), nhan[::-1], np.uint8)
    cv2.rectangle(im, (830, 0), (R, C), toi[::-1], -1)
    HinhNet(hinh, 350, (255, 255, 255), nhan).ve(im, 1055, C / 2, 0.99)
    nen = Image.fromarray(im[..., ::-1])
    d = ImageDraw.Draw(nen)
    f, ds, lh = vua_khung(chu, font, 730, 560 if not phu else 450, 210, 60, 1.16)
    y = (C - len(ds) * lh - (90 if phu else 0)) // 2
    if phu:
        pf = ImageFont.truetype(font, 56)
        d.text((54, y), phu, font=pf, fill=toi)
        y += 90
    for x in ds:
        d.text((50, y - int(f.size * 0.12)), x, font=f, fill=toi)
        y += lh
    out_jpg = Path(out_jpg)
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    nen.save(out_jpg, "JPEG", quality=92)
    return out_jpg
