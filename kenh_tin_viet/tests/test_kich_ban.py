import pytest

from kenh_chung import giong_doc
from kenh_tin_viet import kich_ban, phat_am
from kenh_tin_viet.tests.conftest import BAI_MAU, tin_gia

CHINH = tin_gia(tieu_de="Phê duyệt Chiến lược Ngoại giao văn hóa đến năm 2035, tầm nhìn đến năm 2045")

CAU_TOT = [
    "Theo Báo Chính phủ, Thủ tướng Chính phủ Lê Minh Hưng đã ký quyết định phê duyệt Chiến lược Ngoại giao văn hóa đến năm 2035.",
    "Chiến lược đặt mục tiêu đưa văn hóa trở thành trụ cột của ngoại giao Việt Nam.",
    "Quyết định được ký vào chiều ngày 11/12 tại Hà Nội.",
    "Theo quyết định, đến năm 2035 có ít nhất 30 trung tâm văn hóa Việt Nam ở nước ngoài.",
    "Bộ Ngoại giao chủ trì phối hợp với Bộ Văn hóa, Thể thao và Du lịch để triển khai chiến lược.",
    "Kinh phí thực hiện lấy từ ngân sách nhà nước và nguồn xã hội hóa.",
    "Chiến lược có tầm nhìn đến năm 2045 nhằm nâng cao vị thế văn hóa Việt Nam trên trường quốc tế.",
    "Việc triển khai sẽ do Bộ Ngoại giao chủ trì cùng các cơ quan liên quan trong những năm tới.",
] 


def van_ban_llm(cau, tieu_de="Phê duyệt Chiến lược Ngoại giao văn hóa đến năm 2035"):
    return "TIEU_DE: " + tieu_de + "\n" + "\n".join(cau)


def mo_rong(cau):
    """Kéo dài mỗi câu bằng chữ có trong bài nguồn để đạt tối thiểu số từ."""
    them = " Chiến lược đặt mục tiêu đưa văn hóa trở thành trụ cột của ngoại giao Việt Nam."
    return [c[:-1] + "," + them.lower().replace("chiến", "chiến", 1) if i % 2 == 0 else c for i, c in enumerate(cau)]


def test_phan_tich_tieu_de_va_cau():
    td, cau = kich_ban.phan_tich("**TIÊU ĐỀ:** Một tiêu đề đủ dài để qua\n1. Câu thứ nhất khá dài. Câu thứ hai cũng dài.\n- Câu ba dài hơn.")
    assert td.startswith("Một tiêu đề") and len(cau) == 3


def test_lam_sach_bai_bo_tien_to_nguon():
    t = kich_ban.lam_sach_bai("Phê duyệt Chiến lược X (Chinhphu.vn) - Chiều 11/12, tại Hà Nội, Thủ tướng đã ký.")
    assert t.startswith("Chiều 11/12")


def test_kiem_hinh_thuc():
    td = "Phê duyệt Chiến lược Ngoại giao văn hóa đến năm 2035"
    loi = kich_ban.kiem_hinh_thuc(td, ["Chào bạn."] * 8, CHINH, "short")
    assert any("Theo Báo Chính phủ" in x for x in loi) and any("quá ngắn" in x for x in loi)
    assert any("Hán" in x for x in kich_ban.kiem_hinh_thuc(td, ["Theo Báo Chính phủ 你好 xin chào."] + ["x" * 30] * 8, CHINH, "short"))
    assert any("từ cấm" in x for x in kich_ban.kiem_hinh_thuc(td, ["Theo Báo Chính phủ, chắc chắn đúng."] + ["x " * 30] * 8, CHINH, "short"))


def sinh_tu_hang(*phan_hoi):
    ds = list(phan_hoi)
    nhat_ky = []

    def sinh(prompt, he_thong):
        nhat_ky.append(prompt)
        return ds.pop(0)
    sinh.nhat_ky = nhat_ky
    return sinh


def cau_dai():
    """8 câu, ~125 từ: vừa khoảng cho Short (80-165 từ, 6-10 câu) và bản tin dài (100-300 từ, 7-12 câu)."""
    return list(CAU_TOT)


def test_viet_dat_ngay_lan_dau(cfg):
    sinh = sinh_tu_hang(van_ban_llm(cau_dai()))
    kb = kich_ban.viet(cfg, CHINH, BAI_MAU, "short", 2026, sinh=sinh)
    assert kb["so_lan"] == 1 and len(kb["cau"]) == 8 and kb["cau"][0].startswith("Theo Báo Chính phủ")


def test_viet_lai_khi_bia_so_lieu_roi_dat(cfg):
    sai = list(cau_dai())
    sai[3] = "Theo quyết định, đến năm 2035 có ít nhất 77 trung tâm văn hóa Việt Nam ở nước ngoài."  # 77 không có trong bài
    sinh = sinh_tu_hang(van_ban_llm(sai), van_ban_llm(cau_dai()))
    kb = kich_ban.viet(cfg, CHINH, BAI_MAU, "short", 2026, sinh=sinh)
    assert kb["so_lan"] == 2
    assert "77" in sinh.nhat_ky[1]  # lời nhắc viết lại nêu đúng giá trị sai


def test_bo_tin_sau_hai_lan_viet_lai(cfg):
    sai = list(cau_dai())
    sai[1] = "Ông Nguyễn Văn Zeta cho biết chiến lược rất quan trọng."  # tên không có trong bài
    sinh = sinh_tu_hang(*[van_ban_llm(sai)] * 3)
    with pytest.raises(kich_ban.KhongViet) as e:
        kich_ban.viet(cfg, CHINH, BAI_MAU, "short", 2026, sinh=sinh)
    assert len(sinh.nhat_ky) == 3 and "zeta" in str(e.value).lower()


def test_ten_bao_va_kenh_duoc_mien_kiem(cfg):
    assert "Chính" in kich_ban.cho_phep(cfg, "Báo Chính phủ", 2026) and "2026" in kich_ban.cho_phep(cfg, "VTV", 2026)


def test_bang_phat_am_theo_yeu_cau():
    b = phat_am.bang()
    doc = lambda s: giong_doc.ap_dung_phat_am(s, b)  # noqa: E731
    assert doc("Theo VOH, TP.HCM có 25 km") == "Theo Vê Ô Hát, Thành phố Hồ Chí Minh có 25 ki lô mét"
    assert doc("Giá 3 USD") == "Giá 3 đô la Mỹ"
    assert doc("GDP tăng") == "Gi Đi Pi tăng"
    assert phat_am.bang({"giong": {"phat_am": {"VOH": "Vê Ô Hờ"}}})["VOH"] == "Vê Ô Hờ"


def test_bo_qua_bao_nham_chu_cai_don(cfg):
    bai = BAI_MAU + " Cầu Bà Lương trên tuyến Quốc lộ 19C bị xói lở."
    cau = cau_dai()
    cau[1] = "Cầu Bà Lương trên tuyến Quốc lộ 19C bị xói lở."
    kb = kich_ban.viet(cfg, CHINH, bai, "short", 2026, sinh=lambda p, h: van_ban_llm(cau))
    assert kb["so_lan"] == 1
