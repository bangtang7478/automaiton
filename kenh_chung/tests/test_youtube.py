import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from googleapiclient.errors import HttpError

from kenh_chung import cau_hinh, trang_thai, youtube

VN = ZoneInfo("Asia/Ho_Chi_Minh")


class Resp:
    def __init__(self, status): self.status, self.reason = status, "x"


def http_err(status, reason):
    return HttpError(Resp(status), json.dumps({"error": {"errors": [{"reason": reason}]}}).encode())


class FakeYT:
    def __init__(self):
        self.body = None
        self.thumb = None

    def videos(self):
        yt = self

        class V:
            def insert(s, part, body, media_body):
                yt.body = body

                class Req:
                    def next_chunk(s2): return None, {"id": "VID123"}
                return Req()
        return V()

    def thumbnails(self):
        yt = self

        class T:
            def set(s, videoId, media_body):
                yt.thumb = videoId

                class E:
                    def execute(s2): return {}
                return E()
        return T()


@pytest.fixture
def yt_gia(monkeypatch):
    f = FakeYT()
    monkeypatch.setattr(youtube, "lay_dich_vu", lambda cfg: f)
    return f


@pytest.fixture
def file_video(cfg):
    d = cau_hinh.duong_dau_ra(cfg) / "v1"
    d.mkdir()
    v, t = d / "v.mp4", d / "t.jpg"
    v.write_bytes(b"x" * 100)
    t.write_bytes(b"y" * 50)
    return v, t


def test_token_rieng_moi_kenh(cfg):
    assert cau_hinh.duong_token(cfg).parent.name == "thu"
    assert youtube.ChuaDangNhap  # tồn tại
    with pytest.raises(youtube.ChuaDangNhap):
        youtube.lay_dich_vu(cfg)  # chưa có token


def test_gio_dang_ke_tiep(cfg):
    sang = datetime(2026, 12, 11, 6, 0, tzinfo=VN)
    assert youtube.gio_dang_ke_tiep(cfg, bay_gio=sang) == datetime(2026, 12, 11, 8, 0, tzinfo=VN)
    tre = datetime(2026, 12, 11, 7, 50, tzinfo=VN)       # còn 10 phút < 20: sang ngày mai
    assert youtube.gio_dang_ke_tiep(cfg, bay_gio=tre) == datetime(2026, 12, 12, 8, 0, tzinfo=VN)
    bo = {datetime(2026, 12, 11, 8, 0, tzinfo=VN)}
    assert youtube.gio_dang_ke_tiep(cfg, bay_gio=sang, bo_qua=bo) == datetime(2026, 12, 12, 8, 0, tzinfo=VN)
    assert youtube.gio_dang_ke_tiep(cfg, gio=[], bay_gio=sang) is None
    assert youtube.gio_dang_ke_tiep(cfg, ["07:00", "19:00"], datetime(2026, 12, 11, 12, 0, tzinfo=VN)).hour == 19


def test_rfc3339_gio_vn():
    assert youtube.rfc3339_utc(datetime(2026, 12, 12, 8, 0, tzinfo=VN)) == "2026-12-12T01:00:00.000Z"


def test_gio_vn_ghep(cfg):
    assert youtube.rfc3339_utc(youtube.gio_vn(cfg, "2026-12-12", "07:00")) == "2026-12-12T00:00:00.000Z"


def test_tai_len_body(cfg, yt_gia, file_video):
    v, t = file_video
    vid = youtube.tai_len(cfg, v, t, "Tiêu <đề>", "mô <tả>", ["a", "b b", "a"], datetime(2026, 12, 12, 8, 0, tzinfo=VN))
    assert vid == "VID123" and yt_gia.thumb == "VID123"
    b = yt_gia.body
    assert b["snippet"]["title"] == "Tiêu đề" and b["snippet"]["tags"] == ["a", "b b"]
    assert b["snippet"]["defaultLanguage"] == "en" and b["snippet"]["categoryId"] == "25"
    assert b["status"] == {"privacyStatus": "private", "selfDeclaredMadeForKids": False,
                           "containsSyntheticMedia": True, "publishAt": "2026-12-12T01:00:00.000Z"}
    youtube.tai_len(cfg, v, None, "T", "m", [], None)
    assert yt_gia.body["status"]["privacyStatus"] == "public" and "publishAt" not in yt_gia.body["status"]


def test_dang_chua_duyet_xuat_dang_tay(cfg, yt_gia, file_video, monkeypatch):
    v, t = file_video
    monkeypatch.setattr(youtube, "kiem_tra_da_duyet", lambda c: False)
    r = youtube.dang(cfg, v, t, "Tiêu đề A", "Mô tả A", ["x"], datetime(2026, 12, 12, 8, 0, tzinfo=VN))
    assert r["trang_thai"] == "dang_tay" and r["video_id"] is None and yt_gia.body is None
    txt = (v.parent / "dang_tay.txt").read_text("utf-8")
    assert "Tiêu đề A" in txt and "12/12/2026 08:00" in txt and str(v) in txt
    assert v.exists() and t.exists()                       # giữ file để đăng tay
    assert youtube.doc_kiem_duyet(cfg)["da_duyet"] is False
    # kiểm tra lại bị chặn trong 20 giờ: không tốn hạn mức
    monkeypatch.setattr(youtube, "kiem_tra_da_duyet", lambda c: pytest.fail("không được kiểm tra lại"))
    youtube.dang(cfg, v, t, "A", "B", [], None)


def test_dang_da_duyet_xoa_file(cfg, yt_gia, file_video):
    v, t = file_video
    cfg["youtube"]["da_qua_kiem_duyet"] = True
    r = youtube.dang(cfg, v, t, "A", "B", [], datetime(2026, 12, 12, 8, 0, tzinfo=VN))
    assert r == {"trang_thai": "da_dang", "video_id": "VID123", "dang_tay_txt": None}
    assert not v.exists() and not t.exists() and not v.parent.exists()


def test_dang_giu_file_neu_tat_xoa(cfg, yt_gia, file_video):
    v, t = file_video
    cfg["youtube"].update(da_qua_kiem_duyet=True, xoa_sau_khi_dang=False)
    youtube.dang(cfg, v, t, "A", "B", [])
    assert v.exists()


def test_phat_hien_duoc_duyet_ghi_nhan(cfg, monkeypatch):
    monkeypatch.setattr(youtube, "kiem_tra_da_duyet", lambda c: True)
    assert youtube.da_duoc_duyet(cfg) is True
    assert youtube.doc_kiem_duyet(cfg)["da_duyet"] is True
    monkeypatch.setattr(youtube, "kiem_tra_da_duyet", lambda c: pytest.fail("đã duyệt rồi"))
    assert youtube.da_duoc_duyet(cfg) is True


def test_kiem_tra_khong_xac_dinh_giu_trang_thai(cfg):
    youtube.ghi_nhan_duyet(cfg, None)
    assert "da_duyet" not in youtube.doc_kiem_duyet(cfg)


def test_thu_lai(monkeypatch):
    monkeypatch.setattr(youtube.time, "sleep", lambda s: None)
    cac = [http_err(503, "backendError"), ConnectionError("rớt mạng"), "ok"]

    def f():
        x = cac.pop(0)
        if isinstance(x, Exception):
            raise x
        return x
    assert youtube.thu_lai(f, "t") == "ok"
    with pytest.raises(youtube.LoiHanMuc):
        youtube.thu_lai(lambda: (_ for _ in ()).throw(http_err(403, "quotaExceeded")), "t")
    with pytest.raises(HttpError):
        youtube.thu_lai(lambda: (_ for _ in ()).throw(http_err(400, "badRequest")), "t")


def test_dang_hang_doi(cfg, monkeypatch, tmp_path):
    tt = trang_thai.mo(cfg)
    v1, v2, v3 = (tmp_path / f"{i}.mp4" for i in "123")
    for v in (v1, v2):
        v.write_bytes(b"x")
    a = tt.them_hang_doi(v1, None, tieu_de="A")
    b = tt.them_hang_doi(v2, None, tieu_de="B")
    c = tt.them_hang_doi(v3, None, tieu_de="C")  # file không tồn tại
    cac = []

    def gia_dang(cfg_, video, thumb, tieu, mo_ta, the, gio):
        cac.append(tieu)
        if tieu == "B":
            raise youtube.LoiHanMuc("hết")
        return {"trang_thai": "da_dang", "video_id": "V" + tieu, "dang_tay_txt": None}
    monkeypatch.setattr(youtube, "dang", gia_dang)
    kq = youtube.dang_hang_doi(cfg, tt)
    assert kq == {"da_dang": 1, "dang_tay": 0, "loi": 0, "dung_vi_han_muc": True} or kq["dung_vi_han_muc"]
    st = {h["id"]: h["trang_thai"] for h in tt.hang_doi()}
    assert st[a] == "da_dang" and st[b] == "cho"      # hết hạn mức: để lần sau
    assert st[c] in ("loi", "cho")


def test_xac_nhan_dang_tay(cfg, file_video):
    v, t = file_video
    tt = trang_thai.mo(cfg)
    i = tt.them_hang_doi(v, None, tieu_de="A", thumbnail=t)
    (v.parent / "dang_tay.txt").write_text("x")
    tt.doi_trang_thai(i, "dang_tay")
    youtube.xac_nhan_dang_tay(cfg, i, tt)
    assert not v.exists() and tt.hang_doi()[0]["video_id"] == "dang-tay"


def test_gio_new_york_tu_doi_mua(cfg):
    cfg["youtube"].update(mui_gio="America/New_York", gio_dang=["08:30", "14:30"])
    dong = youtube.gio_dang_ke_tiep(cfg, bay_gio=datetime(2026, 12, 18, 15, 0, tzinfo=VN))
    he = youtube.gio_dang_ke_tiep(cfg, bay_gio=datetime(2027, 7, 1, 15, 0, tzinfo=VN))
    assert youtube.rfc3339_utc(dong) == "2026-12-18T13:30:00.000Z" and youtube.rfc3339_utc(he) == "2027-07-01T12:30:00.000Z"
    assert youtube.chu_gio(cfg, dong) == "18/12/2026 20:30 (giờ VN) = 08:30 New York"
