import json
import re
from pathlib import Path
from urllib.parse import urlsplit

from kenh_chung import trang_thai
from kenh_trai_dat import kenh

CHU_DE = json.loads((Path(__file__).resolve().parents[1] / "chu_de.json").read_text("utf-8"))
MIEN_CHINH_PHU = re.compile(r"(^|\.)(usgs\.gov|noaa\.gov|nasa\.gov|weather\.gov|climate\.gov|tsunami\.gov|nhc\.noaa\.gov|modaps\.eosdis\.nasa\.gov)$")


def test_du_chu_de_va_nguon_chinh_thong():
    assert len(CHU_DE) >= 100
    assert len({c["id"] for c in CHU_DE}) == len(CHU_DE)
    for c in CHU_DE:
        assert c["tieu_de"] and c["nhom"]
        for u in [c["url"]] + c.get("them", []):
            p = urlsplit(u)
            assert p.scheme == "https" and MIEN_CHINH_PHU.search(p.netloc), u


def test_nhom_phu_du_loai_su_kien():
    nhom = {c["nhom"] for c in CHU_DE}
    assert {"dong_dat", "kien_tao", "nui_lua", "bao", "cay_chay", "song_than"} <= nhom
    assert any("Ring of Fire" in c["tieu_de"] for c in CHU_DE)
    assert any("Richter" in c["tieu_de"] for c in CHU_DE)


def test_chon_chu_de_bo_chu_de_da_dung_va_nguon_ngan(cfg):
    tt = trang_thai.mo(cfg)
    dau = [c for c in CHU_DE if c["nhom"] == "dong_dat"]
    for c in dau[:-1]:
        tt.ghi_tin(kenh.url_chu_de(c), c["tieu_de"], "chu_de")
    gan_het = {c["id"] for c in dau[:-1]}
    ngan = lambda u, c: "x" * 100
    assert kenh.chon_chu_de(cfg, tt, ("dong_dat",), tai=ngan) is None                       # nguồn quá ngắn thì không chọn
    ra = kenh.chon_chu_de(cfg, tt, ("dong_dat",), tai=lambda u, c: "An earthquake is a release of energy. " * 40)
    assert ra and ra[0]["id"] not in gan_het and ra[0]["nhom"] == "dong_dat"
