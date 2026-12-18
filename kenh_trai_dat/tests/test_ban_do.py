from PIL import Image

from kenh_trai_dat import ban_do
from .ham import su_kien_quake


def test_phep_chieu_hai_chieu():
    kh = ban_do.khung_quanh(35.7, 139.7, 1000, 800, 40.0)
    x, y = kh.px(139.7, 35.7)
    assert (round(x), round(y)) == (500, 400)                         # điểm nằm đúng tâm khung
    lon, lat = kh.nguoc(*kh.px(150.0, 20.0))
    assert abs(lon - 150.0) < 1e-6 and abs(lat - 20.0) < 1e-6
    assert kh.px(140.7, 35.7)[0] > x and kh.px(139.7, 36.7)[1] < y     # đông -> phải, bắc -> lên


def test_cham_dat_dung_toa_do(cfg, tmp_path):
    """Chấm đặt ở trong đất liền thì điểm ảnh là màu đất; đặt giữa biển thì là màu biển (kiểm độc lập với phép chiếu)."""
    mau = ban_do.mau_ban_do(cfg)
    dat = su_kien_quake("usgs:dat", 5.4, "74 km ENE of Dingxi, China", lat=35.844, lon=105.37)         # trong đất liền Trung Quốc
    png, diem, r = ban_do.ve_su_kien(dat, 960, 540, cfg, tmp_path / "dat.png")
    im = Image.open(png).convert("RGB")
    assert im.size == (1920, 1080) and (round(diem[0]), round(diem[1])) == (960, 540)
    # vòng tròn nằm đè lên đất: lấy mẫu ở ngoài vòng (cùng vĩ độ, lệch 2.2 bán kính) để thấy màu nền thật
    x_ngoai = int(diem[0] + r * 2.2)
    assert im.getpixel((x_ngoai, int(diem[1]))) == mau["dat"]
    bien = su_kien_quake("usgs:bien", 5.4, "mid-ocean", lat=-35.0, lon=-120.0)                          # giữa Thái Bình Dương
    png2, d2, r2 = ban_do.ve_su_kien(bien, 960, 540, cfg, tmp_path / "bien.png")
    assert Image.open(png2).convert("RGB").getpixel((int(d2[0] + r2 * 2.2), int(d2[1]))) == mau["bien"]


def test_vong_theo_do_lon_va_dung_tam(cfg, tmp_path):
    a = su_kien_quake(mag=5.0)
    b = su_kien_quake(mag=7.0)
    assert ban_do.ban_kinh_do(b) > ban_do.ban_kinh_do(a) > 0
    png, diem, r = ban_do.ve_su_kien(a, 640, 360, cfg, tmp_path / "a.png")
    im = Image.open(png).convert("RGB")
    mau = ban_do.mau_ban_do(cfg)
    # điểm trên đường viền vòng (cùng hàng với tâm, cách tâm đúng r) mang màu nhấn; tâm vòng là bên trong vòng
    vien = im.getpixel((int(diem[0] + r), int(diem[1])))
    assert max(abs(vien[i] - mau["nhan"][i]) for i in range(3)) < 80
    ngoai = im.getpixel((int(diem[0] + r * 1.6), int(diem[1])))
    assert ngoai != vien


def test_tong_quan_danh_so(cfg, tmp_path):
    ds = [su_kien_quake(), su_kien_quake("usgs:b", 5.1, "80 km N of Ruteng, Indonesia", lat=-7.88, lon=120.36)]
    png = ban_do.ve_tong_quan(ds, cfg, tmp_path / "tq.png", 960, 540)
    assert Image.open(png).size == (960, 540)
    kh = ban_do.khung_tong_quan(ds, 960, 540)
    xs = [kh.px(e["lon"], e["lat"]) for e in ds]
    for x, y in xs:                                   # 164E và 120E đều trong 75% giữa khung
        assert 960 * 0.12 < x < 960 * 0.88 and 0 < y < 540
    assert xs[0][0] > xs[1][0]                        # 164E nằm bên phải 120E
    lon, lat = kh.nguoc(*xs[0])
    assert abs(lon - 163.9563) < 1e-6 and abs(lat - 59.3649) < 1e-6
    im = Image.open(png).convert("RGB")
    mau = ban_do.mau_ban_do(cfg)
    for x, y in xs:                                   # mỗi sự kiện có chấm riêng (màu chữ ở tâm) tại đúng pixel
        assert im.getpixel((round(x), round(y))) == mau["chu"]


def test_tong_quan_qua_kinh_tuyen_180(cfg, tmp_path):
    ds = [su_kien_quake(lon=179.0, lat=-20.0), su_kien_quake("usgs:b", lon=-178.0, lat=-15.0), su_kien_quake("usgs:c", lon=165.0, lat=-10.0)]
    kh = ban_do.khung_tong_quan(ds, 1920, 1080)
    assert abs(abs(kh.lon0) - 172.5) < 15 or abs(kh.lon0) > 165
    png = ban_do.ve_tong_quan(ds, cfg, tmp_path / "t.png")
    im = Image.open(png).convert("RGB")
    mau = ban_do.mau_ban_do(cfg)
    for e in ds:
        lon = kh.lon0 + ((e["lon"] - kh.lon0 + 180) % 360) - 180
        x, y = kh.px(lon, e["lat"])
        assert 0.1 * 1920 < x < 0.9 * 1920 and im.getpixel((round(x), round(y))) == mau["chu"]
