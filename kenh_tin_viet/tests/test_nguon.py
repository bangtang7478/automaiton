from datetime import datetime, timezone

import requests

from kenh_tin_viet import nguon

BAY = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
RSS_CP = """<?xml version="1.0"?><rss version="2.0"><channel><title>Chính phủ</title>
<item><title><![CDATA[Phê duyệt Chiến lược Ngoại giao văn hóa]]></title><link>https://baochinhphu.vn/a.htm</link>
<description><![CDATA[Tóm tắt A]]></description><pubDate>12/11/2026 6:30:00 PM</pubDate></item>
<item><title>Tin cũ hơn 24 giờ</title><link>https://baochinhphu.vn/b.htm</link><pubDate>12/09/2026 1:00:00 AM</pubDate></item>
<item><title>Không có ngày</title><link>https://baochinhphu.vn/c.htm</link></item>
</channel></rss>"""
RSS_VTV = """<?xml version="1.0"?><rss version="2.0"><channel><title>VTV</title>
<item><title>Tin VTV</title><link>https://vtv.vn/x.htm</link><pubDate>Fri, 11 Dec 2026 18:37:00 +07</pubDate></item>
</channel></rss>"""


def test_doc_ngay_cac_kieu():
    # 6:30 PM giờ VN = 11:30 UTC
    assert nguon.doc_ngay("12/11/2026 6:30:00 PM") == datetime(2026, 12, 11, 11, 30, tzinfo=timezone.utc)
    assert nguon.doc_ngay("12/11/2026 12:05:00 AM") == datetime(2026, 12, 10, 17, 5, tzinfo=timezone.utc)
    assert nguon.doc_ngay("Fri, 11 Dec 2026 18:37:00 +07") == datetime(2026, 12, 11, 11, 37, tzinfo=timezone.utc)
    assert nguon.doc_ngay("Fri, 11 Dec 2026 18:37:00 +0700") == datetime(2026, 12, 11, 11, 37, tzinfo=timezone.utc)
    assert nguon.doc_ngay("2026-12-11T18:00:00") == datetime(2026, 12, 11, 11, 0, tzinfo=timezone.utc)
    assert nguon.doc_ngay("13/11/2026 6:30:00 PM") is not None  # DD/MM
    assert nguon.doc_ngay("rác") is None


def test_phan_tich_chi_giu_tin_24h_co_ngay():
    ds = nguon.phan_tich(RSS_CP, nguon.tim_nguon("baochinhphu"), 24, BAY)
    assert [t["tieu_de"] for t in ds] == ["Phê duyệt Chiến lược Ngoại giao văn hóa"]
    assert ds[0]["loai"] == "co_quan" and ds[0]["doc"] == "Báo Chính phủ" and ds[0]["ngay"] == "2026-12-11T11:30:00Z"
    assert nguon.phan_tich(RSS_VTV, nguon.tim_nguon("vtv"), 24, BAY)[0]["ma_nguon"] == "vtv"


def test_doc_tat_ca_mot_feed_loi_khong_lam_hong_ca_luot(monkeypatch):
    class R:
        def __init__(self, nd): self.content = nd.encode()
        def raise_for_status(self): pass

    def get(url, **kw):
        if "vtv.vn" in url:
            raise requests.ConnectionError("chết")
        return R(RSS_CP)

    monkeypatch.setattr(nguon.requests, "get", get)
    ds = [n for n in nguon.NGUON if n["ma"] in ("baochinhphu", "vtv", "vov")]
    # đặt "bay_gio" để tin mẫu còn trong 24 giờ
    tin, bc = nguon.doc_tat_ca(None, 24, BAY, ds)
    assert len(tin) == 1 and tin[0]["ma_nguon"] == "baochinhphu"       # url trùng giữa các feed chỉ tính một lần
    assert any("LỖI" in str(v) for v in bc["vtv"].values())
    assert bc["vov"] == {"tat": 0}


def test_nguon_vov_vnexpress_tat_va_ghi_chu():
    tat = {n["ma"] for n in nguon.NGUON if not n.get("bat", True)}
    assert tat == {"vov", "vnexpress"}
    assert all(m in nguon.GHI_CHU_FEED and "CHẾT" in nguon.GHI_CHU_FEED[m] for m in tat)
    co_quan = {n["ma"] for n in nguon.NGUON if n["loai"] == "co_quan"}
    assert co_quan == {"baochinhphu", "vietnamplus", "vtv", "nhandan", "vov"}
    assert {n["ma"] for n in nguon.NGUON if n["loai"] == "bao_lon"} == {"tuoitre", "thanhnien", "dantri", "vnexpress"}


def test_boc_bai_lay_than_bai_khong_lay_menu():
    menu = "".join(f"<li>- Tỉnh {i}</li>" for i in range(40))
    html = (f"<html><body><ul>{menu}</ul><h2 data-role='sapo'>(Chinhphu.vn) - Việt Nam viện trợ khẩn cấp 50.000 USD cho người dân vùng động đất ở Panama.</h2>"
            "<div data-role='content'><p>Trận động đất có độ lớn 7,5 xảy ra vào trưa 9/10 theo giờ địa phương.</p></div></body></html>")
    txt = nguon.boc_bai(html)
    assert "50.000 USD" in txt and "7,5" in txt and "Tỉnh 3" not in txt
    assert nguon._la_menu("\n".join(f"- Tỉnh {i}" for i in range(30))) and not nguon._la_menu(txt)
    assert nguon.boc_bai("<html><body><p>abc</p></body></html>") == ""


def test_danh_sach_tin_lien_quan_khong_phai_bai():
    ds = "\n".join(f"Lãnh đạo dự hội nghị triển khai nhiệm vụ của ngành số {i} 16/12/2026 15:1{i}" for i in range(8))
    assert nguon._la_menu(ds)
