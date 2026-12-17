import json
from pathlib import Path

from PIL import Image

from kenh_chung import cau_hinh
from kenh_tin_viet import ban_do, do_hoa, dung


def test_du_lieu_ban_do_la_ranh_gioi_viet_nam():
    d = json.loads(ban_do.DUONG_DU_LIEU.read_text("utf-8"))
    assert set(d) >= {"VNM", "LAO", "KHM", "CHN"} and len(d["VNM"]) >= 5
    xs = [p[0] for v in d["VNM"] for p in v]
    ys = [p[1] for v in d["VNM"] for p in v]
    assert 102 < min(xs) < 103 and 109 < max(xs) < 110 and 8 < min(ys) < 9 and 23 < max(ys) < 24


def test_tim_dia_danh():
    assert ban_do.tim_dia_danh("Gia Lai đề nghị Trung ương hỗ trợ")[0] == "Gia Lai"
    assert ban_do.tim_dia_danh("TP. Hồ Chí Minh giảm giá nhà")[0] == "Thành phố Hồ Chí Minh"
    assert ban_do.tim_dia_danh("Nền kinh tế tăng trưởng") is None
    ten, (vi, kinh) = ban_do.tim_dia_danh("Cao tốc Cần Thơ - Cà Mau", uu_tien="Cần Thơ")
    assert ten == "Cần Thơ" and 9 < vi < 11 and 105 < kinh < 106


def test_ve_ban_do_dung_kich_thuoc(tmp_path, cfg):
    p = ban_do.ve("Hà Nội", (21.03, 105.85), 1040, 840, cau_hinh.duong_font(cfg),
                  {"nen": (10, 18, 36), "vien": (255, 200, 110), "vn": (30, 52, 92), "nhan": (255, 200, 110)}, tmp_path / "b.jpg")
    assert Image.open(p).size == (1040, 840)


def test_tim_so_lieu_va_chuyen_muc():
    so = do_hoa.tim_so_lieu(["Chiều ngày 11/12, tại Hà Nội.", "Dự án có tổng vốn 1.500 tỷ đồng, hoàn thành năm 2028."])
    assert so and so[0] == "1.500 tỷ đồng"
    so = do_hoa.tim_so_lieu(["Đợt mưa lũ đã gây thiệt hại hơn 182 tỷ đồng.", "Có 3.327 hộ dân bị ngập, giao thông thiệt hại 41,5 tỷ đồng."])
    assert so[0] == "hơn 182 tỷ đồng"                       # số của sự việc chính (xuất hiện sớm) thắng số chi tiết
    so = do_hoa.tim_so_lieu(["Phân công soạn thảo 103 văn bản quy định chi tiết thi hành 37 luật."])
    assert so and so[0].startswith("103")
    assert do_hoa.tim_so_lieu(["Chiều ngày 11 tháng 12 năm 2026 tại Hà Nội."]) is None
    assert do_hoa.tim_so_lieu(["Quyết định số 2427/QĐ-TTg ngày 11/12/2026."]) is None   # mã văn bản, ngày tháng không phải số liệu
    assert do_hoa.chuyen_muc("Bão số 9 gây mưa lớn") == "THỜI TIẾT"
    assert do_hoa.chuyen_muc("Giá vàng và lãi suất tăng") == "KINH TẾ"
    assert do_hoa.chuyen_muc("Hôm nay cả nhà đi chơi") == "THỜI SỰ"


def test_cac_the_dung_khung(tmp_path, cfg):
    font, mau = cau_hinh.duong_font(cfg), dung.mau_do_hoa(cfg)
    for khung, (w, h) in dung.CO_HINH.items():
        a = do_hoa.the_tieu_de("KINH TẾ", "Phê duyệt Chiến lược Ngoại giao văn hóa đến năm 2035, tầm nhìn đến năm 2045", w, h, font, mau, tmp_path / f"{khung}a.jpg")
        b = do_hoa.the_so_lieu("1.500 tỷ đồng", "vốn đầu tư cho dự án", w, h, font, mau, tmp_path / f"{khung}b.jpg")
        c = do_hoa.the_y_chinh("PHÁP LUẬT", ["Ý một khá ngắn gọn", "Ý hai cũng ngắn gọn"], w, h, font, mau, tmp_path / f"{khung}c.jpg")
        d = do_hoa.the_chuyen_muc("THỜI TIẾT", "Tin ngày 11/12/2026", w, h, font, mau, tmp_path / f"{khung}d.jpg")
        for p in (a, b, c, d):
            assert Image.open(p).size == (w, h)
    assert dung.CO_HINH["short"] == (1040, 840) and dung.CO_HINH["dai"] == (1920, 1080)


def test_chia_deu():
    assert dung.chia_deu(9, 4) == [3, 2, 2, 2] and sum(dung.chia_deu(10, 3)) == 10 and dung.chia_deu(2, 5) == [1, 1]


def test_ban_do_co_hoang_sa_truong_sa(tmp_path, cfg, monkeypatch):
    """Mọi bản đồ Việt Nam phải có nhãn và chấm hai quần đảo Hoàng Sa, Trường Sa, nằm trong khung bản đồ."""
    from PIL import ImageDraw
    nhan = []
    goc = ImageDraw.ImageDraw.text
    monkeypatch.setattr(ImageDraw.ImageDraw, "text", lambda self, xy, t, *a, **k: (nhan.append(t), goc(self, xy, t, *a, **k))[1])
    ban_do.ve("Gia Lai", (13.98, 108.0), 1040, 840, cau_hinh.duong_font(cfg),
              {"nen": (10, 18, 36), "vien": (255, 200, 110), "vn": (30, 52, 92), "nhan": (255, 200, 110)}, tmp_path / "b.jpg")
    assert "Quần đảo Hoàng Sa" in nhan and "Quần đảo Trường Sa" in nhan
    ten = {t: dao for t, dao, _ in ban_do.QUAN_DAO}
    assert all(15.5 <= la <= 17 and 111 <= lo <= 113 for la, lo in ten["Quần đảo Hoàng Sa"])
    assert all(8.5 <= la <= 11.6 and 111.5 <= lo <= 116.1 for la, lo in ten["Quần đảo Trường Sa"])
    assert ban_do.KHUNG[2] >= 116.5 and ban_do.KHUNG[1] <= 8.0


def test_nhan_so_lieu_la_cum_hoan_chinh():
    for cau in (["Văn phòng Chủ tịch nước tổ chức họp báo công bố Lệnh của Chủ tịch nước đối với 19 luật."],
                ["Đợt mưa lũ cuối tháng 11 và đầu tháng 12 đã gây thiệt hại hơn 182 tỷ đồng tại tỉnh Gia Lai."],
                ["Trong tháng 11, thâm hụt ngân sách liên bang Mỹ tăng lên 182,6 tỷ USD."]):
        so, nhan = do_hoa.tim_so_lieu(cau)
        assert not nhan.startswith(("…", "...")) and "…" not in nhan and len(nhan.split()) >= 1
        assert nhan[0].isupper() and nhan.split()[-1].lower() not in do_hoa._DUOI_BO


def test_anh_commons_chi_nhan_dung_dia_danh():
    assert dung.dung_dia_danh("Gia Lai, Việt Nam 02.jpg", "Gia Lai")
    assert not dung.dung_dia_danh("Biển Hồ - Pleiku, Gia Lai, Việt Nam (cropped).jpg", "Gia Lai")   # nêu thêm địa điểm khác
    assert not dung.dung_dia_danh("Hà Nội street.jpg", "Gia Lai")


def test_tim_chat_khong_nham_ten_rieng():
    assert ban_do.tim_chat("Dự án tại tỉnh Gia Lai khởi công") == "Gia Lai"
    assert ban_do.tim_chat("Mưa lớn ở TP.HCM chiều nay") in ("TP.HCM", "Thành phố Hồ Chí Minh")
    assert ban_do.tim_chat("Khu vực châu Á - Thái Bình Dương") is None
    assert ban_do.tim_chat("Ông Nguyễn Quang Vinh cho biết") is None
    assert ban_do.tim_chat("Đó là niềm vinh dự lớn") is None
    assert ban_do.tim_chat("Một trạm đặt tại Công viên Hội An, phường Hạc Thành") is None


def test_ban_do_chi_chi_dia_phuong_cua_tin(tmp_path, cfg):
    tin = {"id": "x", "tieu_de": "Thanh Hóa thử nghiệm trạm tự phục vụ",
           "cau": ["Mở đầu tin.", "Đoàn công tác từ Hà Nội đã đến khảo sát mô hình này.", "Mô hình được nhân rộng ở Thanh Hóa trong năm nay."]}
    ch = dung.canh_dong(tin, "short", tmp_path / "h", cfg)
    assert [c["dong"].get("ten") for c in ch] == [None, None, "Thanh Hóa"]


def test_nhan_gon_khong_cut_nghia():
    ng = lambda c: do_hoa.nhan_gon(c, *do_hoa.tim_so_lieu([c]))
    assert ng("Đến nay, hơn 700 hộ đã xây xong nhà.") == ("hơn 700 hộ", "")
    assert ng("Mức độ tìm kiếm về du lịch Việt Nam tại các thị trường mục tiêu cần tăng 35%.")[1] == ""
    assert ng("Con số này nằm trong chỉ tiêu 181.257 căn mà Chính phủ giao cho thành phố.") == ("181.257 căn", "")
    assert do_hoa.chuyen_muc("Rà soát chương trình giáo dục phổ thông: giảm hơn 10% yêu cầu cần đạt") == "GIÁO DỤC"
    assert ng("Tổng kinh phí là 500 tỷ đồng.")[0] == "500 tỷ đồng"


def test_chu_thumbnail_do_hoa():
    from kenh_tin_viet import kenh
    assert kenh.chu_do_hoa("Nghệ An hỗ trợ tới 250 triệu đồng cho hộ rời vùng sạt lở") == ("250 triệu đồng", "Nghệ An hỗ trợ")


def test_ve_nen_ban_do_du_hai_quan_dao_trong_khung(tmp_path, cfg):
    from kenh_chung import cau_hinh
    mau = {"nen": (12, 22, 48), "vien": (255, 205, 90), "vn": (34, 58, 104)}
    for rong, cao in ((1080, 1920), (1920, 1080)):
        p, px = ban_do.ve_nen(rong, cao, cau_hinh.duong_font(cfg), mau, tmp_path / f"{rong}.png", k=1.0)
        W, H = Image.open(p).size
        for _, dao, _ in ban_do.QUAN_DAO:
            for la, lo in dao:
                x, y = px(la, lo)
                assert 0 < x < W and 0 < y < H


def test_canh_dong_khop_tung_cau(tmp_path, cfg):
    tin = {"id": "x", "tieu_de": "Gia Lai hỗ trợ 500 tỷ đồng cho vùng lũ",
           "cau": ["Theo Báo Chính phủ, tỉnh hỗ trợ người dân vùng lũ.", "Tổng kinh phí là 500 tỷ đồng.",
                   "Nhiều xã ở Gia Lai bị ngập sâu trong ba ngày qua.", "Mưa lớn còn kéo dài."]}
    ch = dung.canh_dong(tin, "short", tmp_path / "h", cfg)
    assert [c["dong"]["loai"] for c in ch] == ["mo_dau", "so_lieu", "ban_do", "cau_lon"]
    assert [c["cau"][0] for c in ch] == tin["cau"]
