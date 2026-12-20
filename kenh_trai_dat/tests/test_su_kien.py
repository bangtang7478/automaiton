from datetime import timedelta

from kenh_chung import kiem_dinh
from kenh_trai_dat import su_kien
from .ham import BAY_GIO, su_kien_quake


def test_cham_diem_nguong(cfg):
    assert su_kien.cham_diem(cfg, su_kien_quake(sig=416)) == 416
    assert su_kien.cham_diem(cfg, su_kien_quake(sig=354, mag=4.8)) == 0          # dưới ngưỡng 400
    e = su_kien_quake(sig=354, mag=4.8)
    e["them"]["tsunami"] = 1
    assert su_kien.cham_diem(cfg, e) == 654                                       # cờ sóng thần cộng điểm
    bao = {"loai": "storm", "gia_tri": 45.0}
    assert su_kien.cham_diem(cfg, bao) == 480 and su_kien.cham_diem(cfg, {"loai": "storm", "gia_tri": 20.0}) == 0
    assert su_kien.cham_diem(cfg, {"loai": "volcano"}) == 500
    assert su_kien.cham_diem(cfg, {"loai": "wildfire", "gia_tri": 5000.0, "don_vi": "acres"}) == 0
    assert su_kien.cham_diem(cfg, {"loai": "wildfire", "gia_tri": 100000.0, "don_vi": "acres"}) == 500


def test_gom_dong_dat(cfg):
    a = su_kien_quake("usgs:a", 5.2, lat=59.36, lon=163.95)
    b = su_kien_quake("usgs:b", 5.2, lat=59.42, lon=164.05, sig=410)
    xa = su_kien_quake("usgs:c", 5.0, lat=-52.7, lon=25.8, sig=400)
    g = su_kien.gom_dong_dat(cfg, [a, b, xa])
    assert [e["id"] for e in g] == ["usgs:a", "usgs:c"] and [c["id"] for c in g[0]["cum"]] == ["usgs:b"]


def test_chon_loc_cu_da_dung_va_diem(cfg):
    cu = su_kien_quake("usgs:cu", gio="2026-12-14T00:00:00Z")
    moi = su_kien_quake("usgs:moi")
    da = su_kien_quake("usgs:da", 5.4, lat=10, lon=100, sig=500)
    yeu = su_kien_quake("usgs:yeu", 4.6, sig=300, lat=-30, lon=-70)
    ds = su_kien.chon(cfg, [cu, moi, da, yeu], lambda u: u.endswith("/da"), BAY_GIO)
    assert [e["id"] for e in ds] == ["usgs:moi"]


def test_vi_tri_noi():
    assert su_kien.vi_tri_noi({"vi_tri": "52 km ENE of Ossora, Russia"}) == "52 kilometers east-northeast of Ossora, Russia"
    assert su_kien.vi_tri_noi({"vi_tri": "south of Africa"}) == "south of Africa"
    assert su_kien.vi_tri_noi({"vi_tri": "South Sandwich Islands region"}) == "in the South Sandwich Islands region"
    assert su_kien.vi_tri_noi({"vi_tri": "Nevada"}) == "in Nevada"


def test_the_so_khop_du_lieu():
    e = su_kien_quake(mag=5.2, do_sau=10.0)
    t = su_kien.so_the(e)
    assert [x["so"] for x in t] == ["M5.2", "10 km"] and "5.2" in t[0]["cau"] and "shallow" in t[1]["cau"]
    sau = su_kien.so_the(su_kien_quake(do_sau=511.1))
    assert "deep earthquake" in sau[1]["cau"] and sau[1]["so"] == "511 km"
    kmh = su_kien.so_the({"loai": "storm", "gia_tri": 45.0})
    assert kmh[0]["so"] == "83 km/h"


def test_cau_vi_tri_va_cum():
    e = su_kien_quake()
    assert su_kien.cau_vi_tri(e) == ["At 03:45 UTC on December 18, a magnitude 5.2 earthquake struck 52 kilometers east-northeast of Ossora, Russia."]
    e["cum"] = [{"id": "usgs:b", "mag": 5.2, "gio": "2026-12-18T03:11:21Z"}]
    assert "One more quake of magnitude 5.2" in su_kien.cau_vi_tri(e)[1]


def test_vung_kien_tao():
    assert su_kien.vung_kien_tao(su_kien_quake())["ten"] == "Kamchatka and the Kuril Islands"
    assert su_kien.vung_kien_tao(su_kien_quake(vi_tri="south of Africa", lat=-52.7, lon=25.8))["ten"] == "the Southwest Indian Ridge"
    assert su_kien.vung_kien_tao(su_kien_quake(vi_tri="somewhere", lat=35.8, lon=105.4))["ten"] == "the Himalaya and the Tibetan Plateau"   # theo khung toạ độ
    assert su_kien.vung_kien_tao(su_kien_quake(vi_tri="x", lat=-80, lon=0)) is None


def test_cau_so_lieu_dat_kiem_dinh(cfg):
    """Mọi con số, ngày, tên trong câu sinh từ dữ liệu phải có trong văn bản nguồn của chính sự kiện đó."""
    e = su_kien_quake()
    e["cum"] = [{"id": "usgs:b", "mag": 5.2, "gio": "2026-12-18T03:11:21Z"}]
    van = su_kien.van_ban_nguon(cfg, e)
    cau = su_kien.cau_vi_tri(e) + [t["cau"] for t in su_kien.so_the(e)]
    assert kiem_dinh.kiem_tra_du_kien(cau, van) == []
    assert "Kuril-Kamchatka" in van and "shallow earthquakes are shallower than 70" in van.lower() or "70 kilometers" in van
    sai = kiem_dinh.kiem_tra_du_kien(["The quake measured magnitude 6.1."], van)
    assert sai and sai[0]["loai"] == "so"


def test_tai_nen_loi_mang_khong_vo(cfg):
    def hong(url, c):
        raise OSError("mạng")
    assert su_kien.tai_nen(cfg, "quake", hong) == ""
    assert su_kien.tai_nen(cfg, "quake", lambda u, c: "x" * 5000) == "x" * 3500
