import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from kenh_audio import lich, youtube  # noqa: E402

UTC = timezone.utc
VN = ZoneInfo("Asia/Ho_Chi_Minh")


@pytest.fixture
def cfg(tmp_path):
    return {
        "_goc": str(tmp_path),
        "chung": {"thu_muc_du_lieu": "du_lieu"},
        "youtube": {"gio_dang": ["20:00"], "mui_gio": "Asia/Ho_Chi_Minh", "danh_muc": "24"},
    }


def vn(*a):
    return datetime(*a, tzinfo=VN).astimezone(UTC)


def test_khung_gio_ke_tiep_cung_ngay(cfg):
    kq = lich.gio_dang_ke_tiep(cfg, vn(2026, 12, 7, 10, 0))
    assert kq == vn(2026, 12, 7, 20, 0)
    assert kq.tzinfo is not None and kq.utcoffset() == timedelta(0)
    assert kq.astimezone(VN).hour == 20


def test_nhay_sang_ngay_sau(cfg):
    # 18:30 + 2h = 20:30 > 20:00 nen sang ngay sau
    assert lich.gio_dang_ke_tiep(cfg, vn(2026, 12, 7, 18, 30)) == vn(2026, 12, 8, 20, 0)


def test_khong_trung_slot_da_xep(cfg):
    now = vn(2026, 12, 7, 10, 0)
    g1 = lich.gio_dang_ke_tiep(cfg, now)
    lich.ghi_nhan(cfg, g1, "a", "A")
    g2 = lich.gio_dang_ke_tiep(cfg, now)
    assert g2 == vn(2026, 12, 8, 20, 0)
    lich.ghi_nhan(cfg, g2, "b", "B")
    assert lich.gio_dang_ke_tiep(cfg, now) == vn(2026, 12, 9, 20, 0)


def test_nhieu_khung_gio(cfg):
    cfg["youtube"]["gio_dang"] = ["20:00", "11:00"]
    now = vn(2026, 12, 7, 6, 0)
    g1 = lich.gio_dang_ke_tiep(cfg, now)
    assert g1 == vn(2026, 12, 7, 11, 0)
    lich.ghi_nhan(cfg, g1, "a", "A")
    assert lich.gio_dang_ke_tiep(cfg, now) == vn(2026, 12, 7, 20, 0)


def test_dung_mui_gio(cfg):
    cfg["youtube"]["mui_gio"] = "America/New_York"
    kq = lich.gio_dang_ke_tiep(cfg, datetime(2026, 12, 7, 0, 0, tzinfo=UTC))
    assert kq == datetime(2026, 12, 8, 1, 0, tzinfo=UTC)  # 20:00 EST = 01:00 UTC


def test_ghi_file_an_toan(cfg, tmp_path):
    lich.ghi_nhan(cfg, vn(2026, 12, 7, 20, 0), "vid1", "Tieu de")
    p = tmp_path / "du_lieu" / "lich_dang.json"
    assert p.exists()
    assert "2026-12-07T13:00:00Z" in p.read_text(encoding="utf-8")
    assert [f.name for f in p.parent.iterdir()] == ["lich_dang.json"]


class FakeReq:
    def __init__(self, resp):
        self.resp = resp
        self.n = 0

    def next_chunk(self):
        self.n += 1
        if self.n < 2:
            return mock.Mock(progress=lambda: 0.5), None
        return None, self.resp


class FakeYT:
    def __init__(self):
        self.body = None
        self.thumb = None
        self.req = FakeReq({"id": "VID123"})

    def videos(self):
        yt = self

        class V:
            def insert(self, part, body, media_body):
                yt.body = body
                yt.part = part
                return yt.req
        return V()

    def thumbnails(self):
        yt = self

        class T:
            def set(self, videoId, media_body):
                yt.thumb = videoId
                return mock.Mock(execute=lambda: {})
        return T()


def chay_tai_len(cfg, tmp_path, tieu_de, the, gio):
    v = tmp_path / "v.mp4"
    v.write_bytes(b"x")
    t = tmp_path / "t.jpg"
    t.write_bytes(b"x")
    yt = FakeYT()
    with mock.patch.object(youtube, "lay_dich_vu", return_value=yt), \
         mock.patch("googleapiclient.http.MediaFileUpload", mock.Mock()):
        vid = youtube.tai_len(cfg, v, t, tieu_de, "mo ta", the, gio)
    return vid, yt


def test_tai_len_hen_gio(cfg, tmp_path):
    gio = datetime(2026, 12, 8, 13, 0, tzinfo=UTC)
    vid, yt = chay_tai_len(cfg, tmp_path, "Tieu de", ["a", "b"], gio)
    assert vid == "VID123" and yt.thumb == "VID123"
    st = yt.body["status"]
    assert st["privacyStatus"] == "private"
    assert st["publishAt"] == "2026-12-08T13:00:00.000Z"
    assert st["selfDeclaredMadeForKids"] is False
    assert st["containsSyntheticMedia"] is True
    assert yt.body["snippet"]["defaultLanguage"] == "vi"


def test_tai_len_cong_khai_ngay(cfg, tmp_path):
    _, yt = chay_tai_len(cfg, tmp_path, "T", [], None)
    assert yt.body["status"]["privacyStatus"] == "public"
    assert "publishAt" not in yt.body["status"]


def test_cat_tieu_de_100(cfg, tmp_path):
    _, yt = chay_tai_len(cfg, tmp_path, "x" * 250, [], None)
    assert len(yt.body["snippet"]["title"]) == 100


def test_gioi_han_tag_480(cfg, tmp_path):
    the = [f"tag number {i:03d} dai dai" for i in range(100)]
    _, yt = chay_tai_len(cfg, tmp_path, "T", the, None)
    tags = yt.body["snippet"]["tags"]
    assert 0 < len(tags) < 100
    assert sum(len(t) for t in tags) + 3 * len(tags) <= 480


def test_loi_han_muc():
    from googleapiclient.errors import HttpError
    resp = mock.Mock(status=403)
    e = HttpError(resp, b'{"error":{"errors":[{"reason":"quotaExceeded"}]}}')
    with pytest.raises(youtube.LoiHanMuc):
        youtube._thu_lai(mock.Mock(side_effect=e), "x")


def test_thu_lai_loi_5xx():
    from googleapiclient.errors import HttpError
    e = HttpError(mock.Mock(status=503), b"{}")
    f = mock.Mock(side_effect=[e, e, "ok"])
    with mock.patch.object(youtube.time, "sleep"):
        assert youtube._thu_lai(f, "x") == "ok"
    assert f.call_count == 3
