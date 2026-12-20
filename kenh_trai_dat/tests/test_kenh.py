from datetime import datetime, timezone

import pytest

from kenh_chung import ollama, trang_thai
from kenh_trai_dat import dung_ban, kenh, nguon
from .ham import BAY_GIO, su_kien_quake


CHU_DE_KB = {"title": "How earthquakes happen", "thumb_words": "How Quakes Happen", "hook": ["An earthquake is a release of energy in the crust."],
             "body": ["Stress builds up and is released."] * 6, "recap": ["Rock slips along a fault."]}
GIAI_THICH = {"sentences": ["An earthquake is a release of energy in the crust.", "Stress builds up and is released.", "Rock slips along a fault."]}


def dieu_phoi(xau_khi=""):
    """Mô hình giả: trả đúng loại JSON theo nội dung prompt (không phụ thuộc thứ tự gọi). `xau_khi`: chuỗi trong prompt khiến trả bản sai dữ kiện."""
    def f(prompt):
        if "Topic:" in prompt:
            return GIAI_THICH if "Earth explained" in prompt else CHU_DE_KB
        if xau_khi and xau_khi in prompt:
            return {"title": "x", "thumb_words": "a b", "hook": ["Here."], "why": ["The quake released 999 tons of energy near Atlantis."] * 3, "context": []}
        return gia_su_kien(prompt)
    ollama.dat_phan_hoi_gia([f] * 80)


def gia_su_kien(prompt):
    return {"title": "Quake explained", "thumb_words": "Plate Quake", "hook": ["One plate slides beneath another here."],
            "why": ["Stress builds up and is released in earthquakes.", "The plates grind past each other for a long time.",
                    "Stress is released suddenly when the rock slips."], "context": ["Scientists measure each earthquake."]}


@pytest.fixture
def ghi(monkeypatch, cfg, tmp_path):
    """Giả mạng, Ollama, và bước dựng (nặng): ghi lại cách gọi."""
    goi = {"ban_tin": [], "short": [], "chu_de": []}
    cfg["kich_ban"]["tu_moi_su_kien"] = 50          # kịch bản giả ngắn
    cfg["kich_ban"]["tu_chu_de"] = 60
    cfg["kich_ban"]["tu_giai_thich"] = 30

    def video(ten):
        def f(cfg_, *a, thu_muc=None, **kw):
            d = a[2] if ten == "ban_tin" else a[2]
            d.mkdir(parents=True, exist_ok=True)
            v, t = d / f"{ten}.mp4", d / "thumbnail.jpg"
            v.write_bytes(b"x")
            t.write_bytes(b"x")
            return {"video": v, "thumbnail": t, "tieu_de": f"T {ten}", "mo_ta": "m", "the": ["a"], "thoi_luong": 400.0, "moc": []}
        return f
    monkeypatch.setattr(dung_ban, "lam_ban_tin", lambda cfg_, muc, gt, thu_muc, *a, **k: (goi["ban_tin"].append((muc, gt)), video("ban_tin")(cfg_, 0, 0, thu_muc))[1])
    monkeypatch.setattr(dung_ban, "lam_short", lambda cfg_, e, kb, thu_muc, *a, **k: (goi["short"].append(e), video("short")(cfg_, 0, 0, thu_muc))[1])
    monkeypatch.setattr(dung_ban, "lam_chu_de", lambda cfg_, cd, kb, thu_muc, *a, **k: (goi["chu_de"].append(cd), video("chu_de")(cfg_, 0, 0, thu_muc))[1])
    monkeypatch.setattr(kenh, "tai_van_ban", lambda u, c: "An earthquake is a release of energy in the Earth's crust. Stress builds up and is released. " * 30)
    monkeypatch.setattr(kenh.su_kien, "tai_nen", lambda *a, **k: "")
    monkeypatch.setattr(kenh, "_du_o_dia", lambda c: True)
    return goi


def dat_nguon(monkeypatch, ds):
    monkeypatch.setattr(nguon, "thu_thap", lambda cfg: (ds, {"usgs_ngay": "ok"}))


def bon_su_kien():
    return [su_kien_quake(f"usgs:q{i}", 5.0 + i / 10, f"{20 + i} km N of Town{i}, Chile", lat=-30 + i * 5, lon=-70.0 - i * 4, sig=450 + i,
                          gio=(BAY_GIO.replace(hour=5)).strftime("%Y-%m-%dT%H:%M:%SZ")) for i in range(4)]


def test_san_tin_ghi_kho(cfg, monkeypatch):
    dat_nguon(monkeypatch, bon_su_kien())
    kenh.san_tin(cfg)
    kho = kenh.doc_kho(cfg)
    assert len(kho["su_kien"]) == 4 and kho["tinh_trang"] == {"usgs_ngay": "ok"}


def test_kho_bo_su_kien_cu(cfg):
    kho = {"su_kien": {}, "tinh_trang": {}}
    cu = su_kien_quake("usgs:cu", gio="2026-12-10T00:00:00Z")
    kenh.cap_nhat_kho(cfg, kho, BAY_GIO, [cu, su_kien_quake()], {})
    assert list(kho["su_kien"]) == ["usgs:us7000u6ya"]


def test_dung_nen_du_su_kien(cfg, monkeypatch, ghi):
    dat_nguon(monkeypatch, bon_su_kien())
    dieu_phoi()
    kenh.dung_nen(cfg, BAY_GIO)
    tt = trang_thai.mo(cfg)
    hd = {h["loai"]: h for h in tt.hang_doi()}
    assert set(hd) == {"ban_tin", "short"} and len(ghi["ban_tin"]) == 1 and len(ghi["short"]) == 1
    assert len(ghi["ban_tin"][0][0]) == 4 and ghi["ban_tin"][0][1] is not None                  # 4 sự kiện + mục Earth explained
    assert hd["ban_tin"]["gio_dang"] == "2026-12-18T23:30:00Z" and hd["short"]["gio_dang"] == "2026-12-18T18:00:00Z"   # 18:30 và 13:00 giờ New York
    assert ghi["short"][0]["id"] == ghi["ban_tin"][0][0][0]["e"]["id"]                          # Short = sự kiện đầu (lớn nhất)
    assert all(tt.da_dung_url(e["url"]) for e in bon_su_kien())
    assert tt.lay_tien_do("dung_nen_ngay")["meta"]["ngay"] == "2026-12-18"
    assert kenh.dung_nen(cfg, BAY_GIO) is None and len(tt.hang_doi()) == 2                      # chạy lại trong ngày: không làm thêm


def test_khong_lam_lai_su_kien_da_lam(cfg, monkeypatch, ghi):
    dat_nguon(monkeypatch, bon_su_kien())
    tt = trang_thai.mo(cfg)
    for e in bon_su_kien()[:3]:
        tt.ghi_tin(e["url"], e["ten"], "USGS")
    dieu_phoi()
    kenh.dung_nen(cfg, BAY_GIO)                                                                  # còn 1 sự kiện: dự phòng chủ đề
    assert len(ghi["ban_tin"]) == 0 and len(ghi["chu_de"]) == 1
    assert [e["id"] for e in ghi["short"]] == ["usgs:q3"]                                        # Short vẫn về sự kiện chưa làm


def test_it_su_kien_dung_chu_de_du_phong(cfg, monkeypatch, ghi):
    dat_nguon(monkeypatch, bon_su_kien()[:2])
    dieu_phoi()
    kenh.dung_nen(cfg, BAY_GIO)
    tt = trang_thai.mo(cfg)
    hd = {h["loai"]: h for h in tt.hang_doi()}
    assert "chu_de" in hd and "ban_tin" not in hd
    cd = ghi["chu_de"][0]
    assert tt.da_dung_url(kenh.url_chu_de(cd)) and hd["chu_de"]["meta"]["chu_de"] == cd["id"]


def test_dung_nen_khong_co_su_kien_van_ra_chu_de(cfg, monkeypatch, ghi):
    dat_nguon(monkeypatch, [])
    dieu_phoi()
    kenh.dung_nen(cfg, BAY_GIO)
    assert [h["loai"] for h in trang_thai.mo(cfg).hang_doi()] == ["chu_de"] and not ghi["short"]


def test_su_kien_hong_bi_bo_khoi_ban_tin(cfg, monkeypatch, ghi):
    """Một sự kiện mà mô hình viết sai dữ kiện mãi thì bị bỏ; còn dưới 3 thì chuyển sang video chủ đề."""
    dat_nguon(monkeypatch, bon_su_kien()[:3])
    dieu_phoi("Town1")
    kenh.dung_nen(cfg, BAY_GIO)
    assert len(ghi["ban_tin"]) == 0 and len(ghi["chu_de"]) == 1


def test_lam_thu_khong_ghi_da_lam(cfg, monkeypatch, ghi, tmp_path):
    dat_nguon(monkeypatch, bon_su_kien())
    monkeypatch.setattr(kenh.su_kien, "chon", lambda cfg_, ds, da, bg=None: [{**e, "diem": 500.0} for e in ds])
    dieu_phoi()
    p = kenh.lam_thu(cfg, tmp_path / "thu")
    assert p and p.exists() and (tmp_path / "thu" / "mo_ta.txt").exists()
    tt = trang_thai.mo(cfg)
    assert tt.hang_doi() == [] and not any(tt.da_dung_url(e["url"]) for e in bon_su_kien())
