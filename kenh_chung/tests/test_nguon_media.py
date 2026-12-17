import io

import pytest
import requests
from PIL import Image

from kenh_chung import nguon_media as nm


class Gia:
    def __init__(self, json_=None, content=b"", status=200, headers=None):
        self._j, self.content, self.status_code, self.headers = json_, content, status, headers or {}

    def json(self): return self._j
    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))
    def iter_content(self, n): yield self.content
    def __enter__(self): return self
    def __exit__(self, *a): pass


def anh_bytes(w, h):
    b = io.BytesIO()
    Image.new("RGB", (w, h), (10, 20, 30)).save(b, "JPEG")
    return b.getvalue()


def test_user_agent_co_email(cfg):
    assert "test@example.com" in nm.user_agent(cfg)


def test_429_retry_after(monkeypatch):
    cac = [Gia(status=429, headers={"Retry-After": "3"}), Gia(json_={"ok": 1})]
    ngu = []
    monkeypatch.setattr(nm.requests, "request", lambda *a, **k: cac.pop(0))
    monkeypatch.setattr(nm.time, "sleep", lambda s: ngu.append(s))
    assert nm.http_get("http://x").json() == {"ok": 1}
    assert ngu == [3]


def test_giay_phep_chi_pd_cc0():
    def m(ten, cp="False", hc=""):
        return {"LicenseShortName": {"value": ten}, "Copyrighted": {"value": cp}, "Restrictions": {"value": hc}}
    assert nm.giay_phep_cong_cong(m("Public domain"))
    assert nm.giay_phep_cong_cong(m("CC0"))
    assert nm.giay_phep_cong_cong(m("PD-USGov-NASA"))
    assert not nm.giay_phep_cong_cong(m("CC BY-SA 4.0", cp="True"))
    assert not nm.giay_phep_cong_cong(m("CC BY 2.0", cp="True"))
    assert not nm.giay_phep_cong_cong(m("Public domain", hc="personality"))


def test_tim_wikimedia_loc_giay_phep(monkeypatch, cfg):
    pages = {
        "1": {"index": 1, "title": "File:Moon.jpg", "imageinfo": [{"url": "http://u/moon.jpg", "width": 4000, "height": 3000,
              "mime": "image/jpeg", "thumburl": "http://u/t.jpg", "descriptionurl": "http://d/1",
              "extmetadata": {"LicenseShortName": {"value": "Public domain"}, "Copyrighted": {"value": "False"}}}]},
        "2": {"index": 2, "title": "File:Sun.jpg", "imageinfo": [{"url": "http://u/sun.jpg", "width": 4000, "height": 3000,
              "mime": "image/jpeg", "extmetadata": {"LicenseShortName": {"value": "CC BY-SA 4.0"}, "Copyrighted": {"value": "True"}}}]},
        "3": {"index": 3, "title": "File:Anim.gif", "imageinfo": [{"url": "http://u/a.gif", "width": 900, "height": 900,
              "mime": "image/gif", "extmetadata": {"LicenseShortName": {"value": "CC0"}, "Copyrighted": {"value": "False"}}}]},
    }
    monkeypatch.setattr(nm, "http_get", lambda *a, **k: Gia({"query": {"pages": pages}}))
    kq = nm.tim_wikimedia("moon", 5, cfg)
    assert [k["tieu_de"] for k in kq] == ["Moon.jpg"] and kq[0]["url_tai"] == "http://u/t.jpg"


def test_commons_qua_tai_thi_hoi_lai(monkeypatch, cfg):
    tra = [{"error": {"code": "cirrussearch-too-busy-error"}}, {"query": {"pages": {}}}]
    monkeypatch.setattr(nm, "http_get", lambda *a, **k: Gia(tra.pop(0)))
    monkeypatch.setattr(nm.time, "sleep", lambda s: None)
    assert nm.tim_wikimedia("moon", 5, cfg) == [] and not tra


def test_bao_tang_chi_lay_cc0(monkeypatch, cfg):
    def gia(url, cfg=None, **k):
        if "/search" in url:
            return Gia({"objectIDs": [1, 2]})
        if "/objects/" in url:
            return Gia({"title": "Scribe", "isPublicDomain": url.endswith("1"), "primaryImage": "http://u/1.jpg", "tags": [{"term": "Men"}]})
        im = {"print": {"url": "http://u/c.jpg", "width": "2048", "height": "1478"}}
        return Gia({"data": [{"id": 5, "title": "Goat", "share_license_status": "CC0", "images": im}, {"id": 6, "title": "X", "share_license_status": "Copyrighted", "images": im}]})
    monkeypatch.setattr(nm, "http_get", gia)
    assert [k["id"] for k in nm.tim_met("a", 5, cfg)] == ["1"]
    c = nm.tim_cleveland("a", 5, cfg)
    assert [k["id"] for k in c] == ["5"] and c[0]["rong"] == 2048


def test_nasa_chon_ban(monkeypatch, cfg):
    def gia(url, cfg=None, **k):
        if "/search" in url:
            return Gia({"collection": {"items": [{"data": [{"nasa_id": "PIA1", "title": "T", "description": "D"}],
                                                  "links": [{"href": "http://p"}]}]}})
        if "/asset/" in url:
            return Gia({"collection": {"items": [{"href": "http://images-assets.nasa.gov/video/V/V~orig.mp4"},
                                                 {"href": "http://images-assets.nasa.gov/video/V/V~large.mp4"},
                                                 {"href": "http://images-assets.nasa.gov/video/V/V~medium.mp4"},
                                                 {"href": "http://images-assets.nasa.gov/video/V/V~thumb.jpg"}]}})
        return Gia(headers={"Content-Length": "1000"})  # HEAD
    monkeypatch.setattr(nm, "http_get", gia)
    kq = nm.tim_nasa("jupiter", "video", 3, cfg)
    assert kq[0]["id"] == "PIA1" and kq[0]["loai"] == "video"
    assert nm.chon_ban_nasa(kq[0], cfg).endswith("V~large.mp4")  # large ưu tiên hơn orig cho video


def test_nasa_bo_ban_qua_nang(monkeypatch):
    def gia(url, cfg=None, **k):
        if "/asset/" in url:
            return Gia({"collection": {"items": [{"href": "http://a/V~large.mp4"}, {"href": "http://a/V~medium.mp4"}]}})
        return Gia(headers={"Content-Length": str(10 * 1024 ** 3 if "large" in url else 1000)})
    monkeypatch.setattr(nm, "http_get", gia)
    kq = {"id": "V", "loai": "video"}
    assert nm.chon_ban_nasa(kq).endswith("medium.mp4")


def test_loc_anh_nho():
    ds = [{"id": "a", "rong": 500, "cao": 400}, {"id": "b", "rong": 1920, "cao": 1080}, {"id": "c"}]
    assert [x["id"] for x in nm.loc_anh_nho(ds)] == ["b", "c"]
    nho = [{"id": "a", "rong": 500, "cao": 400}]
    assert nm.loc_anh_nho(nho) == nho  # không còn lựa chọn thì giữ


def test_tai_va_nguon_noi_bo(monkeypatch, cfg, tmp_path):
    monkeypatch.setattr(nm, "http_get", lambda *a, **k: Gia(content=anh_bytes(1200, 900)))
    kq = {"nguon": "wikimedia", "id": "File:Moon.jpg", "loai": "image", "url_tai": "http://u/moon.jpg",
          "giay_phep": "Public domain", "tac_gia": "X"}
    f = nm.tai(kq, tmp_path / "anh", cfg)
    assert f.exists() and f.suffix == ".jpg"
    nguon = nm.thu_muc_nguon_noi_bo(cfg) / (f.name + ".json")
    assert nguon.exists() and "Public domain" in nguon.read_text("utf-8")
    assert "nguon_noi_bo" in str(nguon)


def test_tai_bo_anh_nho(monkeypatch, cfg, tmp_path):
    monkeypatch.setattr(nm, "http_get", lambda *a, **k: Gia(content=anh_bytes(400, 300)))
    kq = {"nguon": "wikimedia", "id": "File:S.jpg", "loai": "image", "url_tai": "http://u/s.jpg"}
    assert nm.tai(kq, tmp_path, cfg) is None
    assert not list(tmp_path.glob("*.jpg"))


def test_tim_va_tai_loi_nguon(monkeypatch, cfg, tmp_path):
    monkeypatch.setattr(nm, "tim_nasa", lambda *a, **k: (_ for _ in ()).throw(requests.ConnectionError("x")))
    monkeypatch.setattr(nm, "tim_wikimedia", lambda *a, **k: [
        {"nguon": "wikimedia", "id": "File:A.jpg", "loai": "image", "url_tai": "http://u/a.jpg", "rong": 2000, "cao": 1500}])
    monkeypatch.setattr(nm, "http_get", lambda *a, **k: Gia(content=anh_bytes(1600, 900)))
    ra = nm.tim_va_tai(cfg, "moon", tmp_path, 2)
    assert len(ra) == 1
