from kenh_chung import dang_ky, lich


def test_kenh_da_dang_ky_va_cai_duoc():
    assert dang_ky.lay_goi("trai_dat") == "kenh_trai_dat" and dang_ky.da_cai("trai_dat")
    assert callable(dang_ky.nap("trai_dat").san_tin) and callable(dang_ky.nap("trai_dat").dung_nen) and callable(dang_ky.nap("trai_dat").lam_thu)


def test_gio_systemd(cfg):
    d = lich.sinh_don_vi(cfg, repo="/srv/kenh", python="/srv/kenh/.venv/bin/python")
    assert set(d) == {f"kenh-trai_dat-{v}.{x}" for v in ("san-tin", "dung-nen", "dang") for x in ("service", "timer")}
    san = d["kenh-trai_dat-san-tin.timer"]
    assert "OnCalendar=*-*-* *:00:00 America/New_York" in san                # mỗi 60 phút, 24/24
    assert "OnCalendar=*-*-* 07:00:00 America/New_York" in d["kenh-trai_dat-dung-nen.timer"]
    assert "Nice=19" in d["kenh-trai_dat-dung-nen.service"] and "IOSchedulingClass=idle" in d["kenh-trai_dat-dung-nen.service"]


def test_gio_dang_theo_new_york(cfg):
    from datetime import datetime, timezone

    from kenh_chung import youtube
    now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)                  # 07:00 New York
    assert youtube.gio_dang_ke_tiep(cfg, None, now).astimezone(timezone.utc).strftime("%H:%M") == "23:30"       # 18:30 EST
    assert youtube.gio_dang_ke_tiep(cfg, cfg["youtube"]["gio_short"], now).astimezone(timezone.utc).strftime("%H:%M") == "18:00"   # 13:00 EST
    assert cfg["youtube"]["danh_muc"] == "28" and cfg["giong"]["voice"] == "am_onyx"
