"""Test thumbnail mới (nhân vật AI + chữ ngắn). Không tải model: nhân vật là ảnh giả vẽ bằng Pillow."""
from __future__ import annotations

import builtins
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

GOC = Path(__file__).resolve().parents[2]
if str(GOC) not in sys.path:
    sys.path.insert(0, str(GOC))

from kenh_audio import cau_hinh, thumbnail, ve_nhan_vat  # noqa: E402

MAU = Path("/home/claude/thumb_mau")


@pytest.fixture
def cfg(tmp_path):
    c = cau_hinh.doc()
    c["_goc"] = str(tmp_path)
    c["thumbnail"]["font"] = "kenh_audio/fonts/KhongCo.ttf"  # dùng DejaVuSans-Bold
    return c


def _phong_canh(p: Path) -> Path:
    im = Image.new("RGB", (1920, 1080))
    d = ImageDraw.Draw(im)
    for y in range(1080):
        d.line([(0, y), (1920, y)], fill=(40 + y // 8, 90 + y // 12, 150 - y // 15))
    d.polygon([(0, 1080), (600, 500), (1200, 1080)], fill=(30, 60, 40))
    im.save(p)
    return p


def _nguoi_gia(p: Path) -> Path:
    im = Image.new("RGB", (512, 512), (35, 25, 45))
    d = ImageDraw.Draw(im)
    d.ellipse((150, 560 - 250, 362, 560 - 40), fill=(0, 0, 0))  # vai
    d.ellipse((186, 90, 326, 260), fill=(235, 190, 160))  # mặt
    d.pieslice((176, 70, 336, 230), 180, 360, fill=(15, 15, 15))  # tóc
    d.ellipse((220, 160, 238, 176), fill=(20, 20, 20))
    d.ellipse((274, 160, 292, 176), fill=(20, 20, 20))
    d.rectangle((90, 330, 422, 512), fill=(120, 30, 40))
    im.save(p)
    return p


def _kiem_tra(ra: Path):
    with Image.open(ra) as im:
        assert im.size == (1280, 720) and im.format == "JPEG"
    assert ra.stat().st_size < 2 * 1024 * 1024


def test_co_nhan_vat(cfg, tmp_path):
    MAU.mkdir(parents=True, exist_ok=True)
    nen, nv = _phong_canh(tmp_path / "n.jpg"), _nguoi_gia(tmp_path / "nv.png")
    kb = {"thumbnail_chu": "Sống lại tuổi 18", "thumbnail_phu": "Lần này tôi không buông tay"}
    ra = thumbnail.tao_thumbnail(nen, "Tiêu đề", MAU / "co_nhan_vat.jpg", cfg, kb=kb, nhan_vat=nv)
    _kiem_tra(ra)


def test_khong_nhan_vat(cfg, tmp_path):
    MAU.mkdir(parents=True, exist_ok=True)
    nen = _phong_canh(tmp_path / "n.jpg")
    kb = {"thumbnail_chu": "Sống lại tuổi 18", "thumbnail_phu": ""}
    _kiem_tra(thumbnail.tao_thumbnail(nen, "Tiêu đề", MAU / "khong_nhan_vat.jpg", cfg, kb=kb))
    # nhân vật chỉ đường dẫn không tồn tại -> vẫn chạy
    _kiem_tra(thumbnail.tao_thumbnail(nen, "Tiêu đề", tmp_path / "b.jpg", cfg, kb=kb, nhan_vat=tmp_path / "khong.png"))


def test_thieu_thumbnail_chu_tu_rut_gon(cfg, tmp_path):
    nen, nv = _phong_canh(tmp_path / "n.jpg"), _nguoi_gia(tmp_path / "nv.png")
    td = "Trùng Sinh Về Năm 18 Tuổi Quyết Không Để Mẹ Khóc, Tôi Làm Lại Tất Cả"
    assert thumbnail.rut_gon_tieu_de(td) == "TRÙNG SINH VỀ NĂM 18 TUỔI"
    assert len(thumbnail.rut_gon_tieu_de("a b c d e f g h, x").split()) == 6
    _kiem_tra(thumbnail.tao_thumbnail(nen, td, tmp_path / "a.jpg", cfg, kb={}, nhan_vat=nv))
    _kiem_tra(thumbnail.tao_thumbnail(nen, td, tmp_path / "b.jpg", cfg))  # gọi kiểu cũ


def test_chu_tieng_viet_dai(cfg, tmp_path):
    nen, nv = _phong_canh(tmp_path / "n.jpg"), _nguoi_gia(tmp_path / "nv.png")
    kb = {"thumbnail_chu": "Nghiêng Nước Nghiêng Thành Truyền Kỳ Khuynh Đảo",
          "thumbnail_phu": "Người đàn bà bị phản bội ba lần cuối cùng"}
    for i, v in enumerate((nv, None)):
        _kiem_tra(thumbnail.tao_thumbnail(nen, "x", tmp_path / f"d{i}.jpg", cfg, kb=kb, nhan_vat=v))
    _kiem_tra(thumbnail.tao_thumbnail(nen, "x", tmp_path / "e.jpg", cfg, kb={"thumbnail_chu": "Ă" * 80}, nhan_vat=nv))


def test_ve_nhan_vat_loi_import_tra_none(cfg, tmp_path, monkeypatch):
    goc = builtins.__import__

    def gia(name, *a, **k):
        if name.split(".")[0] in ("diffusers", "torch"):
            raise ImportError("giả lập thiếu thư viện")
        return goc(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", gia)
    assert ve_nhan_vat.ve_nhan_vat("a man crying", tmp_path / "nv.png", cfg) is None
    assert "cinematic portrait" in ve_nhan_vat.ghep_prompt("a man crying")
