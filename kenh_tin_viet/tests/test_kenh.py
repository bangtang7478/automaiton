from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from kenh_chung import trang_thai
from kenh_tin_viet import dung, kenh
from kenh_tin_viet.tests.conftest import BAI_MAU, tin_gia
from kenh_tin_viet.tests.test_kich_ban import cau_dai, van_ban_llm

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
CHU_DE = ["Bão số 9 đổ bộ miền Trung, hàng nghìn hộ dân phải sơ tán", "Quốc hội thông qua nghị quyết về lương cơ sở năm 2027",
          "Giá xăng dầu trong nước điều chỉnh tăng từ chiều nay", "Chính phủ ban hành nghị định mới về thuế thu nhập",
          "Thủ tướng chỉ đạo khẩn trương khắc phục sạt lở ở Lâm Đồng", "Ngân hàng Nhà nước giảm lãi suất điều hành lần đầu"]


@pytest.fixture
def gia(monkeypatch):
    """Mock mạng, giọng đọc và dựng video; trả về hộp chứa tin để test chỉnh."""
    hop = {"tin": [], "da_goi_feed": 0}

    def doc_tat_ca(cfg=None, gio=24, bay_gio=None, nguon=None):
        hop["da_goi_feed"] += 1
        return list(hop["tin"]), {}

    monkeypatch.setattr(kenh.nguon, "doc_tat_ca", doc_tat_ca)
    monkeypatch.setattr(kenh.nguon, "noi_dung_bai", lambda url, cfg=None: BAI_MAU)

    def doc(cau, lang, voice, out_wav, **kw):
        assert lang == "vi" and voice == "Minh Đức" and "Vê Ô Hát" in kw["phat_am"].values()
        Path(out_wav).write_bytes(b"wav")
        return [{"text": c, "start": i * 4.0, "end": i * 4.0 + 3.5} for i, c in enumerate(cau)]

    monkeypatch.setattr(dung.giong_doc, "doc", doc)

    def dung_fake(canh, audio, tg, out, **kw):
        assert sum(len(c["cau"]) for c in canh) == len(tg)
        assert all(("dong" in c or Path(c["media"]).exists()) for c in canh)
        assert not any("nguon" in c for c in canh)  # không chữ nguồn trên hình
        Path(out).write_bytes(b"mp4:" + kw["khung"].encode())
        hop.setdefault("goi_dung", []).append((kw["khung"], canh))
        return Path(out)

    monkeypatch.setattr(dung.dung_video, "dung", dung_fake)
    monkeypatch.setattr(dung, "anh_dia_danh", lambda *a, **k: None)
    hop["sinh"] = lambda p, h: van_ban_llm(cau_dai())
    hop["gio"] = [bay(17, 30)]
    monkeypatch.setattr(kenh, "bay_gio", lambda cfg=None: hop["gio"][0])   # đồng hồ giả (hạn viết 18:15 không phụ thuộc giờ máy)
    return hop


def bay(h, m=0, ngay=11):
    return datetime(2026, 12, ngay, h, m, tzinfo=TZ)


def nap_tin(hop, n, gio_vn, ma="baochinhphu", **kw):
    b = bay(*gio_vn).astimezone(timezone.utc)
    hop["tin"] = [tin_gia(ma, "co_quan", CHU_DE[i], gio_truoc=1 + i * 0.01, bay=b, **kw) for i in range(n)]


def test_san_tin_lam_short_giu_cau_truc_va_chong_trung(cfg, gia):
    nap_tin(gia, 1, (10, 0))
    tk = kenh.san_tin(cfg, bay(10, 0), sinh=gia["sinh"])
    assert len(tk["short"]) == 1
    tt = trang_thai.mo(cfg)
    h = tt.hang_doi()[0]
    assert h["loai"] == "short" and h["gio_dang"] is None and h["trang_thai"] == "cho"      # đăng ngay
    assert h["tieu_de"].endswith("#Shorts") and "Theo Báo Chính phủ" not in h["tieu_de"]
    assert "Nguồn tin: Báo Chính phủ" in h["mo_ta"] and "http" not in h["mo_ta"]            # URL chỉ lưu nội bộ
    assert Path(h["duong_dan"]).read_bytes() == b"mp4:short" and Path(h["thumbnail"]).exists()
    assert tt.da_dung_url(gia["tin"][0]["url"])
    assert gia["goi_dung"][0][0] == "short"
    # lượt sau: tin đã làm không bị làm lại
    tk2 = kenh.san_tin(cfg, bay(10, 30), sinh=gia["sinh"])
    assert tk2["short"] == [] and len(tt.hang_doi()) == 1


def test_toi_da_4_short_moi_ngay(cfg, gia):
    nap_tin(gia, 6, (9, 0))
    for h in range(10, 16):
        kenh.san_tin(cfg, bay(h, 0), sinh=gia["sinh"])
    tt = trang_thai.mo(cfg)
    assert len([x for x in tt.hang_doi() if x["loai"] == "short"]) == 4
    # sang ngày mới: có thể làm tiếp
    nap_tin(gia, 6, (9, 0))
    gia["tin"] = [tin_gia("vtv", "co_quan", "Tin hoàn toàn khác về ngày mới ở Bắc Bộ có rét đậm", bay=bay(7, 0, 12).astimezone(timezone.utc),
                          gio_truoc=0.5, nguon_ten="VTV", doc="VTV")]
    # VTV: đổi tên đọc để kịch bản mẫu "Theo Báo Chính phủ" không khớp -> bỏ tin; chỉ cần chắc không vượt hạn mức
    kenh.san_tin(cfg, bay(8, 0, 12), sinh=gia["sinh"])
    assert len([x for x in tt.hang_doi() if x["loai"] == "short"]) == 4


def test_tin_dem_gom_hen_0630(cfg, gia):
    # tin đăng 02:00 sáng 11/12 (trong đêm)
    b = bay(2, 0).astimezone(timezone.utc)
    gia["tin"] = [tin_gia("baochinhphu", "co_quan", CHU_DE[0], gio_truoc=0, bay=b)]
    kenh.san_tin(cfg, bay(6, 0), sinh=gia["sinh"])
    h = trang_thai.mo(cfg).hang_doi()[0]
    assert h["gio_dang"] == "2026-12-10T23:30:00Z"       # 06:30 giờ VN
    # lượt 10:00 không làm lại; và tin đêm không được làm Short ngoài lượt gom
    assert kenh.san_tin(cfg, bay(10, 0), sinh=gia["sinh"])["short"] == []


def test_tin_dem_khong_lam_short_sau_gom(cfg, gia):
    b = bay(2, 0).astimezone(timezone.utc)
    gia["tin"] = [tin_gia("baochinhphu", "co_quan", CHU_DE[1], gio_truoc=0, bay=b)]
    tk = kenh.san_tin(cfg, bay(7, 0), sinh=gia["sinh"])      # bỏ lỡ lượt gom 06:00
    assert tk["short"] == [] and tk["ung_vien"] == 1
    assert list(kenh.doc_kho(cfg))                            # vẫn vào kho cho bản tin dài


def test_ngoai_khung_gio_khong_san(cfg, gia):
    nap_tin(gia, 1, (23, 0))
    kenh.san_tin(cfg, bay(23, 30), sinh=gia["sinh"])
    assert gia["da_goi_feed"] == 0
    kenh.san_tin(cfg, bay(23, 0), sinh=gia["sinh"])
    assert gia["da_goi_feed"] == 1


def test_kich_ban_sai_thi_bo_tin_khong_tao_video(cfg, gia):
    nap_tin(gia, 1, (10, 0))
    sai = list(cau_dai())
    sai[3] = "Theo quyết định, đến năm 2035 có ít nhất 77 trung tâm văn hóa Việt Nam ở nước ngoài."
    goi = []
    gia["sinh"] = lambda p, h: goi.append(1) or van_ban_llm(sai)
    tk = kenh.san_tin(cfg, bay(10, 0), sinh=gia["sinh"])
    assert tk["short"] == [] and len(tk["bo"]) == 1 and len(goi) == 3      # viết lại tối đa 2 lần
    assert trang_thai.mo(cfg).hang_doi() == []
    assert kenh.san_tin(cfg, bay(10, 30), sinh=gia["sinh"])["short"] == [] and len(goi) == 3   # không thử lại


def test_dung_nen_it_hon_3_tin_khong_lam(cfg, gia):
    nap_tin(gia, 2, (9, 0))
    kenh.san_tin(cfg, bay(9, 0), sinh=lambda p, h: "(hỏng)")                   # chỉ nạp kho
    assert kenh.dung_nen(cfg, bay(18, 30), sinh=gia["sinh"], nhuong=lambda: True) is None
    assert trang_thai.mo(cfg).hang_doi() == []


def test_dung_nen_ban_tin_dai_hen_19h(cfg, gia):
    nap_tin(gia, 4, (9, 0))
    kenh.san_tin(cfg, bay(9, 0), sinh=lambda p, h: "(hỏng)")                   # nạp kho, không làm Short
    kq = kenh.dung_nen(cfg, bay(18, 30), sinh=gia["sinh"], nhuong=lambda: True)
    assert kq and kq["so_tin"] == 4
    h = [x for x in trang_thai.mo(cfg).hang_doi() if x["loai"] == "ban_tin_dai"][0]
    assert h["gio_dang"] == "2026-12-11T12:00:00Z"                              # 19:00 giờ VN
    assert "Mục lục:" in h["mo_ta"] and "00:00 Mở đầu" in h["mo_ta"] and "http" not in h["mo_ta"]
    khung, canh = gia["goi_dung"][-1]
    assert khung == "dai" and sum("tieu_de_chuong" in c for c in canh) == 4  # mỗi tin một biển chương (thẻ mở đầu tự có chữ)
    # không làm lần hai trong ngày
    assert kenh.dung_nen(cfg, bay(19, 0), sinh=gia["sinh"], nhuong=lambda: True) is None


def test_dung_nen_goi_nhuong_uu_tien(cfg, gia):
    nap_tin(gia, 3, (9, 0))
    kenh.san_tin(cfg, bay(9, 0), sinh=lambda p, h: "(hỏng)")
    dem = []
    kenh.dung_nen(cfg, bay(18, 30), sinh=gia["sinh"], nhuong=lambda: dem.append(1) or True)
    assert len(dem) >= 3


def test_lam_thu_khong_ghi_hang_doi(cfg, gia, tmp_path, monkeypatch):
    nap_tin(gia, 1, (10, 0))
    monkeypatch.setattr(kenh.kich_ban, "viet", lambda cfg, chinh, vb, kieu, nam, sinh=None: {
        "tieu_de": "Phê duyệt Chiến lược Ngoại giao văn hóa đến năm 2035", "cau": cau_dai(), "so_lan": 1, "loi_cuoi": []})
    p = kenh.lam_thu(cfg, tmp_path / "thu")
    assert p and p.exists() and trang_thai.mo(cfg).hang_doi() == []


def test_qua_han_viet_dung_viet_them_nhung_van_dung_voi_tin_da_co(cfg, gia):
    nap_tin(gia, 5, (9, 0))
    kenh.san_tin(cfg, bay(9, 0), sinh=lambda p, h: "(hỏng)")
    gia["gio"][0] = bay(18, 20)                      # đã quá hạn viết
    kq = kenh.dung_nen(cfg, bay(18, 30), sinh=gia["sinh"], nhuong=lambda: True)
    assert kq and kq["so_tin"] == 3                  # đủ tối thiểu 3 thì dựng ngay, không viết thêm tin thứ 4, 5
