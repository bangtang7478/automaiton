"""Test các sửa theo báo cáo kiểm định: thư mục video, ổ đĩa, đăng tay, trộn giọng, kho ảnh (mock hết mạng)."""
from __future__ import annotations

import contextlib
import json
import sys
from pathlib import Path
from unittest import mock

import pytest

GOC = Path(__file__).resolve().parents[2]
if str(GOC) not in sys.path:
    sys.path.insert(0, str(GOC))

from kenh_audio import anh_phong_canh, chay, giong_doc, kich_ban, ollama_chay, youtube  # noqa: E402


@pytest.fixture
def cfg(tmp_path):
    chay._dat_lai_cache()
    giong_doc._dat_lai_vieneu()
    return {
        "_goc": str(tmp_path),
        "chung": {"thu_muc_du_lieu": "du_lieu", "thu_muc_ra": "dau_ra", "so_video_moi_lan": 2},
        "youtube": {"gio_dang": ["19:00", "21:00"], "mui_gio": "Asia/Ho_Chi_Minh",
                    "token": "du_lieu/token.json", "hen_gio": True, "xoa_sau_khi_dang": True},
        "anh": {"tu_lam_moi_kho": False},   # ảnh giả trong test không có metadata
        "ollama": {"url": "http://127.0.0.1:1"},
    }


# ---------------------------------------------------------------- mục 1, 2, 3: lam()

@contextlib.contextmanager
def _ollama_gia(cfg):
    yield "http://gia"


def chay_lam(cfg, so_video, trong_gb=100.0, loi_viet=()):
    viet = []

    def tao(c, d, url=None):
        viet.append(d.name)
        if d.name in loi_viet:
            raise RuntimeError("ollama hỏng")
        (d / "kich_ban.json").write_text("{}")

    with mock.patch.object(ollama_chay, "ollama", _ollama_gia), \
         mock.patch.object(kich_ban, "tao_kich_ban", tao), \
         mock.patch.object(chay, "_dung_luong_trong_gb", return_value=trong_gb), \
         mock.patch.object(chay, "_buoc_san_xuat") as sx, \
         mock.patch.object(chay, "_buoc_dang", return_value=True) as dang:
        chay.lam(cfg, so_video)
    return viet, [c.args[1].name for c in sx.call_args_list], dang


def test_chi_nhan_thu_muc_dung_dinh_dang(cfg, tmp_path):
    ra = tmp_path / "dau_ra"
    for ten in ("nghe_thu", "thu-20261201-010000", "tam", "20261201-010000-0"):
        (ra / ten).mkdir(parents=True)
    viet, san_xuat, _ = chay_lam(cfg, 1)
    assert viet == ["20261201-010000-0"]          # chỉ video dở thật, không tạo thêm vì đã đủ 1
    assert san_xuat == ["20261201-010000-0"]
    assert not (ra / "nghe_thu" / "kich_ban.json").exists()


def test_loi_viet_mot_truyen_khong_chet_ca_luot(cfg, tmp_path):
    ra = tmp_path / "dau_ra"
    (ra / "20261201-010000-0").mkdir(parents=True)
    (ra / "20261201-010000-1").mkdir(parents=True)
    viet, san_xuat, _ = chay_lam(cfg, 2, loi_viet={"20261201-010000-0"})
    assert viet == ["20261201-010000-0", "20261201-010000-1"]
    assert san_xuat == ["20261201-010000-1"]       # video lỗi để lượt sau


def test_o_dia_day_khong_tao_video_moi_nhung_lam_tiep_video_do(cfg, tmp_path, caplog):
    ra = tmp_path / "dau_ra"
    (ra / "20261201-010000-0").mkdir(parents=True)
    (ra / "20261201-010000-0" / "kich_ban.json").write_text("{}")
    with caplog.at_level("WARNING", logger="kenh_audio"):
        viet, san_xuat, _ = chay_lam(cfg, 2, trong_gb=5.0)
    assert viet == []
    assert san_xuat == ["20261201-010000-0"]
    assert sorted(p.name for p in ra.iterdir()) == ["20261201-010000-0"]
    assert "KHÔNG tạo video mới" in caplog.text


def test_o_dia_du_thi_tao_video_moi_va_dung_khoa_cau_hinh(cfg, tmp_path):
    viet, _, _ = chay_lam(cfg, 2, trong_gb=20.0)
    assert len(viet) == 2
    import shutil
    shutil.rmtree(tmp_path / "dau_ra")
    cfg["chung"]["dung_luong_toi_thieu_gb"] = 30   # khóa cấu hình có tác dụng
    viet, _, _ = chay_lam(cfg, 2, trong_gb=20.0)
    assert viet == []


# ---------------------------------------------------------------- mục 4: đăng tay khi chưa duyệt

def tao_video(cfg, ten, tieu_de):
    tm = Path(cfg["_goc"]) / "dau_ra" / ten
    tm.mkdir(parents=True)
    (tm / "kich_ban.json").write_text(json.dumps({"tieu_de": tieu_de, "chuong": [], "the": []}))
    (tm / "video.mp4").write_bytes(b"x")
    (tm / "tts").mkdir()
    (tm / "tts" / "a.wav").write_bytes(b"x")
    (tm / "trang_thai.json").write_text(json.dumps({"cho_dang_tay": True, "gio_dang": "2099-01-01T19:00:00+07:00"}))
    return tm


def tao_token(cfg):
    p = Path(cfg["_goc"]) / "du_lieu" / "token.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("{}")


def test_chuan_tieu_de():
    assert chay._chuan_tieu_de("  Sống   Lại  | Truyện Audio ") == chay._chuan_tieu_de("sống lại")
    assert chay._chuan_tieu_de("Sống Lại") != chay._chuan_tieu_de("Sống Lại Lần Hai")


def test_chua_duyet_da_dang_tay_thi_danh_dau_va_xoa_file(cfg):
    tao_token(cfg)
    a = tao_video(cfg, "20261201-010000-0", "Sống Lại Tuổi 18")
    b = tao_video(cfg, "20261201-010000-1", "Truyện Khác")
    # tiêu đề trên kênh đã bị anh sửa khoảng trắng, hoa thường, thiếu đuôi
    with mock.patch.object(youtube, "tieu_de_da_co_tren_kenh", return_value={"sống  lại tuổi 18"}) as ds, \
         mock.patch.object(youtube, "tai_len") as tl:
        assert chay._buoc_dang(cfg, a) is True
        assert chay._buoc_dang(cfg, b) is True
    ds.assert_called_once()                        # 1 lần mỗi lượt
    tl.assert_not_called()
    assert json.loads((a / "trang_thai.json").read_text())["video_id"] == "dang-tay"
    assert not (a / "video.mp4").exists() and not (a / "tts").exists()
    assert "video_id" not in json.loads((b / "trang_thai.json").read_text())
    assert (b / "video.mp4").exists()


def test_chua_duyet_khong_token_khong_doc_kenh(cfg):
    a = tao_video(cfg, "20261201-010000-0", "A")
    with mock.patch.object(youtube, "tieu_de_da_co_tren_kenh") as ds:
        assert chay._buoc_dang(cfg, a) is True
    ds.assert_not_called()


def test_chua_duyet_loi_doc_kenh_bo_qua_em(cfg):
    tao_token(cfg)
    a = tao_video(cfg, "20261201-010000-0", "A")
    b = tao_video(cfg, "20261201-010000-1", "B")
    with mock.patch.object(youtube, "tieu_de_da_co_tren_kenh", side_effect=RuntimeError("mạng")) as ds, \
         mock.patch.object(youtube, "kiem_tra_da_duyet", return_value=None):
        assert chay._buoc_dang(cfg, a) is True
        assert chay._buoc_dang(cfg, b) is True
    ds.assert_called_once()
    assert (a / "video.mp4").exists() and (b / "video.mp4").exists()


# ---------------------------------------------------------------- mục 5: không trộn 2 giọng

def _gia_giong(monkeypatch, so_lan_loi):
    dem = {"n": 0, "edge": 0, "vieneu_ok": 0}

    def vieneu(van_ban, c, ra):
        dem["n"] += 1
        if dem["n"] <= so_lan_loi:
            raise RuntimeError("VieNeu lỗi tạm")
        dem["vieneu_ok"] += 1
        Path(ra).write_bytes(b"wav")

    def edge(van_ban, c, ra):
        dem["edge"] += 1
        Path(ra).write_bytes(b"mp3")

    monkeypatch.setattr(giong_doc, "_tts_vieneu", vieneu)
    monkeypatch.setattr(giong_doc, "_tts_edge", edge)
    return dem


def test_da_dung_edge_thi_cac_khuc_con_lai_deu_edge(monkeypatch, tmp_path):
    cfg = {"giong": {"engine": "vieneu", "voice_du_phong": "vi-VN-HoaiMyNeural"}}
    dem = _gia_giong(monkeypatch, so_lan_loi=3)
    giong_doc._dat_lai_vieneu()
    d = tmp_path / "tts"
    d.mkdir()
    ds = [giong_doc._doc_khuc(f"Khúc số {i}.", cfg, d, i) for i in range(4)]
    assert {p.suffix for p in ds} == {".mp3"}
    assert not list(d.glob("*.wav"))
    assert dem["vieneu_ok"] == 0 and dem["n"] == 3     # VieNeu không được thử lại sau khi đã dùng edge


def test_da_co_wav_thi_khong_roi_sang_edge(monkeypatch, tmp_path):
    cfg = {"giong": {"engine": "vieneu"}}
    dem = _gia_giong(monkeypatch, so_lan_loi=0)
    giong_doc._dat_lai_vieneu()
    d = tmp_path / "tts"
    d.mkdir()
    assert giong_doc._doc_khuc("Khúc 0.", cfg, d, 0).suffix == ".wav"
    dem["n"] = -100                                    # từ giờ VieNeu lỗi liên tục
    with pytest.raises(RuntimeError):
        giong_doc._doc_khuc("Khúc 1.", cfg, d, 1)
    assert dem["edge"] == 0


# ---------------------------------------------------------------- mục 6: kho ảnh

def _tai_gia(kho):
    def tai(c, can):
        for i in range(can):
            (kho / f"moi{len(list(kho.glob('*.jpg')))}_{i}.jpg").write_bytes(b"x")
        return can
    return tai


def test_lay_anh_tai_them_anh_moi_moi_lan(cfg):
    kho = anh_phong_canh._thu_muc_kho(cfg)
    for i in range(60):
        (kho / f"cu{i}.jpg").write_bytes(b"x")
    with mock.patch.object(anh_phong_canh, "tai_them", side_effect=_tai_gia(kho)) as tt:
        kq = anh_phong_canh.lay_anh(cfg, 60)
    tt.assert_called_once_with(cfg, 20)                # mặc định tai_them_moi_lan = 20
    assert len(kq) == 60
    assert len(list(kho.glob("*.jpg"))) == 80


def test_lay_anh_kho_day_khong_tai_va_loi_mang_van_dung_kho(cfg):
    kho = anh_phong_canh._thu_muc_kho(cfg)
    for i in range(10):
        (kho / f"cu{i}.jpg").write_bytes(b"x")
    cfg["anh"]["kho_toi_da"] = 10
    with mock.patch.object(anh_phong_canh, "tai_them") as tt:
        assert len(anh_phong_canh.lay_anh(cfg, 5)) == 5
    tt.assert_not_called()
    cfg["anh"]["kho_toi_da"] = 600
    cfg["anh"]["tai_them_moi_lan"] = 7
    with mock.patch.object(anh_phong_canh, "tai_them", side_effect=OSError("mạng")) as tt:
        assert len(anh_phong_canh.lay_anh(cfg, 5)) == 5   # lỗi mạng bỏ qua
    tt.assert_called_once_with(cfg, 7)


def test_cau_hinh_mac_dinh_moi():
    from kenh_audio import cau_hinh
    c = cau_hinh.doc()
    assert c["chung"]["dung_luong_toi_thieu_gb"] == 12
    assert c["anh"]["tai_them_moi_lan"] == 20
    assert c["kich_ban"]["so_tu_moi_chuong"] == 950
    for tu in ("buffalo", "elephant", "hmong", "monument", "temple interior"):
        assert tu in c["anh"]["loai_tu_khoa"]
