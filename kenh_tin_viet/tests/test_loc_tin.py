from datetime import datetime, timezone

from kenh_tin_viet import loc_tin
from kenh_tin_viet.tests.conftest import tin_gia

BAY = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)


def tg(*a, **k):
    return tin_gia(*a, bay=BAY, **k)


def test_bo_tin_don_hinh_su_nguoi_noi_tieng():
    assert "tin đồn" in loc_tin.ly_do_bo(tg(tieu_de="Rộ tin đồn tăng giá điện từ tháng sau trên mạng"))
    assert "hình sự" in loc_tin.ly_do_bo(tg(tieu_de="Bắt tạm giam nghi phạm trong vụ án ở Hà Nội"))
    assert "người nổi tiếng" in loc_tin.ly_do_bo(tg(tieu_de="Ca sĩ nổi tiếng lộ ảnh hẹn hò bạn gái mới"))
    assert "video" in loc_tin.ly_do_bo(tg(tieu_de="[Video] Tiêu điểm 11/12: nâng tầm vị thế Việt Nam"))
    assert loc_tin.ly_do_bo(tg(tieu_de="Phê duyệt Chiến lược Ngoại giao văn hóa đến năm 2035")) is None


def test_quy_tac_nguon_co_quan_mot_nguon_la_du():
    c = [tg("vtv", "co_quan", "Chính phủ phê duyệt Chiến lược Ngoại giao văn hóa đến năm 2035", nguon_ten="VTV", doc="VTV")]
    assert loc_tin.dat_quy_tac_nguon(c)


def test_bao_lon_can_hai_nguon_cung_su_viec():
    a = tg("tuoitre", "bao_lon", "Hà Nội dự kiến xây dựng thêm 3 tuyến metro mới vào năm 2030", nguon_ten="Tuổi Trẻ")
    b = tg("thanhnien", "bao_lon", "Hà Nội dự kiến xây thêm 3 tuyến metro mới trước năm 2030", nguon_ten="Thanh Niên")
    c = tg("dantri", "bao_lon", "Giá cà phê xuất khẩu tăng mạnh trong quý này", nguon_ten="Dân Trí")
    ket = loc_tin.chon_ung_vien([a, b, c], BAY)
    assert len(ket) == 1 and {t["ma_nguon"] for t in ket[0]["cum"]} == {"tuoitre", "thanhnien"}
    # một báo lớn đứng một mình bị loại
    assert loc_tin.chon_ung_vien([a, c], BAY) == []
    # cùng một báo đăng hai bài không tính là hai nguồn
    a2 = tg("tuoitre", "bao_lon", "Hà Nội dự kiến xây thêm 3 tuyến metro mới trước năm 2030", nguon_ten="Tuổi Trẻ")
    assert loc_tin.chon_ung_vien([a, a2], BAY) == []


def test_gom_cum_khong_nhap_hai_su_viec_khac_nhau():
    a = tg("baochinhphu", tieu_de="Thủ tướng dự Ngày hội Khởi nghiệp sáng tạo quốc gia")
    b = tg("vtv", tieu_de="Thủ tướng tiếp Phó Thủ tướng Nga về hợp tác năng lượng", nguon_ten="VTV", doc="VTV")
    assert len(loc_tin.gom_cum([a, b])) == 2


def test_chong_trung_va_xep_theo_diem():
    nong = tg("baochinhphu", tieu_de="Bão số 9 đổ bộ miền Trung, hàng nghìn hộ phải sơ tán")
    thuong = tg("vtv", tieu_de="Khai mạc triển lãm ảnh về di sản ở Hà Nội", nguon_ten="VTV", doc="VTV")
    da = {nong["url"]}
    ket = loc_tin.chon_ung_vien([nong, thuong], BAY, da_dung=lambda td, url: url in da)
    assert [u["chinh"]["ma_nguon"] for u in ket] == ["vtv"]
    ket = loc_tin.chon_ung_vien([nong, thuong], BAY)
    assert ket[0]["chinh"] is nong and ket[0]["diem"] > ket[1]["diem"]


def test_tin_chinh_uu_tien_co_quan():
    a = tg("tuoitre", "bao_lon", "Hà Nội xây thêm 3 tuyến metro mới đến năm 2030", gio_truoc=5, nguon_ten="Tuổi Trẻ")
    b = tg("vietnamplus", "co_quan", "Hà Nội xây thêm 3 tuyến metro mới đến năm 2030", gio_truoc=1, nguon_ten="VietnamPlus")
    assert loc_tin.tin_chinh([a, b]) is b


def test_diem_tin_nong_cao_hon_tin_thuong():
    nong = tg("baochinhphu", tieu_de="Bão số 9 đổ bộ miền Trung, hàng nghìn hộ dân phải sơ tán khẩn cấp")
    thuong = tg("vtv", tieu_de="Khai mạc triển lãm ảnh về di sản văn hóa ở Hà Nội", nguon_ten="VTV", doc="VTV")
    assert loc_tin.cham_diem([nong], BAY) >= 11 > loc_tin.cham_diem([thuong], BAY)   # ngưỡng Short trong cau_hinh.toml


def test_tin_le_tan_diem_thap_hon():
    bay = datetime(2026, 12, 17, 6, tzinfo=timezone.utc)
    t = lambda td: [{"tieu_de": td, "tom_tat": "", "loai": "co_quan", "ma_nguon": "x", "ngay": "2026-12-17T05:00:00Z", "url": "u"}]
    from kenh_tin_viet import loc_tin as lt
    assert lt.cham_diem(t("Điện mừng kỷ niệm Quốc khánh Vương quốc Bhutan"), bay) < 0 < lt.cham_diem(t("Nghệ An hỗ trợ tái định cư"), bay)
