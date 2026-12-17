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


TIN_BAO = dict(tieu_de="Twin Cyclones, Opposite Spin", ngay="2026-12-11T05:00:00Z",
               van_ban="Kaani, north of the equator, turned counterclockwise, while Bertrand spun clockwise over the Indian Ocean. " * 10)


def kq_nasa(id_, tieu_de, ngay, loai="image", mo_ta=""):
    return {"nguon": "nasa", "id": id_, "tieu_de": tieu_de, "mo_ta": mo_ta, "ngay": ngay, "loai": loai}


def test_ten_su_kien_lay_ten_rieng_tu_bai():
    ten = hinh.ten_su_kien(tin_mau(**TIN_BAO))
    assert {"kaani", "bertrand"} <= ten and "the" not in ten


def test_media_cu_cua_su_kien_khac_bi_loai():
    t = tin_mau(**TIN_BAO)
    assert not hinh.media_hop_le(kq_nasa("a", "Winston Over Fiji", "2016-02-29T00:00:00Z", "video", "Tropical cyclone"), t)
    assert not hinh.media_hop_le(kq_nasa("b", "Tropical cyclone Pam", "2015-03-14T00:00:00Z"), t)
    # mới nhưng không khớp tên sự kiện
    assert not hinh.media_hop_le(kq_nasa("c", "Hurricane from orbit", "2026-12-08T00:00:00Z"), t)
    # khớp tên nhưng cũ hơn 14 ngày
    assert not hinh.media_hop_le(kq_nasa("d", "Cyclone Kaani earlier pass", "2026-11-20T00:00:00Z"), t)


def test_media_ten_khop_va_moi_duoc_nhan():
    t = tin_mau(**TIN_BAO)
    assert hinh.media_hop_le(kq_nasa("e", "Cyclone Kaani approaches the Maldives", "2026-12-09T08:30:00Z"), t)
    assert hinh.media_hop_le(kq_nasa("f", "Bertrand over the Indian Ocean", "2026-12-04T00:00:00Z"), t)


def test_ngoai_le_phan_cung_dung_ten_duoc_dung_du_cu():
    t = tin_mau(tieu_de="Space station tests welding for Moon bases", ngay="2026-12-10T00:00:00Z",
                van_ban="NASA says the International Space Station is testing welding. " * 20)
    assert hinh.media_hop_le(kq_nasa("g", "International Space Station (ISS)", "2011-05-01T00:00:00Z"), t)
    # ngoại lệ chỉ cho ẢNH phần cứng, không cho video cũ
    assert not hinh.media_hop_le(kq_nasa("g2", "Olympics on the International Space Station", "2018-05-01T00:00:00Z", "video"), t, loai="video")
    assert not hinh.media_hop_le(kq_nasa("h", "Apollo 11 launch", "1969-07-16T00:00:00Z"), t)


def test_bo_clip_co_chu_ten_nguoi_cai_san():
    t = tin_mau(tieu_de="Space station tests", ngay="2026-12-10T00:00:00Z", van_ban="International Space Station tests. " * 20)
    assert not hinh.media_hop_le(kq_nasa("i", "International Space Station", "2026-12-09T00:00:00Z", "video", "Interview with a meteorologist"), t)
    assert not hinh.media_hop_le(kq_nasa("j", "#AskNASA - What is the International Space Station?", "2026-12-09T00:00:00Z", "video"), t)


def _gia_mang(monkeypatch, ds_nasa):
    from kenh_chung import nguon_media

    def tim(tu_khoa, loai="image", so_luong=10, cfg=None):
        return [dict(k, loai=loai) for k in ds_nasa if k.get("loai", loai) == loai]

    def tai(kq, thu_muc, cfg=None):
        p = Path(thu_muc) / (kq["id"] + (".mp4" if kq["loai"] == "video" else ".jpg"))
        p.parent.mkdir(parents=True, exist_ok=True)
        Image.linear_gradient("L").resize((1600, 900)).convert("RGB").save(p) if kq["loai"] == "image" else p.write_bytes(b"x")
        return p
    monkeypatch.setattr(nguon_media, "tim_nasa", tim)
    monkeypatch.setattr(nguon_media, "tai", tai)


def test_lay_media_chi_nhan_moi_khop_ten_con_lai_la_do_hoa(cfg, tmp_path, monkeypatch):
    _gia_mang(monkeypatch, [kq_nasa("cu", "Winston Over Fiji", "2016-02-29T00:00:00Z", "video", "cyclone"),
                            kq_nasa("moi", "Cyclone Kaani seen by satellite", "2026-12-09T00:00:00Z", "image")])
    kb = {"title": "Twin cyclones", "key_number": "1,200 km apart", "media_queries": ["tropical cyclone"]}
    ds = hinh.lay_media(cfg, tin_mau(**TIN_BAO), kb, tmp_path / "m")
    ids = [m.get("id") for m in ds]
    assert "cu" not in ids and "moi" in ids
    assert [m["loai"] for m in ds].count("do_hoa") >= 1 and len(ds) >= 2          # thiếu thì tự vẽ, không lấy media cũ
    assert all(Path(m["file"]).exists() for m in ds)


def test_lay_media_khong_co_gi_thi_toan_do_hoa(cfg, tmp_path, monkeypatch):
    _gia_mang(monkeypatch, [kq_nasa("cu", "Winston Over Fiji", "2016-02-29T00:00:00Z", "video")])
    ds = hinh.lay_media(cfg, tin_mau(**TIN_BAO), None, tmp_path / "m")
    assert ds and all(m["loai"] == "do_hoa" for m in ds)


def test_anh_nen_thumbnail_uu_tien_anh(tmp_path):
    a = tmp_path / "a.jpg"
    Image.new("RGB", (100, 100)).save(a)
    assert hinh.anh_nen_thumbnail([{"file": tmp_path / "v.mp4", "loai": "video"}, {"file": a, "loai": "image"}], tmp_path) == a


def test_anh_cu_khac_thang_bi_loai_khi_biet_ngay():
    html = HTML_BAI.replace("2026/12/thuoc-bai", "2023/02/thuoc-bai")
    assert any("thuoc-bai" in u for u in hinh.anh_bai_viet(html, "https://www.nasa.gov/missions/x/"))
    ds = hinh.anh_bai_viet(html, "https://www.nasa.gov/missions/x/", "2026-12-10T16:30:00Z")
    assert not any("thuoc-bai" in u for u in ds) and any(u.endswith("ban_goc_lrg.jpg") for u in ds)


def test_the_so_khong_lap_noi_dung(tmp_path):
    from kenh_tin_khoa_hoc import do_hoa
    t = tin_mau(**TIN_BAO, anh_urls=[])
    ds = do_hoa.tao_the(t, {"key_number": "1,200 km apart", "title": "x"}, tmp_path, 5)
    assert len(ds) == len({m["file"].name for m in ds}) <= 5
    ds2 = do_hoa.tao_the(t, {"key_number": "1,200 km apart"}, tmp_path / "b", 5)
    assert len(ds2) == len(ds)  # chỉ có 1 thẻ số duy nhất -> không nhân bản cho đủ chỗ


def test_cat_zoom_ra_ba_khung_khac_nhau(tmp_path):
    a = tmp_path / "a.jpg"
    Image.effect_noise((1600, 1200), 60).convert("RGB").save(a)
    zs = hinh.cat_zoom(a, tmp_path / "z")
    assert len(zs) == 3 and len({z.read_bytes() for z in zs}) == 3
    assert all(Image.open(z).size == (960, 720) for z in zs)


def test_ban_do_cap_bao_chi_cho_tin_cap_bao_hai_ban_cau(tmp_path, cfg):
    from kenh_tin_khoa_hoc import do_hoa
    bao = tin_mau(van_ban="Kaani, north of the equator, turned counterclockwise, while Bertrand, south of the imaginary line, spun clockwise.")
    assert do_hoa.phat_hien_cap_bao(bao) == ("Kaani", "Bertrand")
    assert do_hoa.phat_hien_cap_bao(tin_mau()) is None and do_hoa.ban_do_cap_bao(tin_mau(), tmp_path / "x.mp4", cfg) is None
    im = do_hoa.ve_khung_ban_do(0.3, "Kaani", "Bertrand", cfg)
    assert im.size == (1040, 840) and len(set(im.resize((40, 40)).getdata())) > 10
    mp4 = do_hoa.ban_do_cap_bao(bao, tmp_path / "b.mp4", cfg, giay=1, fps=5)
    assert mp4.exists() and mp4.stat().st_size > 1000


def test_bo_anh_toi_va_anh_le_lat(tmp_path):
    Image.new("RGB", (1600, 900), (6, 6, 8)).save(tmp_path / "toi.jpg")
    Image.linear_gradient("L").resize((1600, 900)).convert("RGB").save(tmp_path / "ro.jpg")
    assert not hinh.anh_du_sang(tmp_path / "toi.jpg") and hinh.anh_du_sang(tmp_path / "ro.jpg")
    t = tin_mau(tieu_de="NASA's SkyFall Mission Completes Testing", ngay="2026-12-16T18:00:00Z",
                van_ban="NASA tested SkyFall rotors at Langley in Virginia. The International Space Station was not involved. SkyFall flies to Mars.")
    assert hinh.ten_chinh(t) == {"skyfall"} and hinh.ten_phan_cung(t) == set()
    le = {"tieu_de": "NASA and Virginia Sign Agreement", "mo_ta": "Officials at Langley, SkyFall", "ngay": "2026-12-15"}
    that = {"tieu_de": "SkyFall rotor in the tunnel", "mo_ta": "", "ngay": "2026-12-15"}
    assert not hinh.media_hop_le(le, t, hinh.ten_chinh(t), set()) and hinh.media_hop_le(that, t, hinh.ten_chinh(t), set())


def test_anh_cu_do_ve_tinh_chup_khong_dung_cho_tin_ve_ve_tinh():
    t = tin_mau(tieu_de="Terra's Parting Shot", ngay="2026-12-17T05:00:00Z", van_ban="Terra has ended. Terra flew for years.")
    cu = {"tieu_de": "California fire scar", "mo_ta": "Image captured by Terra over Moreno Valley", "ngay": "2013-05-01"}
    chinh_no = {"tieu_de": "Artist's concept of the Terra spacecraft", "mo_ta": "", "ngay": "1999-12-01"}
    assert not hinh.media_hop_le(cu, t) and hinh.media_hop_le(chinh_no, t)

    h = tin_mau(tieu_de="NASA's Hubble Catches an Exploding Star", ngay="2026-12-16T18:00:00Z", van_ban="Hubble saw it. Hubble came back.")
    assert not hinh.media_hop_le({"tieu_de": "Hubble's Best Image of Mars", "mo_ta": "March 1997", "ngay": "1997-03-10"}, h)
    assert hinh.media_hop_le({"tieu_de": "Hubble Space Telescope in orbit", "mo_ta": "", "ngay": "2009-05-19"}, h)
