"""Ảnh bìa 1280x720 kiểu kênh truyện audio: nhân vật AI bên phải, chữ ngắn gây tò mò bên trái.

Có nhân vật: nền phong cảnh mờ + tối, nhân vật chiếm ~55% bên phải (mép trái hòa dần), chữ bên trái.
Không có nhân vật: chữ ngắn đặt giữa trên nền phong cảnh.
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from .cau_hinh import duong_dan

logger = logging.getLogger(__name__)

RONG, CAO = 1280, 720
FONT_DU_PHONG = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
]
VANG = (255, 212, 0)  # #FFD400
TRANG = (255, 255, 255)
DEN = (0, 0, 0)
DO = (205, 25, 25)
RONG_NHAN_VAT = 0.55  # tỉ lệ chiều ngang khung do nhân vật chiếm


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


def rut_gon_tieu_de(tieu_de: str, toi_da: int = 6) -> str:
    """Lấy cụm trước dấu phẩy đầu tiên, tối đa `toi_da` chữ, IN HOA."""
    cum = re.split(r"[,;:!?.…]", tieu_de.strip(), maxsplit=1)[0].strip() or tieu_de.strip()
    return " ".join(cum.split()[:toi_da]).upper()


def _do_rong(font, chu: str, vien: int) -> int:
    return int(font.getlength(chu)) + 2 * vien


def _xuong_dong(chu: str, font, rong_toi_da: int, vien: int, toi_da_dong: int) -> list[str] | None:
    """Xuống dòng theo từ; trả None nếu quá số dòng hoặc một từ dài hơn khung."""
    dong: list[str] = []
    hien = ""
    for tu in chu.split():
        thu = f"{hien} {tu}".strip()
        if not hien or _do_rong(font, thu, vien) <= rong_toi_da:
            hien = thu
        else:
            dong.append(hien)
            hien = tu
    if hien:
        dong.append(hien)
    if len(dong) > toi_da_dong or any(_do_rong(font, d, vien) > rong_toi_da for d in dong):
        return None
    return dong


def _vua_chu(chu: str, font_path: str, rong: int, cao: int, co_max: int, co_min: int,
             toi_da_dong: int, he_so_dong: float = 1.12):
    """Cỡ chữ lớn nhất mà khối chữ vừa khung rong x cao. Trả (font, vien, dong, cao_dong)."""
    co = co_max
    while co >= co_min:
        font = ImageFont.truetype(font_path, co)
        vien = max(4, co // 10)
        dong = _xuong_dong(chu, font, rong, vien, toi_da_dong)
        cao_dong = int(co * he_so_dong)
        if dong and cao_dong * len(dong) + 2 * vien <= cao:
            return font, vien, dong, cao_dong
        co -= 2
    font = ImageFont.truetype(font_path, co_min)
    vien = max(3, co_min // 10)
    cat = chu
    while len(cat) > 3:  # cực dài: cắt bớt cho vừa
        dong = _xuong_dong(cat, font, rong, vien, toi_da_dong)
        if dong:
            return font, vien, dong, int(co_min * he_so_dong)
        cat = cat[: int(len(cat) * 0.85)].rsplit(" ", 1)[0]
    return font, vien, [chu[:12]], int(co_min * he_so_dong)


def _ve_chu(nen: Image.Image, dong: list[str], font, vien: int, cao_dong: int, x: int, y: int,
            mau, can_giua_rong: int | None = None) -> None:
    """Vẽ chữ viền đen dày + đổ bóng. x là mép trái; nếu can_giua_rong thì căn giữa trong [x, x+rong]."""
    bong = Image.new("RGBA", nen.size, (0, 0, 0, 0))
    bd = ImageDraw.Draw(bong)
    ve = ImageDraw.Draw(nen)
    for i, d in enumerate(dong):
        w = int(font.getlength(d))
        xd = x + (can_giua_rong - w) // 2 if can_giua_rong else x
        yd = y + i * cao_dong
        off = max(4, vien)
        bd.text((xd + off, yd + off), d, font=font, fill=(0, 0, 0, 200), stroke_width=vien, stroke_fill=(0, 0, 0, 200))
    bong = bong.filter(ImageFilter.GaussianBlur(5))
    nen.paste(bong, (0, 0), bong)
    for i, d in enumerate(dong):
        w = int(font.getlength(d))
        xd = x + (can_giua_rong - w) // 2 if can_giua_rong else x
        ve.text((xd, y + i * cao_dong), d, font=font, fill=mau, stroke_width=vien, stroke_fill=DEN)


def _nen(anh: Path, nhu_anh_that: bool = False) -> Image.Image:
    with Image.open(anh) as im:
        nen = ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), (RONG, CAO), Image.LANCZOS)
    if nhu_anh_that:
        # giữ ảnh phong cảnh sắc nét như ảnh chụp, chỉ tăng nhẹ màu và tương phản
        from PIL import ImageEnhance
        nen = ImageEnhance.Color(nen).enhance(1.15)
        return ImageEnhance.Contrast(nen).enhance(1.06)
    nen = nen.filter(ImageFilter.GaussianBlur(3))
    return nen.point(lambda v: int(v * 0.5))


def _diem_anh_dep(p: Path) -> float:
    """Điểm chọn ảnh bìa: sáng vừa phải, nhiều màu, nét (ảnh thu nhỏ để tính nhanh)."""
    from PIL import ImageStat
    with Image.open(p) as im:
        nho = im.convert("RGB").resize((160, 90))
    r, g, b = [ImageStat.Stat(k).mean[0] for k in nho.split()]
    sang = (r + g + b) / 3
    mau = ImageStat.Stat(nho.convert("HSV").split()[1]).mean[0]
    net = ImageStat.Stat(nho.convert("L").filter(ImageFilter.FIND_EDGES)).mean[0]
    return mau * 1.0 + net * 2.0 - abs(sang - 130) * 0.8


def chon_anh_bia(ds: list[Path]) -> Path:
    """Chọn ảnh phong cảnh đẹp nhất trong danh sách làm nền thumbnail."""
    diem = []
    for p in ds:
        try:
            diem.append((_diem_anh_dep(Path(p)), p))
        except Exception:  # noqa: BLE001
            continue
    return max(diem, key=lambda x: x[0])[1] if diem else ds[0]


def _dan_nhan_vat(nen: Image.Image, duong_nv: Path) -> int:
    """Dán nhân vật bên phải, mép trái hòa dần. Trả x mép trái của vùng nhân vật."""
    with Image.open(duong_nv) as im:
        nv = im.convert("RGB")
    # phóng to cho cao = khung; chiều ngang ~55% (cắt giữa nếu ảnh vuông rộng hơn)
    kich = CAO
    nv = nv.resize((kich, kich), Image.LANCZOS)
    rong_vung = int(RONG * RONG_NHAN_VAT)
    if kich > rong_vung:
        cat = (kich - rong_vung) // 2
        nv = nv.crop((cat, 0, cat + rong_vung, kich))
    else:
        rong_vung = kich
    x0 = RONG - nv.width
    # mặt nạ alpha: mép trái mờ dần trên ~45% bề rộng
    mo = int(nv.width * 0.45)
    mat_na = Image.new("L", nv.size, 255)
    md = ImageDraw.Draw(mat_na)
    for x in range(mo):
        md.line([(x, 0), (x, nv.height)], fill=int(255 * (x / mo) ** 1.4))
    nen.paste(nv, (x0, 0), mat_na)
    return x0


def _nhan_audio(nen: Image.Image, font_path: str) -> None:
    ve = ImageDraw.Draw(nen)
    f = ImageFont.truetype(font_path, 34)
    w = int(f.getlength("TRUYỆN AUDIO"))
    ve.rounded_rectangle((30, 28, 30 + w + 40, 28 + 60), radius=10, fill=DO)
    ve.text((50, 36), "TRUYỆN AUDIO", font=f, fill=TRANG)


def tao_thumbnail(anh: Path, tieu_de: str, ra: Path, cfg, kb: dict | None = None,
                  nhan_vat: Path | None = None) -> Path:
    """Tạo thumbnail 1280x720 JPEG < 2 MB. Gọi cũ tao_thumbnail(anh, tieu_de, ra, cfg) vẫn chạy."""
    kb = kb or {}
    font_path = _tim_font(cfg)
    chu = (kb.get("thumbnail_chu") or "").strip().upper() or rut_gon_tieu_de(tieu_de)
    phu = (kb.get("thumbnail_phu") or "").strip()

    co_nv = bool(nhan_vat) and Path(nhan_vat).is_file()
    nen = _nen(Path(anh), nhu_anh_that=not co_nv)
    if co_nv:
        try:
            _dan_nhan_vat(nen, Path(nhan_vat))
        except Exception as e:  # noqa: BLE001 - ảnh hỏng thì bỏ nhân vật
            logger.warning("Ảnh nhân vật lỗi (%s); dùng bố cục không nhân vật", e)
            nen = _nen(Path(anh), nhu_anh_that=True)
            co_nv = False
    # lớp tối phía dưới để chữ nổi (ảnh thật: chỉ tối nửa dưới, nửa trên giữ nguyên phong cảnh)
    if co_nv:
        lop = Image.linear_gradient("L").resize((RONG, CAO)).point(lambda v: int(v * 0.35))
    else:
        lop = Image.linear_gradient("L").resize((RONG, CAO)).point(lambda v: int(215 * max(0, v / 255 - 0.3) / 0.7) ** 1)
    nen = Image.composite(Image.new("RGB", (RONG, CAO), DEN), nen, lop)
    if co_nv:
        # tối thêm bên trái để chữ nổi
        tr = Image.linear_gradient("L").rotate(90).resize((RONG, CAO))  # 255 ở trái -> 0 ở phải
        tr = tr.point(lambda v: int(150 * (v / 255) ** 1.6))
        nen = Image.composite(Image.new("RGB", (RONG, CAO), DEN), nen, tr)

    # ---- bố trí chữ
    if co_nv:
        le, rong_chu = 45, 640
        vung_cao = CAO - 150
        can_giua = None
    else:
        # chữ ở nửa dưới, canh trái, phong cảnh lộ rõ nửa trên
        le, rong_chu = 60, RONG - 120
        vung_cao = int(CAO * 0.5)
        can_giua = None
    cao_phu_du_kien = 0
    if phu:
        cao_phu_du_kien = 120 if co_nv else 100
    f1, v1, d1, c1 = _vua_chu(chu, font_path, rong_chu, vung_cao - cao_phu_du_kien,
                              co_max=190, co_min=48, toi_da_dong=4 if co_nv else 2)
    # cân dòng: tránh một chữ lẻ loi ở dòng cuối (vd "CƯỚI" nằm riêng)
    if len(d1) >= 2:
        tren, duoi = d1[-2].split(), d1[-1].split()
        while len(tren) >= 3 and len(duoi) < len(tren) - 1:
            thu = [tren[-1]] + duoi
            if _do_rong(f1, " ".join(thu), v1) > rong_chu:
                break
            tren, duoi = tren[:-1], thu
        d1 = d1[:-2] + [" ".join(tren), " ".join(duoi)]
    khoi1 = c1 * len(d1)
    khoi2 = 0
    if phu:
        co_phu_max = max(36, int(f1.size * 0.42))
        f2, v2, d2, c2 = _vua_chu(phu, font_path, rong_chu,
                                  cao_phu_du_kien, co_max=co_phu_max, co_min=28, toi_da_dong=2, he_so_dong=1.2)
        khoi2 = c2 * len(d2) + 18
    tong = khoi1 + khoi2
    y = max(110, (CAO - tong) // 2 + 30) if co_nv else CAO - tong - 45
    _ve_chu(nen, d1, f1, v1, c1, le, y, VANG, can_giua)
    if phu:
        _ve_chu(nen, d2, f2, v2, c2, le, y + khoi1 + 18, TRANG, can_giua)
    _nhan_audio(nen, font_path)

    ra = Path(ra)
    ra.parent.mkdir(parents=True, exist_ok=True)
    chat_luong = 90
    while True:
        nen.save(ra, "JPEG", quality=chat_luong, optimize=True)
        if ra.stat().st_size < 1_900_000 or chat_luong <= 50:
            break
        chat_luong -= 10
    logger.info("Thumbnail %s (%d KB, chữ %r, nhân vật=%s)", ra, ra.stat().st_size // 1024, chu, co_nv)
    return ra
