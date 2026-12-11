from datetime import datetime, timedelta, timezone

import pytest

from kenh_chung import trang_thai as tt_mod


@pytest.fixture
def tt(cfg):
    return tt_mod.mo(cfg)


def test_tin_da_dung(tt):
    assert tt.ghi_tin("https://www.example.com/a/b/?utm_source=x#frag", "NASA launches Europa Clipper mission to Jupiter moon")
    assert not tt.ghi_tin("https://www.example.com/a/b/?utm_source=x#frag", "x")
    assert tt.da_dung_url("http://example.com/a/b")
    assert not tt.da_dung_url("https://example.com/a/c")


def test_gan_giong(tt):
    tt.ghi_tin("u1", "NASA launches Europa Clipper mission to Jupiter moon")
    assert tt.da_dung_gan_giong("NASA Launches Europa Clipper Mission To Jupiter's Moon!")
    assert tt.da_dung_gan_giong("Jupiter moon mission: NASA launches Europa Clipper")  # đảo thứ tự
    assert not tt.da_dung_gan_giong("Scientists discover new species of deep sea fish")
    tt.ghi_tin("u2", "Hà Nội mưa lớn gây ngập nhiều tuyến phố")
    assert tt.da_dung_gan_giong("Ha Noi mua lon gay ngap nhieu tuyen pho")  # không dấu


def test_module_level(cfg):
    tt_mod.mo(cfg).ghi_tin("u", "Some unique headline about science")
    assert tt_mod.da_dung_gan_giong("Some unique headline about science", cfg)


def test_hang_doi(tt):
    gio = datetime(2026, 12, 12, 1, 0, tzinfo=timezone(timedelta(hours=7)))
    a = tt.them_hang_doi("/x/a.mp4", gio, tieu_de="A", the=["t1", "t2"], meta={"k": 1})
    b = tt.them_hang_doi("/x/b.mp4", None, tieu_de="B")
    ds = tt.cho_dang()
    assert [h["id"] for h in ds] == [a, b]  # có giờ trước, không giờ sau
    assert ds[0]["gio_dang"] == "2026-12-11T18:00:00Z" and ds[0]["the"] == ["t1", "t2"] and ds[0]["meta"] == {"k": 1}
    tt.doi_trang_thai(a, "da_dang", video_id="vid1")
    assert [h["id"] for h in tt.cho_dang()] == [b]
    assert tt.dem_hang_doi() == {"da_dang": 1, "cho": 1}
    with pytest.raises(ValueError):
        tt.doi_trang_thai(b, "linh_tinh")


def test_tien_do(tt):
    assert tt.lay_tien_do()["tap"] == 0 and tt.tap_ke_tiep() == 1
    tt.dat_tien_do("tap", 5, {"niem_dai": "Rome"})
    assert tt.lay_tien_do() == {"tap": 5, "meta": {"niem_dai": "Rome"}} and tt.tap_ke_tiep() == 6
    tt.dat_tien_do("tap", 6)
    assert tt.tap_ke_tiep() == 7
