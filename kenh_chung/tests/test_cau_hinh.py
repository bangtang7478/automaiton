from pathlib import Path

from kenh_chung import cau_hinh


def test_doc_goi_kenh_va_mac_dinh(cfg):
    assert cfg["kenh"]["ma"] == "thu"
    assert cfg["video"]["fps"] == 30          # từ mặc định chung
    assert cfg["mau"]["nhan"] == [0, 229, 255]  # từ kênh
    assert cfg["youtube"]["gio_dang"] == ["08:00"]
    assert cfg["youtube"]["danh_muc"] == "25"


def test_duong_dan_theo_kenh(cfg, tmp_path):
    dl = cau_hinh.duong_du_lieu(cfg)
    assert dl == tmp_path / "goc" / "du_lieu" / "thu" and dl.is_dir()
    assert cau_hinh.duong_dau_ra(cfg) == tmp_path / "goc" / "dau_ra" / "thu"
    assert cau_hinh.duong_token(cfg) == dl / "token.json"
    assert cau_hinh.duong_client_secret(cfg) == dl / "client_secret.json"


def test_cau_hinh_rieng_de_len(tmp_path):
    (tmp_path / "goc" / "du_lieu" / "thu").mkdir(parents=True)
    (tmp_path / "goc" / "du_lieu" / "thu" / "cau_hinh_rieng.toml").write_text('[video]\nfps = 24\n[giong]\nphat_am = {NASA = "nasa"}\n')
    c = cau_hinh.doc("kenh_thu")
    assert c["video"]["fps"] == 24 and c["video"]["crf"] == 23
    assert c["giong"]["phat_am"] == {"NASA": "nasa"}


def test_font_co_dau():
    from PIL import ImageFont
    f = ImageFont.truetype(cau_hinh.duong_font(), 40)
    assert f.getlength("Việt Nam ếỡ") > 100
