from kenh_chung import cau_hinh, dang_ky, lich


def test_dang_ky_va_nap_goi():
    assert dang_ky.lay_goi("tin_viet") == "kenh_tin_viet" and dang_ky.da_cai("tin_viet")
    m = dang_ky.nap("tin_viet")
    assert all(callable(getattr(m, h)) for h in ("san_tin", "dung_nen", "lam_thu"))


def test_cau_hinh_theo_yeu_cau():
    cfg = dang_ky.doc_cau_hinh("tin_viet")
    assert cfg["kenh"]["ma"] == "tin_viet" and cfg["kenh"]["ngon_ngu"] == "vi"
    assert cfg["youtube"]["danh_muc"] == "25" and cfg["youtube"]["ngon_ngu"] == "vi"
    assert cfg["giong"]["lang"] == "vi" and cfg["giong"]["voice"] == "Minh Đức"
    assert cfg["lich"]["giu_khoa_uu_tien"] is True
    assert cfg["tin"]["gio_toi_da"] == 24 and cfg["tin"]["short_toi_da_moi_ngay"] == 4
    assert cfg["tin"]["gio_gom_dem"] == "06:30" and cfg["tin"]["tin_dai_toi_thieu"] == 3
    assert cfg["youtube"]["gio_dang"] == ["20:00"]
    assert cfg["kich_ban"]["so_lan_viet_lai"] == 2


def test_lich_systemd():
    cfg = dang_ky.doc_cau_hinh("tin_viet")
    san = lich.on_calendar(cfg, "san-tin")[0]
    assert "06..23:00,30:00" in san and "Asia/Ho_Chi_Minh" in san
    assert lich.on_calendar(cfg, "dung-nen") == ["OnCalendar=*-*-* 18:30:00 Asia/Ho_Chi_Minh"]
    don_vi = lich.sinh_don_vi(cfg, repo="/srv/kenh", python="/srv/kenh/.venv/bin/python")
    assert {"kenh-tin_viet-san-tin.timer", "kenh-tin_viet-dung-nen.service", "kenh-tin_viet-dang.timer"} <= set(don_vi)
    assert "Nice=19" in don_vi["kenh-tin_viet-dung-nen.service"]
    assert "-m kenh_chung chay tin_viet san-tin" in don_vi["kenh-tin_viet-san-tin.service"]
    assert lich.kiem_tra_cu_phap(cfg) == []


def test_file_systemd_gui_kem_khop_voi_cau_hinh():
    """Các file trong kenh_tin_viet/he_thong/ phải đúng bằng những gì lich.sinh_don_vi sinh ra (không để lệch)."""
    from pathlib import Path
    cfg = dang_ky.doc_cau_hinh("tin_viet")
    thu_muc = Path(__file__).resolve().parents[1] / "he_thong"
    sinh = lich.sinh_don_vi(cfg, repo="%h/automaiton", python="%h/automaiton/.venv/bin/python")
    assert sinh and {p.name for p in thu_muc.iterdir()} == set(sinh)
    for ten, nd in sinh.items():
        assert (thu_muc / ten).read_text("utf-8") == nd
