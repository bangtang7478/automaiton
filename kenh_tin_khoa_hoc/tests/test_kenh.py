import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from kenh_chung import __main__ as cli
from kenh_chung import cau_hinh, dang_ky, khoa, lich, trang_thai
from kenh_tin_khoa_hoc import dung_ban, hinh, kenh, nguon
from .ham import kb_tot, tin_mau

BAY_GIO = datetime(2026, 12, 11, 6, 0, tzinfo=timezone.utc)


TIEU_DE = ["Webb telescope spots water vapor around distant rocky planet", "Magnitude seven earthquake shakes coast of Chile",
           "Rover drills into ancient lakebed searching for organic molecules", "Volcano erupts sending ash plume over Indonesia",
           "Researchers map glacier melt using new satellite radar", "Sunspot cycle peaks earlier than forecasters predicted",
           "Deep sea expedition discovers hydrothermal vents near Azores", "Ozone hole shrinks to smallest size in decades"]


def tin_ds(n, nong=False, dau="https://www.nasa.gov/"):
    return [tin_mau(url=f"{dau}bai-{i}/", tieu_de=TIEU_DE[i], diem=3 if nong else 0, nong=nong, ly_do=["x"] if nong else [])
            for i in range(n)]


@pytest.fixture
def gia_mang(monkeypatch):
    monkeypatch.setattr(nguon, "lay_van_ban", lambda t, cfg: (t.get("van_ban") or "x" * 2000, "<html></html>"))
    monkeypatch.setattr(hinh, "anh_bai_viet", lambda html, url, ngay=None: [])


# ---------------------------------------------------------------- săn tin, chống trùng, kho
def test_cap_nhat_kho_chong_trung_bang_trang_thai(cfg, gia_mang):
    tt = trang_thai.mo(cfg)
    ds = tin_ds(3)
    moi = kenh.cap_nhat_kho(cfg, tt, BAY_GIO, [dict(t) for t in ds])
    assert len(moi) == 3 and len(kenh.doc_kho(cfg)) == 3
    # lần săn sau: cùng url -> không thêm; tiêu đề gần giống url khác -> không thêm
    giong = dict(ds[0], url="https://www.nasa.gov/khac/", tieu_de=ds[0]["tieu_de"] + " today")
    assert kenh.cap_nhat_kho(cfg, tt, BAY_GIO, [dict(ds[1]), giong]) == []
    assert len(kenh.doc_kho(cfg)) == 3


def test_bai_qua_ngan_bi_bo_va_khong_lap_lai(cfg, monkeypatch):
    monkeypatch.setattr(nguon, "lay_van_ban", lambda t, c: ("ngan", ""))
    tt = trang_thai.mo(cfg)
    assert kenh.cap_nhat_kho(cfg, tt, BAY_GIO, tin_ds(1)) == []
    assert tt.da_dung_url("https://www.nasa.gov/bai-0/")


def test_bai_loi_mang_khong_ghi_trang_thai_de_thu_lai(cfg, monkeypatch):
    def hong(t, c):
        raise OSError("mạng")
    monkeypatch.setattr(nguon, "lay_van_ban", hong)
    tt = trang_thai.mo(cfg)
    kenh.cap_nhat_kho(cfg, tt, BAY_GIO, tin_ds(1))
    assert not tt.da_dung_url("https://www.nasa.gov/bai-0/")


def test_diem_nong_duoc_gan(cfg, gia_mang):
    t = tin_mau(url="https://www.nasa.gov/launch/", tieu_de="NASA Crew-12 launches to the space station", van_ban="Liftoff! " + "x" * 2000)
    moi = kenh.cap_nhat_kho(cfg, trang_thai.mo(cfg), BAY_GIO, [t])
    assert moi[0]["nong"] and moi[0]["diem"] >= cfg["tin"]["diem_short"]


def test_don_kho_bo_tin_qua_48h(cfg):
    cu = tin_mau(ngay="2026-12-08T00:00:00Z")
    moi = tin_mau(url="b", ngay="2026-12-11T00:00:00Z")
    assert kenh.don_kho(cfg, [cu, moi], BAY_GIO) == [moi]


# ---------------------------------------------------------------- Short
def gia_tao_short(monkeypatch, tmp_path, goi):
    def tao(cfg, tin, thu_muc, tt, nhuong=None):
        goi.append(tin["url"])
        thu_muc.mkdir(parents=True, exist_ok=True)
        v, th = thu_muc / "short.mp4", thu_muc / "thumbnail.jpg"
        v.write_bytes(b"v")
        th.write_bytes(b"t")
        return {"video": v, "thumbnail": th, "tieu_de": "Headline " + tin["url"], "mo_ta": "m", "the": ["a"], "thoi_luong": 50.0}
    monkeypatch.setattr(kenh, "tao_short", tao)


def test_toi_da_3_short_moi_ngay_va_dang_ngay(cfg, tmp_path, monkeypatch):
    goi = []
    gia_tao_short(monkeypatch, tmp_path, goi)
    tt = trang_thai.mo(cfg)
    kho = tin_ds(5, nong=True)
    kho[3]["diem"] = 9  # tin nóng nhất làm trước
    assert kenh.lam_short_nong(cfg, tt, kho) == 3 and len(goi) == 3
    assert goi[0] == kho[3]["url"]
    hd = tt.cho_dang()
    assert len(hd) == 3 and all(h["gio_dang"] is None and h["loai"] == "short" for h in hd)
    assert kenh.lam_short_nong(cfg, tt, kho) == 0  # đã đủ 3 trong ngày
    assert sum(1 for t in kho if t.get("da_short")) == 3


def test_short_that_bai_danh_dau_va_lam_tin_ke(cfg, tmp_path, monkeypatch):
    goi = []
    gia_tao_short(monkeypatch, tmp_path, goi)
    that_bai = tin_ds(2, nong=True)
    real = kenh.tao_short
    monkeypatch.setattr(kenh, "tao_short", lambda cfg, tin, tm, tt, nh=None: None if tin["url"] == that_bai[0]["url"] else real(cfg, tin, tm, tt, nh))
    assert kenh.lam_short_nong(cfg, trang_thai.mo(cfg), that_bai) == 1
    assert that_bai[0]["loi_short"] and that_bai[1]["da_short"]


def test_khong_lam_short_khi_o_dia_day(cfg, tmp_path, monkeypatch):
    gia_tao_short(monkeypatch, tmp_path, [])
    cfg["chung"]["dung_luong_toi_thieu_gb"] = 10 ** 9
    assert kenh.lam_short_nong(cfg, trang_thai.mo(cfg), tin_ds(2, nong=True)) == 0


def test_san_tin_giu_khoa_uu_tien_khi_chay_bang_cli(monkeypatch):
    assert cau_hinh.doc("kenh_tin_khoa_hoc")["lich"]["giu_khoa_uu_tien"] is True
    gap = []
    from kenh_tin_khoa_hoc import kenh as k
    monkeypatch.setattr(k, "san_tin", lambda cfg: gap.append(khoa.ten_dang_giu()))
    assert cli.main(["chay", "tin_khoa_hoc", "san-tin"]) == 0
    assert gap and gap[0]  # trong lúc săn tin đang giữ khoá


# ---------------------------------------------------------------- bản tin dài
def test_dung_nen_it_hon_3_tin_thi_khong_lam_va_giu_tin(cfg, monkeypatch):
    goi = []
    monkeypatch.setattr(kenh, "tao_ban_tin", lambda *a, **k: goi.append(1))
    kenh.ghi_kho(cfg, tin_ds(2, ngay_thu=None) if False else [dict(t, ngay=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")) for t in tin_ds(2)])
    kenh.dung_nen(cfg)
    assert goi == [] and len(kenh.doc_kho(cfg)) == 2 and trang_thai.mo(cfg).cho_dang() == []


def test_dung_nen_du_tin_xep_hang_doi_hen_0800_gio_vn(cfg, tmp_path, monkeypatch):
    bay_gio = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    kho = [dict(t, ngay=bay_gio) for t in tin_ds(8)]
    kho[5]["diem"] = 9
    kenh.ghi_kho(cfg, kho)
    da_chon = []

    def tao(cfg_, cac_tin, thu_muc, tt, ngay, nhuong=None, tien_do=None, so_tu=None):
        da_chon.extend(t["url"] for t in cac_tin)
        thu_muc.mkdir(parents=True, exist_ok=True)
        v, th = thu_muc / "ban_tin.mp4", thu_muc / "thumbnail.jpg"
        v.write_bytes(b"v")
        th.write_bytes(b"t")
        return {"video": v, "thumbnail": th, "tieu_de": "Bản tin", "mo_ta": "0:00 Intro", "the": [], "thoi_luong": 600.0,
                "muc": [{"tin": t} for t in cac_tin[:5]]}
    monkeypatch.setattr(kenh, "tao_ban_tin", tao)
    kenh.dung_nen(cfg)
    assert len(da_chon) == cfg["tin"]["ban_tin_toi_da"] and da_chon[0] == kho[5]["url"]  # tin điểm cao đứng đầu
    hd = trang_thai.mo(cfg).cho_dang()
    assert len(hd) == 1 and hd[0]["loai"] == "ban_tin"
    gio = datetime.strptime(hd[0]["gio_dang"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).astimezone(ZoneInfo("Asia/Ho_Chi_Minh"))
    assert (gio.hour, gio.minute) == (8, 0) and gio > datetime.now(timezone.utc)
    con_lai = {t["url"] for t in kenh.doc_kho(cfg)}
    assert len(con_lai) == 3 and not (con_lai & set(da_chon[:5]))  # tin đã dùng rời kho, tin chưa dùng ở lại


def test_so_tu_moi_tin_trong_gioi_han(cfg):
    ngan = tin_mau(van_ban="word " * 200)
    dai = tin_mau(van_ban="word " * 3000)
    assert kenh.so_tu_moi_tin(cfg, ngan, 4) == 180                      # 90% bài nguồn
    assert 140 <= kenh.so_tu_moi_tin(cfg, dai, 12) < kenh.so_tu_moi_tin(cfg, dai, 3) <= 450


def test_tao_ban_tin_bo_chuong_hong_va_du_toi_thieu(cfg, tmp_path, monkeypatch):
    tt = trang_thai.mo(cfg)
    ds = tin_ds(4)
    monkeypatch.setattr(kenh.kich_ban, "viet_muc", lambda c, t, vb, n, md, loai, cp: None if t is ds[0] else kb_tot(14))
    monkeypatch.setattr(kenh.kich_ban, "viet_khung_ban_tin", lambda *a: {"mo_dau": ["Hi."], "ket": ["Bye."]})
    monkeypatch.setattr(kenh.hinh, "lay_media", lambda *a, **k: [{"file": tmp_path / "x.jpg", "loai": "image"}])
    thay = {}
    monkeypatch.setattr(kenh.dung_ban, "lam_ban_tin", lambda cfg, muc, khung, tm, ngay, nh=None, td=None: thay.update(n=len(muc)) or {"video": tm / "v.mp4"})
    kq = kenh.tao_ban_tin(cfg, ds, tmp_path / "bt", tt, datetime(2026, 12, 11))
    assert kq and thay["n"] == 3
    # chỉ còn 2 chương hợp lệ -> không làm
    monkeypatch.setattr(kenh.kich_ban, "viet_muc", lambda c, t, vb, n, md, loai, cp: None if t["url"] in {d["url"] for d in ds[:2]} else kb_tot(14))
    assert kenh.tao_ban_tin(cfg, tin_ds(4), tmp_path / "bt2", tt, datetime(2026, 12, 11)) is None


def test_chuong_khong_co_hinh_bi_bo(cfg, tmp_path, monkeypatch):
    ds = tin_ds(4)
    monkeypatch.setattr(kenh.kich_ban, "viet_muc", lambda *a, **k: kb_tot(14))
    monkeypatch.setattr(kenh.kich_ban, "viet_khung_ban_tin", lambda *a: {"mo_dau": ["Hi."], "ket": ["Bye."]})
    monkeypatch.setattr(kenh.hinh, "lay_media", lambda c, t, kb, tm: [] if t["url"] == ds[0]["url"] else [{"file": tmp_path / "x.jpg", "loai": "image"}])
    n = {}
    monkeypatch.setattr(kenh.dung_ban, "lam_ban_tin", lambda cfg, muc, *a, **k: n.update(n=len(muc)) or {"video": None})
    assert kenh.tao_ban_tin(cfg, ds, tmp_path / "bt", trang_thai.mo(cfg), datetime(2026, 12, 11)) and n["n"] == 3


def test_ghi_kho_nguyen_tu(cfg):
    kenh.ghi_kho(cfg, tin_ds(2))
    assert not list(cau_hinh.duong_du_lieu(cfg).glob("*.tmp"))
    assert json.loads((cau_hinh.duong_du_lieu(cfg) / "ung_vien.json").read_text("utf-8"))[0]["url"]


# ---------------------------------------------------------------- hợp đồng với kenh_chung
def test_dang_ky_va_hop_dong():
    assert dang_ky.lay_goi("tin_khoa_hoc") == "kenh_tin_khoa_hoc" and dang_ky.da_cai("tin_khoa_hoc")
    mod = dang_ky.nap("tin_khoa_hoc")
    assert all(callable(getattr(mod, h)) for h in ("san_tin", "dung_nen", "lam_thu"))


def test_cau_hinh_theo_yeu_cau():
    cfg = dang_ky.doc_cau_hinh("tin_khoa_hoc")
    assert cfg["kenh"]["ma"] == "tin_khoa_hoc" and cfg["kenh"]["ngon_ngu"] == "en"
    assert cfg["giong"]["voice"] == "am_michael" and cfg["giong"]["lang"] == "en"
    assert cfg["youtube"]["danh_muc"] == "28" and cfg["youtube"]["gio_dang"] == ["08:00"]
    assert cfg["lich"]["giu_khoa_uu_tien"] is True
    assert cfg["tin"]["gio_toi_da"] == 24 and cfg["tin"]["so_short_toi_da_ngay"] == 3 and cfg["tin"]["ban_tin_toi_thieu"] == 3
    assert cfg["ollama"]["model"].startswith("qwen2.5")


def test_lich_systemd():
    cfg = dang_ky.doc_cau_hinh("tin_khoa_hoc")
    assert lich.viec_bat(cfg) == ["san-tin", "dung-nen", "dang"]
    st = lich.on_calendar(cfg, "san-tin")[0]
    assert "*-*-* *:00,30:00" in st                                   # mỗi 30 phút, 24/24
    assert lich.on_calendar(cfg, "dung-nen") == ["OnCalendar=*-*-* 06:00:00 Asia/Ho_Chi_Minh"]
    assert lich.kiem_tra_cu_phap(cfg) == []
    don_vi = lich.sinh_don_vi(cfg, repo="/srv/r", python="/srv/r/.venv/bin/python")
    assert set(don_vi) == {f"kenh-tin_khoa_hoc-{v}.{e}" for v in ("san-tin", "dung-nen", "dang") for e in ("service", "timer")}
    assert "Nice=19" in don_vi["kenh-tin_khoa_hoc-dung-nen.service"]
    assert "chay tin_khoa_hoc san-tin" in don_vi["kenh-tin_khoa_hoc-san-tin.service"]


def test_cli_lam_thu_khong_dang(monkeypatch, capsys):
    from kenh_tin_khoa_hoc import kenh as k

    def thu(cfg, thu_muc):
        p = Path(thu_muc) / "short.mp4"
        p.write_bytes(b"v")
        return p
    monkeypatch.setattr(k, "lam_thu", thu)
    assert cli.main(["lam-thu", "tin_khoa_hoc"]) == 0
    assert "KHÔNG đăng" in capsys.readouterr().out
