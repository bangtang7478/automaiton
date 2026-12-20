import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from kenh_audio import chay, lich, youtube  # noqa: E402

UTC = timezone.utc
VN = ZoneInfo("Asia/Ho_Chi_Minh")


# ---------------------------------------------------------------- service giả

class FakeYT:
    def __init__(self, privacy="unlisted", loi_list=None, loi_delete=None, upload_status="processed"):
        self.privacy = privacy
        self.loi_list = loi_list
        self.loi_delete = loi_delete
        self.upload_status = upload_status
        self.body = None
        self.deleted = []
        self.list_calls = 0

    def videos(self):
        yt = self

        class V:
            def insert(self, part, body, media_body):
                yt.body = body
                return mock.Mock(next_chunk=lambda: (None, {"id": "THU1"}))

            def list(self, part, id):
                def ex():
                    yt.list_calls += 1
                    if yt.loi_list:
                        raise yt.loi_list
                    return {"items": [{"status": {"uploadStatus": yt.upload_status,
                                                  "privacyStatus": yt.privacy}}]}
                return mock.Mock(execute=ex)

            def delete(self, id):
                def ex():
                    if yt.loi_delete:
                        raise yt.loi_delete
                    yt.deleted.append(id)
                return mock.Mock(execute=ex)
        return V()


def chay_kiem_tra(cfg, yt):
    with mock.patch.object(youtube, "lay_dich_vu", return_value=yt), \
         mock.patch.object(youtube, "_tao_video_thu"), \
         mock.patch("googleapiclient.http.MediaFileUpload", mock.Mock()), \
         mock.patch.object(youtube.time, "sleep"):
        return youtube.kiem_tra_da_duyet(cfg)


@pytest.fixture
def cfg(tmp_path):
    chay._dat_lai_cache()
    return {
        "_goc": str(tmp_path),
        "chung": {"thu_muc_du_lieu": "du_lieu", "thu_muc_ra": "dau_ra"},
        "youtube": {"gio_dang": ["11:00", "19:00"], "mui_gio": "Asia/Ho_Chi_Minh",
                    "token": "du_lieu/token.json", "hen_gio": True, "xoa_sau_khi_dang": False},
    }


# ---------------------------------------------------------------- kiem_tra_da_duyet

def test_unlisted_la_da_duyet(cfg):
    yt = FakeYT("unlisted")
    assert chay_kiem_tra(cfg, yt) is True
    assert yt.deleted == ["THU1"]
    assert yt.body["status"]["privacyStatus"] == "unlisted"
    assert yt.body["status"]["selfDeclaredMadeForKids"] is False
    assert yt.body["snippet"]["title"] == "kiem tra he thong - se xoa"


def test_private_la_chua_duyet(cfg):
    yt = FakeYT("private")
    assert chay_kiem_tra(cfg, yt) is False
    assert yt.deleted == ["THU1"]


def test_cho_xu_ly_xong(cfg):
    yt = FakeYT("unlisted", upload_status="uploaded")
    # luôn "uploaded" thì chờ hết 15 lần rồi vẫn đọc privacy
    assert chay_kiem_tra(cfg, yt) is True
    assert yt.list_calls == 15
    assert yt.deleted == ["THU1"]


def test_loi_doc_trang_thai_van_xoa(cfg):
    yt = FakeYT(loi_list=ValueError("hong"))
    assert chay_kiem_tra(cfg, yt) is None
    assert yt.deleted == ["THU1"]


def test_loi_xoa_khong_nem_ra(cfg):
    yt = FakeYT("private", loi_delete=ValueError("khong xoa duoc"))
    assert chay_kiem_tra(cfg, yt) is False


def test_chua_dang_nhap_tra_none(cfg):
    with mock.patch.object(youtube, "lay_dich_vu", side_effect=youtube.ChuaDangNhap("x")):
        assert youtube.kiem_tra_da_duyet(cfg) is None


def test_het_han_muc_tra_none(cfg):
    with mock.patch.object(youtube, "lay_dich_vu", side_effect=youtube.LoiHanMuc("x")):
        assert youtube.kiem_tra_da_duyet(cfg) is None


# ---------------------------------------------------------------- tieu_de_da_co_tren_kenh

def test_tieu_de_tren_kenh(cfg):
    yt = mock.Mock()
    yt.channels().list().execute.return_value = {
        "items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU1"}}}]}
    trang = [
        {"items": [{"snippet": {"title": "A"}}, {"snippet": {"title": "B"}}], "nextPageToken": "p2"},
        {"items": [{"snippet": {"title": "C"}}]},
    ]
    yt.playlistItems().list().execute.side_effect = trang
    with mock.patch.object(youtube, "lay_dich_vu", return_value=yt):
        assert youtube.tieu_de_da_co_tren_kenh(cfg) == {"A", "B", "C"}


# ---------------------------------------------------------------- _da_duyet

def tao_token(cfg):
    p = Path(cfg["_goc"]) / "du_lieu" / "token.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("{}")


def test_co_cau_hinh_khong_kiem_tra(cfg):
    cfg["youtube"]["da_qua_kiem_duyet"] = True
    with mock.patch.object(youtube, "kiem_tra_da_duyet") as kt:
        assert chay._da_duyet(cfg) is True
    kt.assert_not_called()


def test_khong_token_khong_kiem_tra(cfg):
    with mock.patch.object(youtube, "kiem_tra_da_duyet") as kt:
        assert chay._da_duyet(cfg) is False
    kt.assert_not_called()


def test_tat_tu_kiem_tra(cfg):
    tao_token(cfg)
    cfg["youtube"]["tu_kiem_tra_duyet"] = False
    with mock.patch.object(youtube, "kiem_tra_da_duyet") as kt:
        assert chay._da_duyet(cfg) is False
    kt.assert_not_called()


def test_kiem_tra_lan_dau_duyet_roi_ghi_file(cfg):
    tao_token(cfg)
    with mock.patch.object(youtube, "kiem_tra_da_duyet", return_value=True) as kt:
        assert chay._da_duyet(cfg) is True
    kt.assert_called_once()
    d = json.loads((Path(cfg["_goc"]) / "du_lieu" / "kiem_duyet.json").read_text("utf-8"))
    assert d["da_duyet"] is True and d["lan_kiem_tra_cuoi"]
    # các lần sau đọc từ file, không kiểm tra lại
    with mock.patch.object(youtube, "kiem_tra_da_duyet") as kt2:
        assert chay._da_duyet(cfg) is True
    kt2.assert_not_called()


def test_chua_duyet_toi_da_1_lan_moi_luot(cfg):
    tao_token(cfg)
    with mock.patch.object(youtube, "kiem_tra_da_duyet", return_value=False) as kt:
        assert chay._da_duyet(cfg) is False
        assert chay._da_duyet(cfg) is False
    assert kt.call_count == 1


def test_khoang_20_gio(cfg):
    tao_token(cfg)
    f = Path(cfg["_goc"]) / "du_lieu" / "kiem_duyet.json"
    gan = (datetime.now(UTC) - timedelta(hours=5)).isoformat()
    f.write_text(json.dumps({"da_duyet": False, "lan_kiem_tra_cuoi": gan}))
    with mock.patch.object(youtube, "kiem_tra_da_duyet") as kt:
        assert chay._da_duyet(cfg) is False
    kt.assert_not_called()
    xa = (datetime.now(UTC) - timedelta(hours=21)).isoformat()
    f.write_text(json.dumps({"da_duyet": False, "lan_kiem_tra_cuoi": xa}))
    with mock.patch.object(youtube, "kiem_tra_da_duyet", return_value=False) as kt:
        assert chay._da_duyet(cfg) is False
    kt.assert_called_once()


def test_khong_xac_dinh_thi_van_chua_duyet(cfg):
    tao_token(cfg)
    with mock.patch.object(youtube, "kiem_tra_da_duyet", return_value=None):
        assert chay._da_duyet(cfg) is False
    assert not (Path(cfg["_goc"]) / "du_lieu" / "kiem_duyet.json").exists()


# ---------------------------------------------------------------- _buoc_dang khi đã duyệt

def tao_video(cfg, gio_dang, tieu_de="Truyen A"):
    tm = Path(cfg["_goc"]) / "dau_ra" / "v1"
    tm.mkdir(parents=True)
    (tm / "kich_ban.json").write_text(json.dumps({"tieu_de": tieu_de, "chuong": [], "the": []}))
    (tm / "video.mp4").write_bytes(b"x")
    (tm / "thumbnail.jpg").write_bytes(b"x")
    tt = {"cho_dang_tay": True, "gio_dang": gio_dang}
    (tm / "trang_thai.json").write_text(json.dumps(tt))
    return tm


def gio_vn(dt):
    return dt.astimezone(VN).isoformat()


def test_da_dang_tay_thi_khong_tai_len(cfg):
    cfg["youtube"]["da_qua_kiem_duyet"] = True
    tm = tao_video(cfg, gio_vn(datetime.now(UTC) + timedelta(hours=10)))
    with mock.patch.object(youtube, "tieu_de_da_co_tren_kenh",
                           return_value={"Truyen A | Truyện Audio"}) as ds, \
         mock.patch.object(youtube, "tai_len") as tl:
        assert chay._buoc_dang(cfg, tm) is True
        assert chay._buoc_dang(cfg, tm) is True  # đã có video_id, không gọi lại
    tl.assert_not_called()
    ds.assert_called_once()
    assert json.loads((tm / "trang_thai.json").read_text())["video_id"] == "dang-tay"


def test_chua_dang_dung_gio_giu_cho(cfg):
    cfg["youtube"]["da_qua_kiem_duyet"] = True
    cho = datetime(2099, 1, 1, 4, 0, tzinfo=UTC)  # 11:00 VN
    tm = tao_video(cfg, gio_vn(cho))
    with mock.patch.object(youtube, "tieu_de_da_co_tren_kenh", return_value=set()), \
         mock.patch.object(youtube, "tai_len", return_value="VIDX") as tl:
        assert chay._buoc_dang(cfg, tm) is True
    assert tl.call_args.args[-1] == cho
    tt = json.loads((tm / "trang_thai.json").read_text())
    assert tt["video_id"] == "VIDX"
    assert any(m["video_id"] == "VIDX" for m in lich._doc_lich(cfg))


def test_chua_dang_gio_da_qua_lay_gio_moi(cfg):
    cfg["youtube"]["da_qua_kiem_duyet"] = True
    tm = tao_video(cfg, gio_vn(datetime.now(UTC) - timedelta(hours=3)))
    with mock.patch.object(youtube, "tieu_de_da_co_tren_kenh", return_value=set()), \
         mock.patch.object(youtube, "tai_len", return_value="VIDY") as tl:
        assert chay._buoc_dang(cfg, tm) is True
    gio = tl.call_args.args[-1]
    assert gio > datetime.now(UTC) + timedelta(hours=1)
    assert (gio.astimezone(VN).hour, gio.astimezone(VN).minute) in {(11, 0), (19, 0)}


def test_khong_doc_duoc_kenh_thi_khong_tai(cfg):
    cfg["youtube"]["da_qua_kiem_duyet"] = True
    tm = tao_video(cfg, gio_vn(datetime.now(UTC) + timedelta(hours=10)))
    with mock.patch.object(youtube, "tieu_de_da_co_tren_kenh", side_effect=RuntimeError("mang")), \
         mock.patch.object(youtube, "tai_len") as tl:
        chay._buoc_dang(cfg, tm)
    tl.assert_not_called()
    assert "video_id" not in json.loads((tm / "trang_thai.json").read_text())


def test_chua_duyet_khong_tai_len(cfg):
    tm = tao_video(cfg, gio_vn(datetime.now(UTC) + timedelta(hours=10)))
    with mock.patch.object(youtube, "tai_len") as tl:
        assert chay._buoc_dang(cfg, tm) is True
    tl.assert_not_called()
