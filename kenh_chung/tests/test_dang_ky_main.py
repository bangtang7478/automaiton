import sys

import pytest

from kenh_chung import __main__ as cli
from kenh_chung import dang_ky, trang_thai


@pytest.fixture(autouse=True)
def dang_ky_thu(monkeypatch):
    monkeypatch.setitem(dang_ky.KENH, "thu", {"goi": "kenh_thu", "mo_ta": "Kênh thử"})
    monkeypatch.setitem(dang_ky.KENH, "chua_co", {"goi": "kenh_khong_ton_tai", "mo_ta": "Kênh chưa cài"})
    import kenh_thu
    kenh_thu.DA_CHAY.clear()


def test_registry():
    assert {"lich_su", "tin_viet", "tin_cong_nghe", "tai_chinh"} <= set(dict((m, g) for m, g, _ in dang_ky.danh_sach()))
    assert dang_ky.lay_goi("thu") == "kenh_thu" and dang_ky.da_cai("thu")
    assert dang_ky.nap("thu").__name__ == "kenh_thu"
    assert dang_ky.doc_cau_hinh("thu")["kenh"]["ma"] == "thu"
    with pytest.raises(KeyError):
        dang_ky.lay_goi("khong_co")
    dang_ky.dang_ky("moi", "kenh_moi", "Mới")
    assert dang_ky.lay_goi("moi") == "kenh_moi"
    dang_ky.KENH.pop("moi")


def test_danh_sach(capsys):
    assert cli.main(["danh-sach"]) == 0
    out = capsys.readouterr().out
    assert "thu" in out and "đã cài" in out and "chưa cài gói kenh_khong_ton_tai" in out


def test_chay_san_tin_giu_khoa_va_dung_nen():
    import kenh_thu
    assert cli.main(["chay", "thu", "san-tin"]) == 0
    assert cli.main(["chay", "thu", "dung-nen"]) == 0
    assert kenh_thu.DA_CHAY == ["san-tin", "dung-nen"]


def test_chay_dang_hang_doi(cfg, monkeypatch):
    goi = []
    monkeypatch.setattr(cli.youtube, "dang_hang_doi", lambda c: goi.append(c["kenh"]["ma"]) or {})
    assert cli.main(["chay", "thu", "dang"]) == 0 and goi == ["thu"]


def test_lam_thu(capsys):
    assert cli.main(["lam-thu", "thu"]) == 0
    assert "KHÔNG đăng" in capsys.readouterr().out


def test_trang_thai_va_hang_doi(cfg, capsys):
    tt = trang_thai.mo(cfg)
    tt.them_hang_doi("/x/a.mp4", None, tieu_de="Video A")
    assert cli.main(["trang-thai", "thu"]) == 0
    out = capsys.readouterr().out
    assert "Kênh Thử" in out and "cho: 1" in out and "CHƯA" in out
    assert cli.main(["hang-doi", "thu"]) == 0
    assert "Video A" in capsys.readouterr().out


def test_lich_cai_ghi_file(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli.lich, "thu_muc_systemd", lambda: tmp_path / "sd")
    monkeypatch.setattr(cli.lich, "_systemctl", lambda *a: None)
    monkeypatch.setattr(cli.lich.shutil, "which", lambda x: None)
    assert cli.main(["lich", "thu", "cai"]) == 0
    assert (tmp_path / "sd" / "kenh-thu-san-tin.timer").exists()


def test_menu_di_qua_cac_buoc(monkeypatch, capsys):
    cac = iter([str([m for m, _, _ in dang_ky.danh_sach()].index("thu") + 1), "3", "4", "0", "0"])
    monkeypatch.setattr("builtins.input", lambda _="": next(cac))
    assert cli.menu() == 0
    out = capsys.readouterr().out
    assert "CHỌN KÊNH" in out and "KÊNH: Kênh Thử" in out and "== Hàng đợi" in out


def test_chua_cai_goi_thi_bao_ro(capsys):
    with pytest.raises(SystemExit) as e:
        cli.main(["trang-thai", "chua_co"])
    assert "chưa có gói" in str(e.value)


def test_kenh_sh_ton_tai():
    from pathlib import Path
    p = Path(__file__).resolve().parent.parent / "kenh.sh"
    assert p.exists() and "kenh_chung" in p.read_text() and p.stat().st_mode & 0o111
