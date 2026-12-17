import re

import cv2
import numpy as np
import pytest

from kenh_chung import am_thanh, bien_tap, do_hoa_dong as dd, dung_video as dv, kiem_hinh


def test_dem_so_giu_kieu_va_ket_thuc_dung():
    assert dd.dem_so("1.820", 1) == "1.820" and dd.dem_so("62,5", 1) == "62,5" and dd.dem_so("2035", 0.3) == "2035"
    assert dd.dem_so("1.820", 0.5) == "910" and dd.dem_so("12.400", 0.5) == "6.200" and dd.dem_so("62,5", 0.5) == "31,2"
    assert dd.tach_so("hơn 1.820 tỷ đồng") == ("hơn", "1.820", "tỷ đồng") and dd.tach_so("$2.5 billion")[0] == "$"


def test_thoi_gian_tu_phu_kin_cau():
    tu = dd.thoi_gian_tu("Một hai, ba bốn.", 1.0, 3.0)
    assert len(tu) == 4 and tu[0][1] == 1.0 and abs(tu[-1][2] - 3.0) < 1e-6
    assert all(a[2] == pytest.approx(b[1]) for a, b in zip(tu, tu[1:]))


def test_moi_tu_khoa_tro_toi_hinh_co_that():
    assert {h for h, _ in bien_tap.TU_HINH} <= set(dd.HINH)
    for ten, net in dd.HINH.items():
        for p in net:
            assert len(p) >= 2 and all(-0.05 <= x <= 1.05 and -0.05 <= y <= 1.1 for x, y in p), ten


def test_ke_hoach_moi_cau_mot_canh_khong_lap_so():
    cau = ["Tin chính hôm nay.", "Có 120 tỷ đồng được chi.", "Vẫn là 120 tỷ đồng đó.", "Mưa lớn ở miền núi."]
    so = lambda c: ("120 tỷ đồng", "") if "120" in c else None
    ch = bien_tap.ke_hoach(cau, "Chi 120 tỷ đồng", "KINH TẾ", tim_so=so)
    assert [c["dong"]["loai"] for c in ch] == ["mo_dau", "so_lieu", "cau_lon", "cau_lon"] and ch[-1]["dong"]["hinh"] == "mua"
    assert [c["cau"][0] for c in ch] == cau


def test_tim_so_tieng_anh():
    assert bien_tap.tim_so_en("The probe flew 1,200 miles in 2026.")[0] == "1,200 miles"
    assert bien_tap.tim_so_en("It launched on December 11, 2026.") is None
    assert bien_tap.tim_so_en("About 45 percent of it is ice.")[0] == "45%"


@pytest.mark.parametrize("khung", ["short", "dai"])
def test_dung_canh_dong_moi_loai(tmp_path, cfg, khung):
    bd = tmp_path / "bd.png"
    cv2.imwrite(str(bd), np.full((1200, 1200, 3), 60, np.uint8))
    cau = ["Mở đầu tin hôm nay.", "Con số là 45 phần trăm.", "Sự việc ở Gia Lai.", "Câu cuối cùng của tin."]
    ds = [{"loai": "mo_dau", "nhan": "A", "chu": "Tiêu đề 45 phần trăm"}, {"loai": "so_lieu", "so": "45%", "nhan": "Tỷ lệ"},
          {"loai": "ban_do", "anh": str(bd), "diem": [300, 400], "ten": "Gia Lai"}, {"loai": "cau_lon", "hinh": "nui"},
          {"loai": "moc_nam", "nam": "1274 BC", "cac": ["1300 BC", "1274 BC", "1258 BC"], "vi_tri": 1}]
    cfg["video"]["fps"] = 10
    ra = dv.dung([{"dong": d, "cau": [c]} for d, c in zip(ds, cau)], None, dv.uoc_luong_thoi_gian(cau, "vi"), tmp_path / "v.mp4",
                 khung=khung, cfg=cfg, tieu_de="Tiêu đề")
    kq = kiem_hinh.kiem_video(ra)
    assert kq["loi"] == [] and kq["thoi_luong"] > 6
    cap = cv2.VideoCapture(str(ra))
    assert cap.read()[1].max() > 200          # khung đầu đã có chữ sáng


def test_loai_canh_la_bao_loi(cfg):
    with pytest.raises(ValueError):
        dd.tao_canh({"loai": "khong_co"}, 0, 1, "short", cfg, [], {}, "")


def test_kiem_video_bat_khung_den(tmp_path):
    import subprocess
    p = tmp_path / "den.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=black:s=320x240:d=2", "-f", "lavfi", "-i", "anullsrc", "-t", "2", str(p)], check=True)
    loi = " ".join(kiem_hinh.kiem_video(p)["loi"])
    assert "đen" in loi and "tiếng" in loi


def test_nhac_noi_vong_va_khong_vo(tmp_path):
    v = am_thanh.vong_nhac()
    assert np.abs(v).max() <= 0.51 and np.abs(v[0] - v[-1]).max() < 0.08
    assert am_thanh.tao_nen(3, [(0.5, "dap"), (1, "dem"), (2.9, "luot")], tmp_path / "n.wav").stat().st_size > 400000
