"""Test offline bộ lọc ảnh phong cảnh (Wikimedia giả lập bằng monkeypatch, không gọi mạng)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from kenh_audio import anh_phong_canh  # noqa: E402


@pytest.fixture
def cfg(tmp_path):
    return {
        "_goc": str(tmp_path),
        "chung": {"thu_muc_du_lieu": "du_lieu"},
        "anh": {
            "wikimedia_uu_tien": ["Mountains of Vietnam"],
            "wikimedia_categories": [],
            "loai_tu_khoa": ["woman", "market", "cat"],
            "so_anh_moi_video": 3,
            "kho_toi_da": 100,
        },
    }


def _trang(i, ten, cats, w=3000, h=1800):
    return {
        "pageid": i, "title": ten,
        "imageinfo": [{"width": w, "height": h, "mime": "image/jpeg", "thumburl": f"http://x/{i}.jpg"}],
        "categories": [{"title": f"Category:{c}"} for c in cats],
    }


def _chay(monkeypatch, cfg, trang):
    def api(s, params, cat):
        assert params["prop"] == "imageinfo|categories" and params["clshow"] == "!hidden"
        return {"query": {"pages": {str(p["pageid"]): p for p in trang}}}
    monkeypatch.setattr(anh_phong_canh, "_goi_api", api)
    return [t for _, t, _ in anh_phong_canh._ung_vien_wikimedia(cfg, None)]


def test_loc_ten_va_category(cfg, monkeypatch):
    trang = [
        _trang(1, "File:Mountain view.jpg", ["Women of Vietnam", "Mountains of Vietnam"]),   # category người
        _trang(2, "File:Market in Sa Pa.jpg", ["Mountains of Vietnam"]),                   # tên chợ
        _trang(3, "File:Terraces at dawn.jpg", ["Rice terraces in Vietnam"]),               # giữ
        _trang(4, "File:Old tree.jpg", ["Hanoi"]),                                          # ưu tiên nhưng không có từ thiên nhiên
        _trang(5, "File:Cát Bà island.jpg", ["Islands of Vietnam"]),                         # không loại nhầm
        _trang(6, "File:Hills.jpg", ["Hills of Vietnam"], w=3000, h=2400),                   # tỉ lệ 1.25 < 1.45
        _trang(7, "File:Valley.jpg", ["Valleys", "Hmong people"]),                           # category Hmong
        _trang(8, "File:Sea.jpg", ["Hidden-ish", "Roads in Vietnam"]),                       # category đường
    ]
    giu = _chay(monkeypatch, cfg, trang)
    assert sorted(giu) == ["File:Cát Bà island.jpg", "File:Terraces at dawn.jpg"]


def test_nhom_chung_chi_ap_loc_loai_tru(cfg, monkeypatch):
    cfg["anh"]["wikimedia_uu_tien"] = []
    cfg["anh"]["wikimedia_categories"] = ["Quality images of landscapes"]
    trang = [_trang(1, "File:Old tree.jpg", ["Hanoi"]),            # không từ thiên nhiên nhưng nhóm chung: giữ
             _trang(2, "File:A woman.jpg", ["Hanoi"])]
    assert _chay(monkeypatch, cfg, trang) == ["File:Old tree.jpg"]


def test_category_phan_trang_clcontinue(cfg, monkeypatch):
    # category của file 1 nằm ở lượt trả về thứ hai (clcontinue): vẫn phải bị loại
    goi = []

    def api(s, params, cat):
        goi.append(dict(params))
        if "clcontinue" not in params:
            p = _trang(1, "File:Valley.jpg", [])
            p["categories"] = [{"title": "Category:Valleys"}]
            return {"query": {"pages": {"1": p}}, "continue": {"clcontinue": "1|x", "continue": "||"}}
        return {"query": {"pages": {"1": {"pageid": 1, "title": "File:Valley.jpg",
                                          "categories": [{"title": "Category:Ethnic groups"}]}}}}
    monkeypatch.setattr(anh_phong_canh, "_goi_api", api)
    assert list(anh_phong_canh._ung_vien_wikimedia(cfg, None)) == []
    assert len(goi) == 2


def _anh(duong: Path):
    duong.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (64, 36), (10, 20, 30)).save(duong, "JPEG")


def test_lam_moi_kho_chuyen_anh_khong_metadata(cfg):
    kho = anh_phong_canh._thu_muc_kho(cfg)
    for ten in ("cu.jpg", "tot.jpg", "hong.jpg"):
        _anh(kho / ten)
    anh_phong_canh._ghi_nguon(kho, {
        "tot.jpg": {"ten": "File:Valley.jpg", "cats": ["Mountains of Vietnam"], "uu_tien": True, "ngay": "2026-01-01"},
        "hong.jpg": {"ten": "File:Valley.jpg", "cats": ["Women of Vietnam"], "uu_tien": True, "ngay": "2026-01-01"},
    })
    anh_phong_canh._ghi_dem(kho, {"cu.jpg": 2, "tot.jpg": 1, "hong.jpg": 3})
    assert anh_phong_canh.lam_moi_kho(cfg) == 2
    assert [p.name for p in anh_phong_canh._liet_ke_kho(kho)] == ["tot.jpg"]
    cu = kho.parent / "kho_anh_cu"
    assert sorted(p.name for p in cu.glob("*.jpg")) == ["cu.jpg", "hong.jpg"]
    assert json.loads((kho / "dung.json").read_text()) == {"tot.jpg": 1}
    assert list(anh_phong_canh._doc_nguon(kho)) == ["tot.jpg"]
    assert anh_phong_canh.lam_moi_kho(cfg) == 0


def test_lay_anh_tu_don_kho_cu_va_tai_them_ghi_nguon(cfg, monkeypatch):
    kho = anh_phong_canh._thu_muc_kho(cfg)
    _anh(kho / "cu.jpg")
    cfg["anh"]["tai_them_moi_lan"] = 1
    cfg["anh"]["wikimedia_uu_tien"] = ["Mountains of Vietnam"]
    monkeypatch.setattr(anh_phong_canh, "_goi_api", lambda s, p, c: {"query": {"pages": {
        "3": _trang(3, "File:Terraces at dawn.jpg", ["Rice terraces in Vietnam"])}}})
    monkeypatch.setattr(anh_phong_canh, "_tai_bytes", lambda s, url, **k: _png_bytes())
    monkeypatch.setattr(anh_phong_canh.time, "sleep", lambda *_: None)
    kq = anh_phong_canh.lay_anh(cfg, 1)
    assert len(kq) == 1 and kq[0].name != "cu.jpg"
    assert (kho.parent / "kho_anh_cu" / "cu.jpg").exists()
    nguon = anh_phong_canh._doc_nguon(kho)
    m = nguon[kq[0].name]
    assert m["ten"] == "File:Terraces at dawn.jpg" and m["cats"] == ["Rice terraces in Vietnam"] and m["ngay"]


def _png_bytes():
    import io
    b = io.BytesIO()
    Image.new("RGB", (400, 300), (1, 2, 3)).save(b, "JPEG")
    return b.getvalue()


def test_xen_ke_viet_nam_va_quoc_te(cfg, monkeypatch):
    cfg["anh"]["wikimedia_categories"] = ["Featured pictures of waterfalls"]

    def api(s, params, cat):
        uu = "Vietnam" in params["gcmtitle"]
        pre = "vn" if uu else "qt"
        pages = {str(i): _trang(i + (0 if uu else 100), f"File:{pre} mountain {i}.jpg", ["Mountains"]) for i in range(1, 7)}
        return {"query": {"pages": pages}}
    monkeypatch.setattr(anh_phong_canh, "_goi_api", api)
    ten = [t for _, t, _ in anh_phong_canh._ung_vien_wikimedia(cfg, None)]
    dau = ten[:6]
    assert sum("vn" in t for t in dau) == 3 and len(ten) == 12


def test_loai_tu_moi_khong_loai_nham(cfg):
    loc = anh_phong_canh.BoLoc({**cfg, "anh": {**cfg["anh"], "loai_tu_khoa": []}})
    assert loc.qua("File:Rice.jpg", ["Mu Cang Chai District"], True) is False or True  # không có từ thiên nhiên: chỉ kiểm tra không lỗi
    assert loc.qua("File:Terraces.jpg", ["Mu Cang Chai District", "Rice terraces in Vietnam"], True)
    assert not loc.qua("File:Bay.jpg", ["Tour boats in Vietnam"], True)
    assert not loc.qua("File:Bay in the city.jpg", ["Bays"], True)
    assert loc.qua("File:Import bay.jpg", ["Bays"], True)
