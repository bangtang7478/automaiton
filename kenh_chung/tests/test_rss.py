from datetime import datetime, timezone

from kenh_chung import rss

FEED = """<?xml version="1.0"?><rss version="2.0"><channel><title>NASA News</title>
<item><title>Tin moi &amp; hay</title><link>http://a/1</link><description>&lt;p&gt;Tom tat &lt;b&gt;1&lt;/b&gt;&lt;/p&gt;</description>
<pubDate>Fri, 11 Dec 2026 05:00:00 GMT</pubDate></item>
<item><title>Tin cu</title><link>http://a/2</link><description>x</description><pubDate>Wed, 09 Dec 2026 05:00:00 GMT</pubDate></item>
<item><title>Khong ngay</title><link>http://a/3</link></item>
</channel></rss>"""
ATOM = """<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>Atom</title>
<entry><title>Atom 1</title><link href="http://b/1"/><updated>2026-12-11T06:00:00Z</updated><summary>S</summary></entry></feed>"""
BAY_GIO = datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc)


def test_loc_24h_va_chuan_hoa():
    kq = rss.phan_tich_feed(FEED, gio=24, bay_gio=BAY_GIO)
    assert len(kq) == 1
    assert kq[0] == {"tieu_de": "Tin moi & hay", "url": "http://a/1", "tom_tat": "Tom tat 1",
                     "ngay": "2026-12-11T05:00:00Z", "nguon": "NASA News"}
    assert len(rss.phan_tich_feed(FEED, gio=100, bay_gio=BAY_GIO)) == 2  # tin không ngày luôn bị bỏ


def test_atom_va_ten_nguon():
    kq = rss.phan_tich_feed(ATOM, nguon="Kênh B", bay_gio=BAY_GIO)
    assert kq[0]["nguon"] == "Kênh B" and kq[0]["url"] == "http://b/1"


def test_doc_nhieu_nguon(monkeypatch):
    class R:
        def __init__(s, c): s.content = c
        def raise_for_status(s): pass
    def get(url, **k):
        if "loi" in url:
            raise OSError("hỏng")
        return R((ATOM if "atom" in url else FEED).encode())
    monkeypatch.setattr(rss.requests, "get", get)
    kq = rss.doc_nhieu_nguon([{"ten": "A", "rss": "http://atom"}, {"ten": "L", "rss": "http://loi"}], gio=None)
    assert [x["url"] for x in kq if x["nguon"] == "A"] == ["http://b/1"]


def test_noi_dung_bai():
    html = "<html><body><nav>menu</nav><article><h1>Tieu de</h1><p>" + "Noi dung bai bao quan trong. " * 30 + \
           "</p></article><footer>ban quyen</footer></body></html>"
    t = rss.noi_dung_bai("http://x", html_san=html)
    assert "Noi dung bai bao quan trong" in t
    assert "<p>" not in t
