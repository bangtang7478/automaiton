import requests

from kenh_trai_dat import nguon
from .ham import NHC_VANG, NHC_XML, eonet, feature, usgs


def test_phan_tich_usgs():
    ds = nguon.phan_tich_usgs(usgs(feature(), feature("x2", mag=4.9, place="Bonin Islands, Japan region", lon=139.6, lat=27.9, depth=511.1)))
    assert [e["id"] for e in ds] == ["usgs:us7000u6ya", "usgs:x2"]
    e = ds[0]
    assert (e["lat"], e["lon"], e["mag"], e["do_sau"]) == (59.3649, 163.9563, 5.2, 10.0)       # GeoJSON là [lon, lat, depth]
    assert e["gio"].endswith("Z") and e["loai"] == "quake" and e["url"].startswith("https://earthquake.usgs.gov/")


def test_usgs_bo_su_kien_hong():
    f = feature()
    f["properties"]["mag"] = None
    g = feature("quarry", type="quarry blast")
    assert nguon.phan_tich_usgs(usgs(f, g)) == []


def test_phan_tich_eonet():
    ds = nguon.phan_tich_eonet(eonet(("Tropical Cyclone Bertrand",)))
    assert len(ds) == 1 and ds[0]["loai"] == "storm" and ds[0]["gia_tri"] == 45.0 and ds[0]["don_vi"] == "kts"
    assert (ds[0]["lat"], ds[0]["lon"]) == (-21.4, 68.0)
    assert nguon.phan_tich_eonet(eonet(("Sea ice",), cat="seaLakeIce")) == []


def test_phan_tich_nhc():
    ds = nguon.phan_tich_nhc(NHC_XML)
    assert len(ds) == 1 and ds[0]["ten"] == "Hurricane Milton" and ds[0]["loai"] == "storm"
    assert (ds[0]["lat"], ds[0]["lon"]) == (26.4, -80.1)
    assert round(ds[0]["gia_tri"]) == 100                      # 115 mph = 100 knots
    assert nguon.phan_tich_nhc(NHC_VANG) == [] and nguon.phan_tich_nhc("không phải xml") == []


class _Tra:
    def __init__(self, d, text=""):
        self.d, self.text = d, text

    def json(self):
        return self.d


def test_thu_thap_mot_nguon_loi(cfg, monkeypatch):
    def lay(url, cfg_):
        if "significant" in url:
            raise requests.ConnectionError("chặn")
        if "4.5_day" in url:
            return _Tra(usgs(feature()))
        if "eonet" in url:
            return _Tra(eonet())
        return _Tra(None, NHC_VANG)
    monkeypatch.setattr(nguon, "lay", lay)
    ds, tt = nguon.thu_thap(cfg)
    assert tt["usgs_quan_trong"].startswith("loi") and tt["usgs_ngay"] == "ok" and tt["eonet"] == "ok"
    assert {e["id"] for e in ds} == {"usgs:us7000u6ya", "eonet:EONET_1000"}


def test_nhc_thay_eonet_cung_ten(cfg, monkeypatch):
    xml = NHC_XML.replace("Milton", "Bertrand")
    monkeypatch.setattr(nguon, "lay", lambda url, c: _Tra(eonet(), xml) if "eonet" in url else _Tra(usgs(), xml) if "nhc" not in url else _Tra(None, xml))
    ds, _ = nguon.thu_thap(cfg)
    bao = [e for e in ds if e["loai"] == "storm"]
    assert len(bao) == 1 and bao[0]["nguon"] == "NOAA NHC"
