from datetime import datetime, timezone

import requests

from kenh_tin_khoa_hoc import nguon

BAY_GIO = datetime(2026, 12, 11, 6, 0, tzinfo=timezone.utc)

RSS = b"""<?xml version="1.0"?><rss version="2.0" xmlns:a="x"xmlns:media="http://search.yahoo.com/mrss/"><channel><title>T</title>
<item><title>Fresh story</title><link>https://www.nasa.gov/fresh/</link><pubDate>Fri, 11 Dec 2026 01:00:00 +0000</pubDate><description>d</description></item>
<item><title>Old story</title><link>https://www.nasa.gov/old/</link><pubDate>Wed, 09 Dec 2026 01:00:00 +0000</pubDate></item>
<item><title>APOD: 2026 December 11 - Galaxies</title><link>https://science.nasa.gov/image-article/apod/</link><pubDate>Fri, 11 Dec 2026 02:00:00 +0000</pubDate></item>
<item><title>Christopher Teubert</title><link>https://www.nasa.gov/people/christopher-teubert/</link><pubDate>Fri, 11 Dec 2026 02:00:00 +0000</pubDate></item>
<item><title>No date</title><link>https://www.nasa.gov/nodate/</link></item></channel></rss>"""


class FakeResp:
    def __init__(self, content=b"", text="", js=None, code=200):
        self.content, self.text, self._js, self.status_code = content, text, js, code

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))

    def json(self):
        return self._js


def test_sua_feed_xmlns_dinh_nhau():
    # feedparser không đọc được nếu chưa sửa
    import feedparser
    assert feedparser.parse(RSS).bozo == 1
    d = feedparser.parse(nguon.sua_feed(RSS))
    assert d.bozo == 0 and len(d.entries) == 5


def test_doc_feed_loc_24h_va_bo_khong_phai_tin(cfg, monkeypatch):
    monkeypatch.setattr(nguon.requests, "get", lambda *a, **k: FakeResp(content=RSS))
    ds = nguon.thu_thap_rss = nguon.doc_feed_rss(cfg, 24, [{"ten": "NASA", "rss": "u"}], BAY_GIO)
    tieu_de = [t["tieu_de"] for t in ds]
    assert "Fresh story" in tieu_de and "Old story" not in tieu_de and "No date" not in tieu_de
    assert all(not t["chi_chu"] for t in ds)
    assert [t["tieu_de"] for t in ds if nguon.la_tin(t)] == ["Fresh story"]


def test_chi_chu_duoc_ghi_nhan(cfg, monkeypatch):
    monkeypatch.setattr(nguon.requests, "get", lambda *a, **k: FakeResp(content=RSS))
    ds = nguon.doc_feed_rss(cfg, 24, [{"ten": "ESA", "rss": "u", "chi_chu": True}], BAY_GIO)
    assert ds and all(t["chi_chu"] for t in ds)


def test_feed_chet_khong_lam_hong_ca_luot(cfg, monkeypatch):
    def get(url, **k):
        if "chet" in url:
            return FakeResp(code=404)
        return FakeResp(content=RSS)
    monkeypatch.setattr(nguon.requests, "get", get)
    ds = nguon.doc_feed_rss(cfg, 24, [{"ten": "A", "rss": "chet"}, {"ten": "B", "rss": "song"}], BAY_GIO)
    assert {t["nguon"] for t in ds} == {"B"}


NOAA = """<div><article class="c-teaser"><a href="/news-release/noaa-moi"><img/></a><h3><a href="/news-release/noaa-moi">NOAA new tool maps floods</a></h3>
<time datetime="2026-12-11T03:00:00Z">Dec 11</time></article>
<article class="c-teaser"><a href="/news-release/noaa-cu">x</a><h3><a href="/news-release/noaa-cu">Old one</a></h3><time datetime="2026-11-24T12:00:00Z">Nov 24</time></article></div>"""


def test_trang_noaa_chi_lay_tin_24h():
    ds = nguon.phan_tich_trang_noaa(NOAA, 24, BAY_GIO)
    assert [t["url"] for t in ds] == ["https://www.noaa.gov/news-release/noaa-moi"]
    assert ds[0]["tieu_de"] == "NOAA new tool maps floods" and ds[0]["nguon"] == "NOAA"


GEO = {"features": [
    {"properties": {"mag": 7.1, "place": "50 km S of Somewhere, Chile", "time": int(datetime(2026, 12, 11, 2, tzinfo=timezone.utc).timestamp() * 1000),
                    "url": "https://earthquake.usgs.gov/e1", "tsunami": 1, "alert": "orange", "felt": 1200},
     "geometry": {"coordinates": [1, 2, 35.0]}},
    {"properties": {"mag": 5.2, "place": "Alaska", "time": int(datetime(2026, 12, 11, 2, tzinfo=timezone.utc).timestamp() * 1000), "url": "e2"}},
    {"properties": {"mag": 6.4, "place": "Old", "time": int(datetime(2026, 12, 8, 2, tzinfo=timezone.utc).timestamp() * 1000), "url": "e3"}}]}


def test_dong_dat_chi_lay_m6_tro_len_trong_24h():
    ds = nguon.phan_tich_dong_dat(GEO, 24, BAY_GIO)
    assert len(ds) == 1 and ds[0]["mag"] == 7.1
    assert "magnitude 7.1" in ds[0]["van_ban"] and "tsunami" in ds[0]["van_ban"].lower()
    diem, ly_do = nguon.cham_diem(ds[0])
    assert diem >= 5 and ly_do


def test_cham_diem_tin_nong():
    cases = {
        "NASA Crew-12 Launches to the Space Station": True,
        "Webb Captures First-Ever Direct Image of Exoplanet": True,
        "Volcano erupts in Indonesia sending ash into the sky": True,
        "Super Typhoon strengthens to Category 5": True,
        "Study published in Nature finds new ocean current": True,
        "NASA volunteers co-authored papers": False,
        "NSF awards funding to expand student participation": False,
    }
    for tieu_de, nong in cases.items():
        d, _ = nguon.cham_diem({"tieu_de": tieu_de, "tom_tat": "", "van_ban": ""})
        assert (d >= 3) == nong, (tieu_de, d)


def test_dong_dat_nho_hon_65_it_diem():
    d65, _ = nguon.cham_diem({"tieu_de": "x", "mag": 6.5, "van_ban": ""})
    d62, _ = nguon.cham_diem({"tieu_de": "x", "mag": 6.2, "van_ban": ""})
    assert d65 >= 3 > d62


def test_thu_thap_bo_trung_url(cfg, monkeypatch):
    t = {"tieu_de": "A story", "url": "https://x/a/", "ngay": "2026-12-11T01:00:00Z", "nguon": "n", "tom_tat": ""}
    monkeypatch.setattr(nguon, "doc_feed_rss", lambda *a, **k: [dict(t), dict(t, url="https://x/a")])
    monkeypatch.setattr(nguon, "doc_trang_noaa", lambda *a, **k: [])
    monkeypatch.setattr(nguon, "doc_dong_dat", lambda *a, **k: [])
    assert len(nguon.thu_thap(cfg, BAY_GIO)) == 1


def test_danh_sach_nguon_co_thay_the_eurekalert():
    urls = [n["rss"] for n in nguon.NGUON_RSS]
    assert not any("eurekalert" in u for u in urls)
    assert any("eso.org" in u for u in urls) and any("mit.edu" in u for u in urls)
    assert all(n.get("chi_chu") for n in nguon.NGUON_RSS if "esa.int" in n["rss"])


def test_bo_bai_tay_ban_nha_va_trang_moi_phong_van():
    from kenh_tin_khoa_hoc import nguon as n
    assert not n.la_tieng_anh("Envía tu nombre con Artemis") and n.la_tieng_anh("Terra's Parting Shot")
    assert n.la_tieng_anh("NASA Maps Los Angeles Fires")
    assert not n.bai_dung_duoc("Interview Details: One-on-one, remote interviews are available") and n.bai_dung_duoc("A normal story.")
