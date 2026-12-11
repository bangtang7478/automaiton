from pathlib import Path

from PIL import Image

from kenh_tin_khoa_hoc import hinh
from .ham import tin_mau

HTML_BAI = """<html><head><meta property="og:image" content="https://science.nasa.gov/dynamicimage/x/hero_th.jpg?w=720&h=480" /></head><body>
<div class="entry-content">
<figure><img src="https://www.nasa.gov/wp-content/uploads/2026/12/thuoc-bai-1024x768.jpg" srcset="https://www.nasa.gov/wp-content/uploads/2026/12/thuoc-bai-300x200.jpg 300w, https://www.nasa.gov/wp-content/uploads/2026/12/thuoc-bai.jpg 2000w"/>
<figcaption>Credit: NASA/JPL-Caltech</figcaption></figure>
<figure><img src="https://www.nasa.gov/wp-content/uploads/2026/12/hang-tu-nhan.jpg"/><figcaption>Credit: Boeing</figcaption></figure>
<p>Text <a href="https://assets.science.nasa.gov/content/dam/science/esd/eo/images/iotd/2026/s/ban_goc_lrg.jpg">download</a></p>
<p><a href="https://example.com/anh.jpg">ngoai</a></p>
</div>
<div class="hds-related-articles"><figure><img src="https://www.nasa.gov/wp-content/uploads/2026/12/bai-lien-quan.jpg"/></figure></div>
</body></html>"""


def test_anh_bai_viet_chi_lay_than_bai_va_credit_nasa():
    ds = hinh.anh_bai_viet(HTML_BAI, "https://www.nasa.gov/missions/x/")
    assert "https://www.nasa.gov/wp-content/uploads/2026/12/thuoc-bai.jpg" in ds     # bản gốc, không phải thumbnail
    assert any(u.endswith("ban_goc_lrg.jpg") for u in ds)
    assert not any("hang-tu-nhan" in u for u in ds)                                   # Credit: Boeing
    assert not any("bai-lien-quan" in u for u in ds)                                  # khối bài liên quan
    assert not any("example.com" in u for u in ds)
    assert ds[0].endswith("_lrg.jpg")                                                 # bản lớn Earth Observatory lên đầu


def test_anh_bai_viet_khong_ap_dung_ngoai_nasa():
    assert hinh.anh_bai_viet(HTML_BAI, "https://www.noaa.gov/news-release/x") == []
    assert hinh.anh_bai_viet(HTML_BAI, "https://www.esa.int/x") == []


def test_dung_chu_de():
    tu = hinh.tu_khoa_chu_de(tin_mau(tieu_de="Twin Cyclones, Opposite Spin"), {"title": "x", "media_queries": ["tropical cyclone satellite"]})
    assert {"twin", "cyclon", "opposite"} <= tu["loi"] and {"tropical", "satellite"} <= tu["tat_ca"]
    assert hinh.dung_chu_de({"tieu_de": "Tropical Cyclone seen from ISS", "mo_ta": ""}, tu)
    assert not hinh.dung_chu_de({"tieu_de": "Apollo 11 launch", "mo_ta": "Saturn V"}, tu)
    # cyclone chỉ nằm cuối một mô tả dài (danh sách bão) thì không tính
    assert not hinh.dung_chu_de({"tieu_de": "GPM 2015: One Year of Storms", "mo_ta": "A look back at the storms. " * 12 + "Tropical Cyclone Pam, Twin"}, tu)
    # chỉ trùng từ trong cụm tìm kiếm (satellite) mà không liên quan tiêu đề tin thì loại
    assert not hinh.dung_chu_de({"tieu_de": "Tropical exoplanet satellite animation", "mo_ta": ""}, tu)


def _gia_nasa(monkeypatch, tmp_path, video=True):
    from kenh_chung import nguon_media

    def tim(tu_khoa, loai="image", so_luong=10, cfg=None):
        if loai == "video":
            return [{"nguon": "nasa", "id": "vid1", "tieu_de": "Tropical cyclone from orbit", "mo_ta": "", "loai": "video"},
                    {"nguon": "nasa", "id": "vid2", "tieu_de": "Apollo launch", "mo_ta": "", "loai": "video"}] if video else []
        return [{"nguon": "nasa", "id": "img1", "tieu_de": "Tropical cyclone satellite view", "mo_ta": "", "loai": "image", "rong": 2000, "cao": 1500}]

    def tai(kq, thu_muc, cfg=None):
        p = Path(thu_muc) / (kq["id"] + (".mp4" if kq["loai"] == "video" else ".jpg"))
        p.parent.mkdir(parents=True, exist_ok=True)
        if kq["loai"] == "image":
            Image.new("RGB", (1600, 900), "blue").save(p)
        else:
            p.write_bytes(b"x")
        return p
    monkeypatch.setattr(nguon_media, "tim_nasa", tim)
    monkeypatch.setattr(nguon_media, "tim_wikimedia", lambda *a, **k: [])
    monkeypatch.setattr(nguon_media, "tai", tai)


def test_lay_media_uu_tien_video_dung_chu_de_va_xen_anh(cfg, tmp_path, monkeypatch):
    _gia_nasa(monkeypatch, tmp_path)
    kb = {"title": "Twin cyclones", "media_queries": ["tropical cyclone"]}
    ds = hinh.lay_media(cfg, tin_mau(tieu_de="Twin Cyclones, Opposite Spin"), kb, tmp_path / "m")
    loai = [m["loai"] for m in ds]
    assert "video" in loai and "image" in loai
    assert [m["id"] for m in ds if m["loai"] == "video"] == ["vid1"]   # vid2 (Apollo) lạc đề bị loại


def test_lay_media_rong_neu_khong_co_hinh_dung_chu_de(cfg, tmp_path, monkeypatch):
    from kenh_chung import nguon_media
    monkeypatch.setattr(nguon_media, "tim_nasa", lambda *a, **k: [{"nguon": "nasa", "id": "z", "tieu_de": "Apollo", "mo_ta": "", "loai": "image"}])
    monkeypatch.setattr(nguon_media, "tim_wikimedia", lambda *a, **k: [])
    assert hinh.lay_media(cfg, tin_mau(tieu_de="Twin Cyclones, Opposite Spin"), None, tmp_path / "m") == []


def test_anh_nen_thumbnail_uu_tien_anh(tmp_path):
    a = tmp_path / "a.jpg"
    Image.new("RGB", (100, 100)).save(a)
    assert hinh.anh_nen_thumbnail([{"file": tmp_path / "v.mp4", "loai": "video"}, {"file": a, "loai": "image"}], tmp_path) == a


def test_anh_cu_khac_thang_bi_loai_khi_biet_ngay():
    html = HTML_BAI.replace("2026/12/thuoc-bai", "2023/02/thuoc-bai")
    assert any("thuoc-bai" in u for u in hinh.anh_bai_viet(html, "https://www.nasa.gov/missions/x/"))
    ds = hinh.anh_bai_viet(html, "https://www.nasa.gov/missions/x/", "2026-12-10T16:30:00Z")
    assert not any("thuoc-bai" in u for u in ds) and any(u.endswith("ban_goc_lrg.jpg") for u in ds)
