import shutil
import subprocess

import pytest

from kenh_chung import lich


def test_sinh_don_vi(cfg, tmp_path):
    dv = lich.sinh_don_vi(cfg, repo="/srv/repo", python="/srv/repo/.venv/bin/python")
    assert set(dv) == {f"kenh-thu-{v}.{e}" for v in lich.VIEC for e in ("service", "timer")}
    sv = dv["kenh-thu-dung-nen.service"]
    assert "Nice=19" in sv and "IOSchedulingClass=idle" in sv
    assert "ExecStart=/srv/repo/.venv/bin/python -m kenh_chung chay thu dung-nen" in sv
    assert "WorkingDirectory=/srv/repo" in sv and "__" not in sv
    assert "Nice=19" not in dv["kenh-thu-san-tin.service"]
    assert "OnCalendar=*-*-* 06..22:00,30:00 Asia/Ho_Chi_Minh" in dv["kenh-thu-san-tin.timer"]
    assert "OnCalendar=*-*-* 21:00:00 Asia/Ho_Chi_Minh" in dv["kenh-thu-dung-nen.timer"]
    assert "OnCalendar=*-*-* *:00,15,30,45:00" in dv["kenh-thu-dang.timer"]
    assert all("__" not in v for v in dv.values())


def test_chi_bat_viec_duoc_bat(cfg):
    cfg["lich"].update(san_tin_bat=False, dung_nen_bat=False)
    assert set(lich.sinh_don_vi(cfg)) == {"kenh-thu-dang.service", "kenh-thu-dang.timer"}


def test_khung_ca_ngay_va_nhieu_gio(cfg):
    cfg["lich"].update(san_tin_tu_gio=0, san_tin_den_gio=23, dung_nen_luc=["21:00", "13:30"])
    assert lich.on_calendar(cfg, "san-tin") == ["OnCalendar=*-*-* *:00,30:00 Asia/Ho_Chi_Minh"]
    assert len(lich.on_calendar(cfg, "dung-nen")) == 2


@pytest.mark.skipif(not shutil.which("systemd-analyze"), reason="không có systemd-analyze")
def test_cu_phap_systemd_hop_le(cfg):
    assert lich.kiem_tra_cu_phap(cfg) == []


def test_cai_dat_ghi_file_va_go_viec_tat(cfg, tmp_path):
    ra = lich.cai_dat(cfg, dich=tmp_path / "sd", chay_systemctl=False, repo="/r", python="/r/py")
    assert len(ra) == 6 and all(p.exists() for p in ra)
    cfg["lich"]["dung_nen_bat"] = False
    lich.cai_dat(cfg, dich=tmp_path / "sd", chay_systemctl=False, repo="/r", python="/r/py")
    assert not (tmp_path / "sd" / "kenh-thu-dung-nen.timer").exists()
    assert (tmp_path / "sd" / "kenh-thu-dang.timer").exists()


@pytest.mark.skipif(not shutil.which("systemd-analyze"), reason="không có systemd-analyze")
def test_verify_unit(cfg, tmp_path):
    lich.cai_dat(cfg, dich=tmp_path / "sd", chay_systemctl=False, repo=str(tmp_path), python="/usr/bin/python3")
    r = subprocess.run(["systemd-analyze", "verify", "--user", *map(str, (tmp_path / "sd").glob("*.timer"))],
                       capture_output=True, text=True)
    assert "Failed to parse" not in r.stderr and "Invalid" not in r.stderr
