"""Menu CLI chung `kenh`: chọn kênh -> đăng nhập YouTube, làm thử 1 video (không đăng), xem trạng thái,
hàng đợi, nhật ký, bật/tắt lịch, cập nhật code.

    python -m kenh_chung                      # menu
    python -m kenh_chung danh-sach
    python -m kenh_chung <lenh> <ma_kenh>     # dang-nhap | lam-thu | trang-thai | hang-doi | nhat-ky |
                                              # kiem-tra-duyet | lich cai|bat|tat|xem | xac-nhan-dang-tay <id>
    python -m kenh_chung chay <ma_kenh> san-tin|dung-nen|dang   # do systemd gọi
    python -m kenh_chung cap-nhat
"""
from __future__ import annotations

import argparse
import logging
import logging.handlers
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import cau_hinh as _ch
from . import dang_ky, khoa, lich, trang_thai, youtube


def _nap_cau_hinh(ma: str) -> dict:
    try:
        return dang_ky.doc_cau_hinh(ma)
    except FileNotFoundError:
        sys.exit(f"Kênh '{ma}' chưa có gói code/cấu hình ({dang_ky.lay_goi(ma)}). Cần cài gói kênh trước.")


def _bat_nhat_ky(cfg: dict, ra_man_hinh: bool = True) -> None:
    root = logging.getLogger()
    root.setLevel(logging.INFO)
    if any(getattr(h, "_kenh_chung", False) for h in root.handlers):
        return
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S")
    fh = logging.handlers.RotatingFileHandler(_ch.duong_du_lieu(cfg) / "nhat_ky.log", maxBytes=2_000_000,
                                              backupCount=3, encoding="utf-8")
    fh.setFormatter(fmt)
    fh._kenh_chung = True
    root.addHandler(fh)
    if ra_man_hinh:
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        sh._kenh_chung = True
        root.addHandler(sh)


# ---------------------------------------------------------------- các lệnh
def lenh_danh_sach(_a=None) -> int:
    for ma, goi, mo_ta in dang_ky.danh_sach():
        print(f"  {ma:14s} {mo_ta}  [{'đã cài' if dang_ky.da_cai(ma) else 'chưa cài gói ' + goi}]")
    return 0


def lenh_dang_nhap(ma: str) -> int:
    cfg = _nap_cau_hinh(ma)
    try:
        youtube.dang_nhap(cfg)
    except youtube.ChuaDangNhap as e:
        print(e)
        return 1
    return 0


def lenh_lam_thu(ma: str) -> int:
    cfg = _nap_cau_hinh(ma)
    _bat_nhat_ky(cfg)
    mod = dang_ky.nap(ma)
    if not hasattr(mod, "lam_thu"):
        print("Gói kênh chưa có hàm lam_thu(cfg, thu_muc).")
        return 1
    ra = _ch.duong_dau_ra(cfg) / "thu"
    ra.mkdir(parents=True, exist_ok=True)
    kq = mod.lam_thu(cfg, ra)
    print(f"Xong. Kết quả thử (KHÔNG đăng): {kq or ra}")
    return 0


def lenh_chay(ma: str, viec: str) -> int:
    cfg = _nap_cau_hinh(ma)
    _bat_nhat_ky(cfg, ra_man_hinh=sys.stderr.isatty())
    log = logging.getLogger("kenh_chung.chay")
    log.info("Bắt đầu %s/%s", ma, viec)
    if viec == "dang":
        kq = youtube.dang_hang_doi(cfg)
        log.info("Hàng đợi: %s", kq)
        return 0
    mod = dang_ky.nap(ma)
    if viec == "san-tin":
        if cfg["lich"].get("giu_khoa_uu_tien"):
            with khoa.uu_tien(cfg["kenh"].get("khoa_uu_tien") or ma):
                mod.san_tin(cfg)
        else:
            mod.san_tin(cfg)
    elif viec == "dung-nen":
        khoa.ha_uu_tien_tien_trinh()
        mod.dung_nen(cfg)
    else:
        print("Việc phải là san-tin | dung-nen | dang")
        return 2
    log.info("Xong %s/%s", ma, viec)
    return 0


def _tuoi_ngay(p: Path) -> int:
    return int((time.time() - p.stat().st_mtime) / 86400)


def lenh_trang_thai(ma: str) -> int:
    cfg = _nap_cau_hinh(ma)
    print(f"== Kênh {cfg['kenh'].get('ten', ma)} ({ma})")
    goc = Path(cfg["_goc"])
    try:
        tr = shutil.disk_usage(goc)
        gb = tr.free / 2**30
        print(f"Ổ đĩa: còn {gb:.1f} GB trống / {tr.total / 2**30:.0f} GB")
        if gb < cfg["chung"]["dung_luong_toi_thieu_gb"]:
            print(f"CẢNH BÁO: dưới {cfg['chung']['dung_luong_toi_thieu_gb']} GB, agent sẽ không tạo video mới.")
    except OSError:
        pass
    tp = _ch.duong_token(cfg)
    if tp.exists():
        n = _tuoi_ngay(tp)
        print(f"Token YouTube: {n} ngày tuổi" + ("  (CẢNH BÁO: có thể hết hạn nếu app ở chế độ Testing)" if n > 6 else ""))
    else:
        print("Token YouTube: chưa có (chọn 'Đăng nhập YouTube')")
    kd = youtube.doc_kiem_duyet(cfg)
    if cfg["youtube"].get("da_qua_kiem_duyet") or kd.get("da_duyet"):
        print("Đăng tự động: ĐÃ BẬT (YouTube đã duyệt)")
    else:
        print(f"Đăng tự động: CHƯA (đăng tay theo dang_tay.txt; kiểm tra lần cuối: {kd.get('lan_kiem_tra_cuoi', 'chưa')[:16]})")
    uu = khoa.ten_dang_giu()
    print("Khoá ưu tiên đang giữ:", ", ".join(uu) if uu else "không")
    print()
    print("== Lịch")
    print(lich.xem_lich(cfg).strip() or "(chưa bật)")
    print()
    print("== Hàng đợi")
    tt = trang_thai.mo(cfg)
    dem = tt.dem_hang_doi()
    print(", ".join(f"{k}: {v}" for k, v in sorted(dem.items())) or "(trống)")
    return 0


def lenh_hang_doi(ma: str) -> int:
    cfg = _nap_cau_hinh(ma)
    tt = trang_thai.mo(cfg)
    ds = tt.hang_doi()
    if not ds:
        print("(hàng đợi trống)")
    for h in ds[:40]:
        gio = datetime.strptime(h["gio_dang"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).astimezone(
            ZoneInfo("Asia/Ho_Chi_Minh")).strftime("%Y-%m-%d %H:%M") if h["gio_dang"] else "ngay"     # giờ VN
        extra = f" video_id={h['video_id']}" if h["video_id"] else ""
        loi = f"  LỖI: {h['loi'][:80]}" if h["loi"] else ""
        print(f"#{h['id']:<4} {h['trang_thai']:9s} {gio:16s} {h['tieu_de'][:60]}{extra}{loi}")
    return 0


def lenh_nhat_ky(ma: str) -> int:
    cfg = _nap_cau_hinh(ma)
    p = _ch.duong_du_lieu(cfg) / "nhat_ky.log"
    if not p.exists():
        print("(chưa có nhật ký)")
        return 0
    try:
        subprocess.run(["tail", "-n", "40", "-f", str(p)])
    except KeyboardInterrupt:
        pass
    return 0


def lenh_kiem_tra_duyet(ma: str) -> int:
    cfg = _nap_cau_hinh(ma)
    _bat_nhat_ky(cfg)
    kq = youtube.kiem_tra_da_duyet(cfg)
    youtube.ghi_nhan_duyet(cfg, kq)
    print({True: "ĐÃ được duyệt: có thể đăng tự động.", False: "CHƯA được duyệt (video bị ép riêng tư): đăng tay.",
           None: "Không xác định được (xem nhật ký)."}[kq])
    return 0


def lenh_lich(ma: str, hanh_dong: str) -> int:
    cfg = _nap_cau_hinh(ma)
    if hanh_dong == "cai":
        for p in lich.cai_dat(cfg):
            print("Đã ghi", p)
    elif hanh_dong in ("bat", "tat"):
        lich.bat_tat(cfg, hanh_dong == "bat")
        print("Đã", "bật" if hanh_dong == "bat" else "tắt", "lịch của kênh", ma)
    else:
        print(lich.xem_lich(cfg))
    return 0


def lenh_xac_nhan_dang_tay(ma: str, id_: int) -> int:
    cfg = _nap_cau_hinh(ma)
    youtube.xac_nhan_dang_tay(cfg, id_)
    print("Đã đánh dấu đăng tay và xoá file cục bộ.")
    return 0


def lenh_cap_nhat() -> int:
    goc = Path(_ch.goc())
    print("==> Cập nhật code mới nhất")
    r = subprocess.run(["git", "-C", str(goc), "pull", "--ff-only"])
    if r.returncode != 0:
        print("Không cập nhật được (có sửa file trong repo không? xem: git status)")
        return 1
    pip = goc / ".venv" / "bin" / "pip"
    req = goc / "kenh_chung" / "requirements.txt"
    if pip.exists() and req.exists():
        subprocess.run([str(pip), "install", "-q", "-r", str(req)])
    for ten in lich.don_kenh_da_bo():
        print(f"Đã tắt lịch kênh cũ: {ten}")
    for ma, _g, _m in dang_ky.danh_sach():
        if dang_ky.da_cai(ma):
            try:
                lich.cai_dat(dang_ky.doc_cau_hinh(ma))
            except Exception as e:  # noqa: BLE001
                print(f"Kênh {ma}: không cài lại lịch được: {e}")
    print("Đã cập nhật.")
    return 0


# ---------------------------------------------------------------- menu
def _hoi(cau: str) -> str:
    try:
        return input(cau).strip()
    except EOFError:
        return "0"


def chon_kenh() -> str | None:
    ds = dang_ky.danh_sach()
    print("\n ===== CHỌN KÊNH =====")
    for i, (ma, goi, mo_ta) in enumerate(ds, 1):
        print(f"  {i}) {mo_ta} [{ma}] {'' if dang_ky.da_cai(ma) else '(chưa cài code)'}")
    print("  0) Thoát")
    s = _hoi(" Chọn số: ")
    if s.isdigit() and 1 <= int(s) <= len(ds):
        return ds[int(s) - 1][0]
    return None


MENU_KENH = """
 ===== KÊNH: {ten} =====
  1) Đăng nhập YouTube (làm 1 lần)
  2) Làm thử 1 video (KHÔNG đăng)
  3) Xem trạng thái máy, lịch, hàng đợi
  4) Xem hàng đợi video chờ đăng
  5) Xem nhật ký (Ctrl+C để thoát)
  6) Bật / tắt lịch tự chạy
  7) Cài lại lịch theo cấu hình
  8) Kiểm tra YouTube đã duyệt kiểm định chưa
  9) Cập nhật code mới nhất
  0) Quay lại"""


def menu() -> int:
    while True:
        ma = chon_kenh()
        if not ma:
            return 0
        try:
            cfg = _nap_cau_hinh(ma)
        except SystemExit as e:
            print(e)
            continue
        while True:
            print(MENU_KENH.format(ten=cfg["kenh"].get("ten", ma)))
            s = _hoi(" Chọn số: ")
            if s in ("0", ""):
                break
            if s == "1":
                lenh_dang_nhap(ma)
            elif s == "2":
                lenh_lam_thu(ma)
            elif s == "3":
                lenh_trang_thai(ma)
            elif s == "4":
                lenh_hang_doi(ma)
            elif s == "5":
                lenh_nhat_ky(ma)
            elif s == "6":
                dang_bat = (lich.thu_muc_systemd() / (lich.ten_don_vi(cfg, "dang") + ".timer")).exists()
                lenh_lich(ma, "tat" if dang_bat else "bat")
            elif s == "7":
                lenh_lich(ma, "cai")
            elif s == "8":
                lenh_kiem_tra_duyet(ma)
            elif s == "9":
                lenh_cap_nhat()
            else:
                print("Không có lựa chọn", s)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="kenh", description="Điều khiển các kênh YouTube tự động")
    sp = ap.add_subparsers(dest="lenh")
    sp.add_parser("menu")
    sp.add_parser("danh-sach")
    sp.add_parser("cap-nhat")
    for ten in ("dang-nhap", "lam-thu", "trang-thai", "hang-doi", "nhat-ky", "kiem-tra-duyet"):
        sp.add_parser(ten).add_argument("ma")
    c = sp.add_parser("chay")
    c.add_argument("ma")
    c.add_argument("viec", choices=["san-tin", "dung-nen", "dang"])
    l = sp.add_parser("lich")
    l.add_argument("ma")
    l.add_argument("hanh_dong", choices=["cai", "bat", "tat", "xem"])
    x = sp.add_parser("xac-nhan-dang-tay")
    x.add_argument("ma")
    x.add_argument("id", type=int)
    a = ap.parse_args(argv)
    L = a.lenh or "menu"
    if L == "menu":
        return menu()
    if L == "danh-sach":
        return lenh_danh_sach()
    if L == "cap-nhat":
        return lenh_cap_nhat()
    if L == "chay":
        return lenh_chay(a.ma, a.viec)
    if L == "lich":
        return lenh_lich(a.ma, a.hanh_dong)
    if L == "xac-nhan-dang-tay":
        return lenh_xac_nhan_dang_tay(a.ma, a.id)
    return {"dang-nhap": lenh_dang_nhap, "lam-thu": lenh_lam_thu, "trang-thai": lenh_trang_thai,
            "hang-doi": lenh_hang_doi, "nhat-ky": lenh_nhat_ky, "kiem-tra-duyet": lenh_kiem_tra_duyet}[L](a.ma)


if __name__ == "__main__":
    raise SystemExit(main())
