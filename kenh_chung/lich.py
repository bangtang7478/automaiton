"""Sinh file systemd (service + timer, chế độ user) theo cấu hình kênh, và lệnh cài/bật/tắt.

Ba việc mỗi kênh (tên đơn vị `kenh-<ma>-<viec>`):
- san-tin  : mỗi `san_tin_moi_phut` phút trong khung giờ san_tin_tu_gio..san_tin_den_gio (giờ VN).
- dung-nen : mỗi ngày lúc `dung_nen_luc`, Nice=19 + IOSchedulingClass=idle.
- dang     : mỗi `dang_moi_phut` phút, đăng các video trong hàng đợi (hẹn giờ qua publishAt).
Mẫu file nằm ở kenh_chung/he_thong/*.mau.
"""
from __future__ import annotations

import logging
import shutil
import subprocess
import sys
from pathlib import Path

from . import cau_hinh as _ch

log = logging.getLogger("kenh_chung.lich")
MAU_DIR = Path(__file__).with_name("he_thong")
VIEC = ("san-tin", "dung-nen", "dang")
MO_TA = {"san-tin": "san tin", "dung-nen": "dung video nen", "dang": "dang video"}


def ten_don_vi(cfg: dict, viec: str) -> str:
    return f"kenh-{_ch.ma_kenh(cfg)}-{viec}"


def _phut(moi_phut: int) -> str:
    moi_phut = max(1, min(int(moi_phut), 60))
    return ",".join(f"{m:02d}" for m in range(0, 60, moi_phut))


def on_calendar(cfg: dict, viec: str) -> list[str]:
    """Các dòng OnCalendar của việc."""
    L = cfg["lich"]
    tz = L.get("mui_gio", "Asia/Ho_Chi_Minh")
    if viec == "san-tin":
        tu, den = int(L.get("san_tin_tu_gio", 0)), int(L.get("san_tin_den_gio", 23))
        gio = "*" if (tu, den) == (0, 23) else f"{tu:02d}..{den:02d}"
        return [f"OnCalendar=*-*-* {gio}:{_phut(L.get('san_tin_moi_phut', 30))}:00 {tz}"]
    if viec == "dung-nen":
        luc = L.get("dung_nen_luc", "21:00")
        ds = luc if isinstance(luc, list) else [luc]
        return [f"OnCalendar=*-*-* {x}:00 {tz}" for x in ds]
    if viec == "dang":
        return [f"OnCalendar=*-*-* *:{_phut(L.get('dang_moi_phut', 15))}:00 {tz}"]
    raise ValueError(viec)


def viec_bat(cfg: dict) -> list[str]:
    L = cfg["lich"]
    return [v for v, k in (("san-tin", "san_tin_bat"), ("dung-nen", "dung_nen_bat"), ("dang", "dang_bat")) if L.get(k)]


def sinh_don_vi(cfg: dict, repo: str | Path | None = None, python: str | Path | None = None,
                chi_viec: list[str] | None = None) -> dict[str, str]:
    """Trả về {tên_file: nội_dung} cho các việc đang bật (hoặc `chi_viec`)."""
    repo = Path(repo or cfg["_goc"])
    python = str(python or (repo / ".venv" / "bin" / "python"))
    svc = (MAU_DIR / "viec.service.mau").read_text("utf-8")
    tmr = (MAU_DIR / "viec.timer.mau").read_text("utf-8")
    kq = {}
    for v in (chi_viec or viec_bat(cfg)):
        them = "Nice=19\nIOSchedulingClass=idle" if v == "dung-nen" else "Nice=5"
        mo_ta = f"Kenh {cfg['kenh']['ma']}: {MO_TA[v]}"
        ten = ten_don_vi(cfg, v)
        kq[ten + ".service"] = (svc.replace("__MO_TA__", mo_ta).replace("__REPO__", str(repo)).replace("__PYTHON__", python)
                                .replace("__MA__", cfg["kenh"]["ma"]).replace("__VIEC__", v).replace("__THEM__", them))
        kq[ten + ".timer"] = (tmr.replace("__MO_TA__", mo_ta).replace("__LICH__", "\n".join(on_calendar(cfg, v)))
                              .replace("__PERSISTENT__", "false" if v != "dung-nen" else "true"))
    return kq


def thu_muc_systemd() -> Path:
    return Path.home() / ".config" / "systemd" / "user"


def _systemctl(*args: str) -> subprocess.CompletedProcess | None:
    if not shutil.which("systemctl"):
        return None
    return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True)


def don_kenh_da_bo(dich: Path | None = None, chay_systemctl: bool = True) -> list[str]:
    """Tắt và gỡ timer/service của các kênh đã bỏ (dang_ky.KENH_DA_BO). Trả về tên file đã gỡ."""
    from .dang_ky import KENH_DA_BO
    dich = Path(dich or thu_muc_systemd())
    if not dich.is_dir():
        return []
    go = []
    for mau_ds in KENH_DA_BO.values():
        for mau in mau_ds:
            for p in sorted(dich.glob(mau)):
                if p.suffix not in (".timer", ".service"):
                    continue
                if chay_systemctl:
                    _systemctl("disable", "--now", p.name)
                p.unlink()
                go.append(p.name)
    if go:
        log.info("Đã tắt và gỡ lịch kênh cũ: %s", ", ".join(go))
        if chay_systemctl:
            _systemctl("daemon-reload")
    return go


def cai_dat(cfg: dict, dich: Path | None = None, chay_systemctl: bool = True, **kw) -> list[Path]:
    """Ghi file đơn vị vào ~/.config/systemd/user (hoặc `dich`), nạp lại systemd và bật timer các việc đang bật.
    Việc đã tắt trong cấu hình thì gỡ file cũ. Lịch của kênh đã bỏ cũng bị tắt và gỡ. Trả về danh sách file đã ghi."""
    dich = Path(dich or thu_muc_systemd())
    dich.mkdir(parents=True, exist_ok=True)
    don_kenh_da_bo(dich, chay_systemctl)
    don_vi = sinh_don_vi(cfg, **kw)
    ra = []
    for ten, nd in don_vi.items():
        p = dich / ten
        p.write_text(nd, "utf-8")
        ra.append(p)
    for v in VIEC:
        if v not in viec_bat(cfg):
            for ext in (".timer", ".service"):
                p = dich / (ten_don_vi(cfg, v) + ext)
                if p.exists():
                    if chay_systemctl and ext == ".timer":
                        _systemctl("disable", "--now", p.name)
                    p.unlink()
    if chay_systemctl:
        _systemctl("daemon-reload")
        for v in viec_bat(cfg):
            r = _systemctl("enable", "--now", ten_don_vi(cfg, v) + ".timer")
            if r is not None and r.returncode != 0:
                log.warning("Không bật được timer %s: %s", v, r.stderr.strip())
        if shutil.which("loginctl"):
            subprocess.run(["loginctl", "enable-linger"], capture_output=True)
    return ra


def bat_tat(cfg: dict, bat: bool) -> None:
    """Bật/tắt tất cả timer của kênh (không đổi cấu hình)."""
    for v in VIEC:
        t = ten_don_vi(cfg, v) + ".timer"
        if (thu_muc_systemd() / t).exists():
            _systemctl("enable" if bat else "disable", "--now", t)


def xem_lich(cfg: dict) -> str:
    """Danh sách timer của kênh (dạng chữ)."""
    r = _systemctl("list-timers", f"kenh-{_ch.ma_kenh(cfg)}-*", "--all", "--no-pager")
    return r.stdout if r is not None and r.returncode == 0 else "(không có systemd hoặc chưa bật lịch)"


def kiem_tra_cu_phap(cfg: dict) -> list[str]:
    """Dùng `systemd-analyze calendar` kiểm các dòng OnCalendar. Trả về danh sách lỗi (rỗng = tốt hoặc không có công cụ)."""
    if not shutil.which("systemd-analyze"):
        return []
    loi = []
    for v in VIEC:
        for d in on_calendar(cfg, v):
            r = subprocess.run(["systemd-analyze", "calendar", d.split("=", 1)[1]], capture_output=True, text=True)
            if r.returncode != 0:
                loi.append(f"{v}: {d}: {r.stderr.strip()}")
    return loi


if __name__ == "__main__":  # in thử các file sinh ra: python -m kenh_chung.lich <goi_kenh>
    c = _ch.doc(sys.argv[1])
    for ten, nd in sinh_don_vi(c, chi_viec=list(VIEC)).items():
        print(f"# ---- {ten}\n{nd}")
