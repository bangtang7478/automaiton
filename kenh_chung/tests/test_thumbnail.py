from PIL import Image

from kenh_chung import thumbnail


def test_rut_gon():
    assert thumbnail.rut_gon_chu("a b c d e f g") == "A B C D E"
    assert thumbnail.rut_gon_chu("nasa tìm thấy nước") == "NASA TÌM THẤY NƯỚC"


def test_tao_thumbnail(tmp_path, cfg):
    src = tmp_path / "bg.jpg"
    Image.new("RGB", (3000, 1000), (20, 60, 120)).save(src)
    out = thumbnail.tao(src, "Water found on Mars today now extra", tmp_path / "t.jpg", cfg)
    im = Image.open(out)
    assert im.size == (1280, 720) and im.format == "JPEG"
    assert out.stat().st_size < 2_000_000
    # có màu nhấn xanh ngắn (0,229,255) ở vùng chữ
    import numpy as np
    a = np.asarray(im.convert("RGB")).astype(int)
    assert (((abs(a[..., 0] - 0) < 40) & (abs(a[..., 1] - 229) < 40) & (abs(a[..., 2] - 255) < 40)).sum()) > 500


def test_tao_khong_anh_nen_chu_viet(tmp_path, cfg):
    out = thumbnail.tao(None, "Tin nóng hôm nay", tmp_path / "t2.jpg", cfg, mau_nhan=(255, 0, 0), so_tu_nhan=2)
    assert Image.open(out).size == (1280, 720)
