"""Ảnh bìa 1280x720: nền phong cảnh tối nhẹ + tiêu đề lớn viền đen."""
from __future__ import annotations

import logging
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from .cau_hinh import duong_dan

logger = logging.getLogger(__name__)

RONG, CAO = 1280, 720
FONT_DU_PHONG = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
]
VANG = (255, 221, 51)
TRANG = (255, 255, 255)


def _tim_font(cfg: dict) -> str:
    ung_vien = []
    f = cfg.get("thumbnail", {}).get("font")
    if f:
        ung_vien.append(str(duong_dan(cfg, f)))
    ung_vien += FONT_DU_PHONG
    for p in ung_vien:
        if Path(p).is_file():
            return p
    raise FileNotFoundError("Không tìm thấy font hỗ trợ tiếng Việt (Be Vietnam Pro / DejaVuSans-Bold)")


def _do_rong(font: ImageFont.FreeTypeFont, chu: str, vien: int) -> int:
    return int(font.getlength(chu)) + 2 * vien


def _xuong_dong(chu: str, font, rong_toi_da: int, vien: int) -> list[str] | None:
    """Greedy theo từ; trả None nếu cần > 3 dòng."""
    dong: list[str] = []
    hien = ""
    for tu in chu.split():
        thu = f"{hien} {tu}".strip()
        if _do_rong(font, thu, vien) <= rong_toi_da or not hien:
            hien = thu
        else:
            dong.append(hien)
            hien = tu
    if hien:
        dong.append(hien)
    if len(dong) > 3 or any(_do_rong(font, d, vien) > rong_toi_da for d in dong):
        return None
    return dong


def tao_thumbnail(anh: Path, tieu_de: str, ra: Path, cfg) -> Path:
    """Tạo thumbnail 1280x720 JPEG < 2 MB."""
    font_path = _tim_font(cfg)
    with Image.open(anh) as im:
        nen = ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), (RONG, CAO), Image.LANCZOS)

    # làm tối nhẹ + tối thêm phần dưới để chữ nổi
    nen = Image.eval(nen, lambda x: int(x * 0.62))
    lop = Image.new("L", (1, CAO))
    for y in range(CAO):
        lop.putpixel((0, y), int(90 * (y / CAO)))
    nen = Image.composite(Image.new("RGB", (RONG, CAO), (0, 0, 0)), nen, lop.resize((RONG, CAO)))

    ve = ImageDraw.Draw(nen)
    chu = tieu_de.strip().upper()
    le = 70
    rong_chu = RONG - 2 * le
    co = 120
    dong = None
    while co >= 40:
        font = ImageFont.truetype(font_path, co)
        vien = max(4, co // 9)
        dong = _xuong_dong(chu, font, rong_chu, vien)
        if dong:
            break
        co -= 4
    if not dong:  # tiêu đề cực dài: cắt bớt
        font = ImageFont.truetype(font_path, 40)
        vien = 4
        dong = _xuong_dong(chu[:80], font, rong_chu, vien) or [chu[:30]]

    cao_dong = int(co * 1.18)
    tong = cao_dong * len(dong)
    y = (CAO - tong) // 2 + 20
    for i, d in enumerate(dong):
        x = (RONG - int(font.getlength(d))) // 2
        mau = VANG if i == 0 or len(dong) == 1 else TRANG
        if len(dong) >= 3 and i == len(dong) - 1:
            mau = VANG
        ve.text((x, y + i * cao_dong), d, font=font, fill=mau,
                stroke_width=vien, stroke_fill=(0, 0, 0))

    # nhãn góc trên
    f_nho = ImageFont.truetype(font_path, 34)
    nhan = "TRUYỆN AUDIO"
    w = int(f_nho.getlength(nhan))
    ve.rounded_rectangle((30, 28, 30 + w + 40, 28 + 60), radius=10, fill=(200, 30, 30))
    ve.text((50, 36), nhan, font=f_nho, fill=TRANG)

    ra = Path(ra)
    ra.parent.mkdir(parents=True, exist_ok=True)
    chat_luong = 90
    while True:
        nen.save(ra, "JPEG", quality=chat_luong, optimize=True)
        if ra.stat().st_size < 1_900_000 or chat_luong <= 50:
            break
        chat_luong -= 10
    logger.info("Thumbnail %s (%d KB, %d dòng, cỡ chữ %d)", ra, ra.stat().st_size // 1024, len(dong), co)
    return ra
