from kenh_chung import lich


def test_don_kenh_da_bo_go_dung_file(tmp_path):
    for ten in ("kenh-tin_khoa_hoc-san-tin.timer", "kenh-tin_khoa_hoc-san-tin.service",
                "kenh-audio.timer", "kenh-audio.service", "kenh-lich_su-dung-nen.timer"):
        (tmp_path / ten).write_text("x")
    go = lich.don_kenh_da_bo(tmp_path, chay_systemctl=False)
    assert sorted(go) == sorted(["kenh-tin_khoa_hoc-san-tin.timer", "kenh-tin_khoa_hoc-san-tin.service",
                                 "kenh-audio.timer", "kenh-audio.service"])
    assert [p.name for p in tmp_path.iterdir()] == ["kenh-lich_su-dung-nen.timer"]


def test_don_kenh_da_bo_thu_muc_chua_co(tmp_path):
    assert lich.don_kenh_da_bo(tmp_path / "khong_co", chay_systemctl=False) == []
