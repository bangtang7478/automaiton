"""Test kich_ban mới với Ollama GIẢ (không gọi mạng)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

GOC = Path(__file__).resolve().parents[2]
if str(GOC) not in sys.path:
    sys.path.insert(0, str(GOC))

from kenh_audio import cau_hinh, kich_ban  # noqa: E402

TOT = "Bị Chồng Và Em Gái Phản Bội Đến Chết, Tôi Trùng Sinh Về Ngày Cưới Và Lật Ngược Ván Cờ"
DY_PHOI = {"phoi": {"moc_quay_ve": "ngày cưới"}}


@pytest.fixture
def cfg(tmp_path):
    c = cau_hinh.doc()
    c["_goc"] = str(tmp_path)
    c["chung"]["thu_muc_du_lieu"] = "du_lieu"
    c["kich_ban"]["so_chuong"] = 4
    c["kich_ban"]["so_tu_moi_chuong"] = 40
    return c


def test_chon_tieu_de_loai_xau_chon_tot():
    kq = kich_ban._chon_tieu_de(["Sống Lại Tăng Tuổi", "Trùng Sinh Cuộc Đời Mới Thành Công", TOT], DY_PHOI)
    assert kq == TOT


def test_chon_tieu_de_loai_chu_la_va_lap_tu():
    xau = ["Trùng Sinh Về Ngày Cưới, Cô Quyết 复仇 Tất Cả Những Kẻ Hại Mình",
           "Trùng Sinh Về Ngày Cưới, Cô Quyết Quyết Vạch Mặt Kẻ Phản Bội Mình",
           "Trùng Sinh Về Ngày Cưới Cô Quyết Vạch Mặt Kẻ Phản Bội Mình Ngay"]  # thiếu dấu phẩy
    assert kich_ban._chon_tieu_de(xau, DY_PHOI) != xau[0]
    assert kich_ban._chon_tieu_de(xau, DY_PHOI).startswith("Trùng Sinh Về Ngày Cưới, Cô Quyết Viết Lại")


def test_chon_tieu_de_trung_lich_su():
    ls = [{"tieu_de": TOT}]
    kq = kich_ban._chon_tieu_de([TOT], DY_PHOI, ls)
    assert kq != TOT and "Ngày Cưới" in kq


def test_chon_tieu_de_diem_cao_hon_thang():
    a = "Sống Lại Một Lần Nữa, Cô Gái Trẻ Đi Làm Việc Nhà Mỗi Ngày Thật Chăm Chỉ"
    b = "Bị Bỏ Rơi Đến Chết, Cô Gái Sống Lại Ngày Cưới Và Quyết Vạch Mặt Kẻ Phản Bội"
    assert kich_ban._chon_tieu_de([a, b], DY_PHOI) == b


def test_tieu_de_du_phong_chua_moc_va_title_case():
    dy = {"phoi": {"moc_quay_ve": "năm 1995"}}
    kq = kich_ban._chon_tieu_de(["Sống Lại Tăng Tuổi"], dy)
    assert kq == "Trùng Sinh Về Năm 1995, Cô Quyết Viết Lại Số Phận Của Mình"
    assert all(w[0].isupper() or w[0].isdigit() for w in kq.replace(",", "").split())
    dy2 = {"phoi": {"moc_quay_ve": "ngày cưới"}, "vai_chinh": "cô con dâu", "hanh_dong": "không để ai chà đạp mình nữa"}
    kq2 = kich_ban._chon_tieu_de([], dy2)
    assert kq2 == "Trùng Sinh Về Ngày Cưới, Cô Con Dâu Quyết Không Để Ai Chà Đạp Mình Nữa"


def test_chuan_hoa_title_case_khong_hong_dau():
    assert kich_ban._chuan_hoa_tieu_de('  "trùng  sinh về ĐÊM mưa" ') == "Trùng Sinh Về Đêm Mưa"


def test_thumbnail_chu():
    assert kich_ban._thumbnail_chu("năm 18 tuổi", "Sống Lại Năm 18 Tuổi, Cô Quyết...") == "SỐNG LẠI TUỔI 18"
    assert kich_ban._thumbnail_chu("năm 18 tuổi", "Bị Phản Bội, Tôi Trùng Sinh Về Năm 18 Tuổi") == "TRÙNG SINH TUỔI 18"
    assert kich_ban._thumbnail_chu("năm 1995", "Trùng Sinh Về Năm 1995, ...") == "TRÙNG SINH NĂM 1995"
    assert kich_ban._rut_gon_moc("đêm trước ngày cưới") == "TRƯỚC NGÀY CƯỚI"
    assert kich_ban._rut_gon_moc("ngày nhận giấy báo đại học") == "NGÀY NHẬP HỌC"
    for m in cau_hinh.doc()["kich_ban"]["phoi"]["moc_quay_ve"]:
        assert m in kich_ban.RUT_GON_MOC


def test_moc_la_lay_3_tu_cuoi():
    assert kich_ban._rut_gon_moc("sau đêm bão lớn ấy") == "BÃO LỚN ẤY"


def test_thumbnail_phu_chon_va_du_phong():
    chu = "TRÙNG SINH TUỔI 18"
    assert kich_ban._chon_thumbnail_phu(["Hỏng", "CẢ NHÀ CHỒNG CHẾT LẶNG", "QUYẾT KHÔNG ĐỂ MẸ KHÓC"], chu) == "CẢ NHÀ CHỒNG CHẾT LẶNG"
    assert kich_ban._chon_thumbnail_phu(["TRÙNG SINH TUỔI 18 LẠI", "HELLO WORLD NOW", "复仇 CHO MẸ NÀY", ""], chu) == "LẦN NÀY TÔI SẼ KHÁC"
    assert kich_ban._chon_thumbnail_phu(None, chu) == "LẦN NÀY TÔI SẼ KHÁC"


def test_khung_12_co_ve_8_chuong():
    assert len(kich_ban.KHUNG_12) == 12
    assert kich_ban.khung_theo_so_chuong(12) == kich_ban.KHUNG_12
    k8 = kich_ban.khung_theo_so_chuong(8)
    assert len(k8) == 8
    assert k8[0] == kich_ban.KHUNG_12[0] and k8[-1] == kich_ban.KHUNG_12[11]
    chi_so = [kich_ban._chi_so_nhip(i, 8) for i in range(8)]
    assert chi_so == sorted(chi_so) and len(set(chi_so)) == 8
    assert kich_ban._chuong_cua_nhip(8, 7) in (4, 5)
    assert kich_ban._chuong_cua_nhip(12, 7) == 7


def test_bo_lap():
    cu = ["Mưa rơi trên mái tôn suốt đêm, bà Lan ngồi bên bếp lửa nhìn ra ngoài sân tối om."]
    moi = ["Mưa rơi trên mái tôn suốt đêm, bà Lan ngồi bên bếp lửa nhìn ra ngoài sân tối om!",
           "Sáng hôm sau, Minh dậy sớm ra chợ huyện bán những mớ rau mới hái còn đẫm sương.",
           "Sáng hôm sau, Minh dậy sớm ra chợ huyện bán những mớ rau mới hái còn đẫm sương.",
           '"Mẹ!"']
    assert kich_ban._bo_lap(moi, cu) == [moi[1], '"Mẹ!"']


# ---------------------------------------------------------------- Ollama giả

def _dan_y_json(n=4, **them):
    d = {"y_tuong": "cô gái sống lại vạch mặt kẻ phản bội", "gioi_thieu": "Một câu chuyện cảm động.",
         "boi_canh": "Hải Dương, 2005", "nhan_vat": [{"ten": "Lan", "vai": "chính", "tinh_cach": "mạnh mẽ"}],
         "vai_chinh": "Cô Con Dâu", "hanh_dong": "Không Để Ai Chà Đạp Mình Nữa",
         "tieu_de_ung_vien": ["Sống Lại Tăng Tuổi", TOT],
         "thumbnail_phu_ung_vien": ["CẢ NHÀ CHỒNG CHẾT LẶNG", "x", "y"],
         "anh_nhan_vat": "A young Vietnamese woman crying in the rain",
         "chuong": [{"ten": f"Tên {i}", "tom_tat": f"Tóm tắt chương {i}", "canh_dinh": f"Cảnh {i}", "moc_cuoi": f"Móc {i}"}
                    for i in range(1, n + 1)]}
    d.update(them)
    return d


class OllamaGia:
    def __init__(self, nhap, ban_b=None):
        self.nhap, self.ban_b, self.lenh = nhap, ban_b, []

    def __call__(self, cfg, url, he_thong, cau_hoi, json_mode=False, so_token=3500):
        self.lenh.append((he_thong, cau_hoi))
        if json_mode and he_thong == kich_ban.HE_THONG_BIEN_TAP:
            return self.ban_b if isinstance(self.ban_b, str) else json.dumps(self.ban_b, ensure_ascii=False)
        if json_mode:
            return json.dumps(self.nhap, ensure_ascii=False)
        if "tóm tắt" in he_thong.lower():
            return "Lan đã sống lại và đang nắm trong tay bằng chứng, kẻ xấu đang tính kế hại cô."
        return "Mưa gõ lộp độp trên mái tôn.\n\n" + "Lan siết chặt bàn tay run run, nhìn thẳng vào mắt bà ta và nói rất chậm rãi từng lời một.\n\n" * 3


def test_buoc_b_json_hong_giu_ban_a(cfg, monkeypatch):
    nhap = _dan_y_json()
    gia = OllamaGia(nhap, ban_b="{không phải json")
    monkeypatch.setattr(kich_ban, "_hoi", gia)
    dy = kich_ban._lap_dan_y(cfg, "http://x", "hướng chung", [], {"moc_quay_ve": "ngày cưới"})
    assert [c["ten"] for c in dy["chuong"]] == [c["ten"] for c in nhap["chuong"]]
    assert dy["tieu_de"] == TOT
    assert dy["thumbnail_chu"] == "TRÙNG SINH NGÀY CƯỚI"
    assert dy["thumbnail_phu"] == "CẢ NHÀ CHỒNG CHẾT LẶNG"
    assert dy["dan_y_nhap"]["chuong"][0]["canh_dinh"] == "Cảnh 1"


def test_buoc_b_thieu_chuong_hoac_mat_truong_giu_ban_a(cfg, monkeypatch):
    nhap = _dan_y_json()
    thieu = _dan_y_json(n=3)
    mat = _dan_y_json()
    del mat["chuong"][2]["moc_cuoi"]
    for b in (thieu, mat):
        monkeypatch.setattr(kich_ban, "_hoi", OllamaGia(nhap, ban_b=b))
        dy = kich_ban._lap_dan_y(cfg, "http://x", "g", [], {})
        assert len(dy["chuong"]) == 4 and dy["chuong"][2]["moc_cuoi"] == "Móc 3"


def test_buoc_b_tot_duoc_dung(cfg, monkeypatch):
    nhap = _dan_y_json()
    b = _dan_y_json()
    b["chuong"][0]["tom_tat"] = "Đã biên tập"
    monkeypatch.setattr(kich_ban, "_hoi", OllamaGia(nhap, ban_b=b))
    dy = kich_ban._lap_dan_y(cfg, "http://x", "g", [], {})
    assert dy["chuong"][0]["tom_tat"] == "Đã biên tập"
    assert dy["dan_y_nhap"]["chuong"][0]["tom_tat"] == "Tóm tắt chương 1"


def test_phoi_tranh_trung_5_truyen_gan_nhat(cfg):
    ds = cfg["kich_ban"]["phoi"]["moc_quay_ve"]
    ls = [{"phoi": {"moc_quay_ve": m}} for m in ds[:5]]
    for _ in range(30):
        assert kich_ban._chon_phoi(cfg, ls)["moc_quay_ve"] not in ds[:5]
    assert set(kich_ban._chon_phoi(cfg, []).keys()) == {"moc_quay_ve", "noi_dau_kiep_truoc", "ke_phan_dien", "loi_the", "bi_mat"}


KHOA = {"ma", "tieu_de", "mo_ta", "the", "thumbnail_chu", "thumbnail_phu", "anh_nhan_vat", "chuong", "so_chu"}


def test_tao_kich_ban_tron_ven(cfg, tmp_path, monkeypatch):
    gia = OllamaGia(_dan_y_json(), ban_b=_dan_y_json())
    monkeypatch.setattr(kich_ban, "_hoi", gia)
    monkeypatch.setattr(kich_ban.time, "sleep", lambda s: None)
    kb = kich_ban.tao_kich_ban(cfg, tmp_path / "truyen1", url="http://x")
    assert KHOA <= set(kb) and len(kb["chuong"]) == 4
    assert kb["tieu_de"] == TOT and kb["thumbnail_chu"].startswith(("TRÙNG SINH", "SỐNG LẠI"))
    assert (tmp_path / "truyen1" / "kich_ban.json").exists()
    dy = json.loads((tmp_path / "truyen1" / "dan_y.json").read_text("utf-8"))
    assert "dan_y_nhap" in dy and dy["phoi"]
    ls = kich_ban.doc_lich_su(cfg)
    assert ls[-1]["phoi"] == dy["phoi"]
    # prompt chương 1 có nhịp, cảnh đinh, móc cuối, tóm tắt chương sau
    ch1 = next(c for h, c in gia.lenh if "Bây giờ viết chương 1/4" in c)
    assert "(1/12)" in ch1 and "Cảnh 1" in ch1 and "Móc 1" in ch1 and "Tóm tắt chương 2" in ch1
    # đoạn lặp giữa các chương bị bỏ
    tat_ca = [d for c in kb["chuong"] for d in c["doan"]]
    assert len(tat_ca) == len(set(tat_ca))


def test_dan_y_cu_van_chay(cfg, tmp_path, monkeypatch):
    cu = {"tieu_de": "Sống Lại Tăng Tuổi", "y_tuong": "x", "gioi_thieu": "gt", "boi_canh": "b",
          "nhan_vat": [{"ten": "Lan", "vai": "chính", "tinh_cach": "tốt"}],
          "thumbnail_chu": "SỐNG LẠI TUỔI 18", "thumbnail_phu": "QUYẾT KHÔNG ĐỂ MẸ KHÓC", "anh_nhan_vat": "a woman",
          "chuong": [{"ten": f"T{i}", "tom_tat": f"tt {i}"} for i in range(3)]}
    thu = tmp_path / "cu"
    thu.mkdir()
    (thu / "dan_y.json").write_text(json.dumps(cu, ensure_ascii=False), "utf-8")
    monkeypatch.setattr(kich_ban, "_hoi", OllamaGia(cu))
    monkeypatch.setattr(kich_ban.time, "sleep", lambda s: None)
    kb = kich_ban.tao_kich_ban(cfg, thu, url="http://x")
    assert KHOA <= set(kb) and len(kb["chuong"]) == 3
    assert kb["tieu_de"].startswith("Trùng Sinh Về") and "," in kb["tieu_de"]  # tiêu đề cũ hỏng -> dự phòng
    assert kb["thumbnail_chu"] == "SỐNG LẠI TUỔI 18"  # giữ chữ cũ vì không có phôi
    assert kb["thumbnail_phu"] == "QUYẾT KHÔNG ĐỂ MẸ KHÓC"
