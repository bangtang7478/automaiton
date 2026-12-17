from kenh_chung.kiem_dinh import kiem_tra_du_kien as kt

NGUON_EN = ("NASA's Europa Clipper launched on October 14, 2024. The probe weighs 6,065 kg and will travel 1.8 billion "
            "miles to Jupiter. Dr. Jane Smith said two thousand people worked on it. About 5 million visitors came.")
NGUON_VI = "Hà Nội, ngày 10 tháng 12 năm 2025, có 1.000 người Việt Nam dự lễ. Ông Nguyễn Văn An phát biểu. Giá 2,5 triệu đồng."


def loai(loi):
    return {(x["loai"], x["gia_tri"]) for x in loi}


def test_dung_het():
    kb = ("NASA launched Europa Clipper on 14 October 2024. It weighs 6065 kg and will travel 1,800,000,000 miles. "
          "Jane Smith said 2000 people worked on it, and 5,000,000 visitors came.")
    assert kt(kb, NGUON_EN) == []


def test_sai_so_ngay_ten():
    loi = kt("Europa Clipper left on October 15. It weighs 6070 kg. Mars Rover found Zorgon.", NGUON_EN)
    ls = loai(loi)
    assert ("so", "6070") in ls and any(x["loai"] == "ngay" for x in loi)
    assert ("ten", "zorgon") in ls


def test_so_bang_chu_va_dinh_dang():
    assert kt("One thousand people and two thousand dogs.", "There were 1,000 people and 2000 dogs.") == []
    assert kt("There were two thousand people.", "There were 3000 people.")[0]["loai"] == "so"
    assert kt("It cost 2.5 million dollars.", "It cost $2,500,000.") == []
    assert kt("Có 1000 người.", "Có 1.000 người.") == []
    assert kt("Giá 2,5 triệu.", "Giá 2,5 triệu đồng.") == []
    assert kt("Giá 2.500.000 đồng.", "Giá 2,5 triệu đồng.") == []


def test_ngay_nhieu_dang():
    assert kt("Sự kiện diễn ra ngày 10/12.", NGUON_VI) == []
    assert kt("The event was on December 10.", NGUON_VI) == []
    assert kt("On 10 December 2025, crowds gathered.", NGUON_VI) == []
    assert kt("Sự kiện diễn ra ngày 11/12.", NGUON_VI)[0]["loai"] == "ngay"


def test_ten_rieng_vi_khong_dau_va_bien_the():
    assert kt("Ông Nguyễn Văn An đến Hà Nội.", NGUON_VI) == []
    assert kt("Ong Nguyen Van An den Ha Noi.", NGUON_VI) == []
    loi = kt("Ông Trần Hùng đến Đà Nẵng.", NGUON_VI)
    assert {x["gia_tri"] for x in loi if x["loai"] == "ten"} >= {"tran", "hung", "da", "nang"}
    assert kt("The Chinese ambassador spoke.", "China sent its ambassador, who spoke.") == []


def test_dau_cau_khong_bi_tinh_la_ten():
    assert kt("The probe is huge. Scientists were amazed.", "the probe was huge, scientists amazed") == []


def test_cho_phep_va_cau_truc():
    assert kt({"tieu_de": "Kênh Thử 2026", "cau": ["Hello."]}, "hello", cho_phep=["Kênh", "Thử", "2026"]) == []
    assert kt(["He said 77."], "no numbers here")[0]["gia_tri"] == "77"


def test_so_huu_cach_ket_thuc_bang_s():
    from kenh_chung import kiem_dinh
    assert kiem_dinh.kiem_tra_du_kien(["Today we look at helicopters for Mars."], "Helicopters will drop into Mars' atmosphere today.") == []
