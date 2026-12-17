"""Hợp đồng gói kênh với kenh_chung: san_tin(cfg), dung_nen(cfg), lam_thu(cfg, thu_muc).

Luồng: san_tin (mỗi 30 phút, giữ khoá ưu tiên) -> kho ứng viên (du_lieu/<ma>/ung_vien.json) -> tin nóng (điểm >= ngưỡng,
tối đa 3 Short/ngày) làm Short ngay, đưa vào hàng đợi đăng ngay. dung_nen (06:00) -> bản tin dài từ kho (>= 3 tin) ->
hàng đợi hẹn 08:00 giờ VN. Ít hơn 3 tin thì không làm, tin ở lại kho (tối đa 48 giờ) gộp sang hôm sau.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from kenh_chung import cau_hinh as _ch
from kenh_chung import khoa, ollama, trang_thai, youtube

from . import dung_ban, hinh, kich_ban, nguon

log = logging.getLogger("kenh_tin_khoa_hoc")
MUI_GIO_MY = "America/New_York"


# ---------------------------------------------------------------- kho ứng viên
def _duong_kho(cfg: dict) -> Path:
    return _ch.duong_du_lieu(cfg) / "ung_vien.json"


def doc_kho(cfg: dict) -> list[dict]:
    p = _duong_kho(cfg)
    if not p.exists():
        return []
    try:
        return json.loads(p.read_text("utf-8"))
    except ValueError:
        log.warning("Kho ứng viên hỏng, bắt đầu lại")
        return []


def ghi_kho(cfg: dict, kho: list[dict]) -> None:
    p = _duong_kho(cfg)
    tam = p.with_suffix(".tmp")
    tam.write_text(json.dumps(kho, ensure_ascii=False, indent=1), "utf-8")
    os.replace(tam, p)


def don_kho(cfg: dict, kho: list[dict], bay_gio: datetime | None = None) -> list[dict]:
    """Bỏ tin quá `tin.gio_giu_ung_vien` giờ."""
    bay_gio = bay_gio or datetime.now(timezone.utc)
    han = timedelta(hours=cfg["tin"]["gio_giu_ung_vien"])
    return [t for t in kho if bay_gio - datetime.strptime(t["ngay"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) <= han]


def cap_nhat_kho(cfg: dict, tt, bay_gio: datetime | None = None, tin_moi: list[dict] | None = None) -> list[dict]:
    """Săn tin mới (≤ 24h), chống trùng bằng trang_thai, bóc văn bản + chấm điểm, thêm vào kho. Trả về tin vừa thêm."""
    kho = don_kho(cfg, doc_kho(cfg), bay_gio)
    moi = []
    for t in (tin_moi if tin_moi is not None else nguon.thu_thap(cfg, bay_gio)):
        if tt.da_dung_url(t["url"]) or tt.da_dung_gan_giong(t["tieu_de"]):
            continue
        try:
            van_ban, html = nguon.lay_van_ban(t, cfg)
        except Exception as e:  # noqa: BLE001
            log.warning("Không lấy được bài %s: %s", t["url"], e)
            continue
        if len(van_ban) < cfg["tin"]["ky_tu_toi_thieu"]:
            tt.ghi_tin(t["url"], t["tieu_de"], "bo-qua:bai-ngan")
            log.info("Bỏ (bài quá ngắn, %d ký tự): %s", len(van_ban), t["tieu_de"][:70])
            continue
        if not nguon.bai_dung_duoc(van_ban):
            tt.ghi_tin(t["url"], t["tieu_de"], "bo-qua:trang-moi-phong-van")
            continue
        t["van_ban"] = van_ban[:9000]
        t["anh_urls"] = hinh.anh_bai_viet(html, t["url"], t["ngay"]) if html else []
        t["diem"], t["ly_do"] = nguon.cham_diem(t)
        t["nong"] = t["diem"] >= cfg["tin"]["diem_short"]
        tt.ghi_tin(t["url"], t["tieu_de"], t["nguon"])
        kho.append(t)
        moi.append(t)
        log.info("Tin mới [%s, điểm %d]: %s", t["nguon"], t["diem"], t["tieu_de"][:80])
    ghi_kho(cfg, kho)
    return moi


# ---------------------------------------------------------------- Short
def _cho_phep(cfg: dict) -> tuple:
    return tuple(re.findall(r"\w+", cfg["tin"]["dong_ten"]))


def tao_short(cfg: dict, tin: dict, thu_muc: Path, tt, nhuong=None) -> dict | None:
    """Viết (Ollama) -> kiểm định -> hình -> giọng -> dựng một Short. None nếu bỏ tin."""
    thu_muc.mkdir(parents=True, exist_ok=True)
    _, mo_dau = kich_ban.chon_mo_dau(tt, "mo_dau_short")
    with ollama.ollama(cfg):
        kb = kich_ban.viet_muc(cfg, tin, tin["van_ban"], 125, mo_dau, "short", _cho_phep(cfg))
    if not kb:
        return None
    if nhuong:
        nhuong()
    media = hinh.lay_media(cfg, tin, kb, thu_muc / "media")
    if not media:
        log.warning("Không có hình đúng chủ đề cho '%s', bỏ Short", tin["tieu_de"][:60])
        return None
    if nhuong:
        nhuong()
    kq = dung_ban.lam_short(cfg, tin, kb, media, thu_muc, nhuong)
    kq["kb"], kq["tin"] = kb, tin
    return kq


def so_short_hom_nay(cfg: dict, tt, bay_gio: datetime | None = None) -> tuple[int, str]:
    """(số Short đã làm hôm nay theo giờ giờ VN, ngày)."""
    tz = ZoneInfo(cfg["lich"].get("mui_gio", "Asia/Ho_Chi_Minh"))
    ngay = (bay_gio or datetime.now(tz)).astimezone(tz).strftime("%Y-%m-%d")
    td = tt.lay_tien_do("short_ngay")
    return (td["tap"] if td["meta"].get("ngay") == ngay else 0), ngay


def _du_o_dia(cfg: dict) -> bool:
    gb = shutil.disk_usage(_ch.duong_du_lieu(cfg)).free / 2**30
    if gb < cfg["chung"]["dung_luong_toi_thieu_gb"]:
        log.warning("Ổ đĩa còn %.1f GB < %s GB: không tạo video mới", gb, cfg["chung"]["dung_luong_toi_thieu_gb"])
        return False
    return True


def lam_short_nong(cfg: dict, tt, kho: list[dict], nhuong=None) -> int:
    """Làm Short cho các tin nóng chưa làm (tối đa `so_short_toi_da_ngay`/ngày). Trả về số Short đã xếp hàng."""
    n, ngay = so_short_hom_nay(cfg, tt)
    xong = 0
    ung = sorted((t for t in kho if t.get("nong") and not t.get("da_short") and not t.get("loi_short")),
                 key=nguon.so_sanh_tin)
    for t in ung:
        if n >= cfg["tin"]["so_short_toi_da_ngay"] or not _du_o_dia(cfg):
            break
        log.info("Làm Short (điểm %d, %s): %s", t["diem"], ", ".join(t["ly_do"]), t["tieu_de"][:80])
        thu_muc = _ch.duong_dau_ra(cfg) / "short" / datetime.now().strftime("%Y%m%d_%H%M%S")
        try:
            kq = tao_short(cfg, t, thu_muc, tt, nhuong)
        except Exception:  # noqa: BLE001
            log.exception("Làm Short lỗi: %s", t["tieu_de"][:60])
            t["loi_short"] = True
            continue
        if not kq:
            t["loi_short"] = True
            shutil.rmtree(thu_muc, ignore_errors=True)
            continue
        tt.them_hang_doi(kq["video"], None, tieu_de=kq["tieu_de"], mo_ta=kq["mo_ta"], the=kq["the"],
                         thumbnail=kq["thumbnail"], loai="short",
                         meta={"url_tin": t["url"], "thoi_luong": round(kq["thoi_luong"], 1), "diem": t["diem"]})
        shutil.rmtree(thu_muc / "media", ignore_errors=True)
        (thu_muc / "short.wav").unlink(missing_ok=True)
        t["da_short"] = True
        n += 1
        xong += 1
        tt.dat_tien_do("short_ngay", n, {"ngay": ngay})
    return xong


def san_tin(cfg: dict) -> None:
    """Timer "san-tin" (đã giữ khoá ưu tiên nếu [lich] giu_khoa_uu_tien)."""
    tt = trang_thai.mo(cfg)
    cap_nhat_kho(cfg, tt)
    kho = doc_kho(cfg)
    if any(t.get("nong") and not t.get("da_short") and not t.get("loi_short") for t in kho):
        lam_short_nong(cfg, tt, kho, nhuong=None)
        ghi_kho(cfg, kho)


# ---------------------------------------------------------------- bản tin dài
def so_tu_moi_tin(cfg: dict, tin: dict, n: int) -> int:
    """Ngân sách từ cho một chương: mục tiêu ~ (trung bình 8-12 phút) chia đều, không vượt 90% độ dài bài nguồn."""
    phut = (cfg["tin"]["ban_tin_phut_toi_thieu"] + cfg["tin"]["ban_tin_phut_toi_da"]) / 2 - 0.4
    tong = phut * 60 * 2.55 - 90
    nguon_tu = len(tin["van_ban"].split())
    return int(max(140, min(450, tong / max(n, 1), 0.9 * nguon_tu)))


def tao_ban_tin(cfg: dict, cac_tin: list[dict], thu_muc: Path, tt, ngay: datetime, nhuong=None,
                tien_do=None, so_tu: int | None = None) -> dict | None:
    """Viết các chương + mở/kết, tìm hình, dựng. None nếu còn < `ban_tin_toi_thieu` chương hợp lệ."""
    thu_muc.mkdir(parents=True, exist_ok=True)
    muc = []
    _, mo_dau = kich_ban.chon_mo_dau(tt, "mo_dau_ban_tin")
    with ollama.ollama(cfg):
        for t in cac_tin:
            if nhuong:
                nhuong()
            if t.get("kb_dai"):
                kb = t["kb_dai"]
            else:
                kb = kich_ban.viet_muc(cfg, t, t["van_ban"], so_tu or so_tu_moi_tin(cfg, t, len(cac_tin)), mo_dau,
                                       "dai", _cho_phep(cfg))
                if kb:
                    t["kb_dai"] = kb  # nhớ để lần chạy lại khỏi viết lại
            if kb:
                muc.append({"tin": t, "kb": kb})
        if len(muc) < cfg["tin"]["ban_tin_toi_thieu"]:
            return None
        ngay_c = dung_ban.ngay_chu(ngay)
        khung = None
        for _ in range(2):
            khung = kich_ban.viet_khung_ban_tin(cfg, [m["kb"]["title"] for m in muc], ngay_c, mo_dau)
            if khung:
                break
    if not khung:
        log.warning("Không viết được mở đầu/kết bản tin")
        return None
    hop_le = []
    for m in muc:
        if nhuong:
            nhuong()
        m["media"] = hinh.lay_media(cfg, m["tin"], m["kb"], thu_muc / "media")
        if m["media"]:
            hop_le.append(m)
        else:
            log.warning("Bỏ chương (không có hình đúng chủ đề): %s", m["kb"]["title"])
    if len(hop_le) < cfg["tin"]["ban_tin_toi_thieu"]:
        return None
    kq = dung_ban.lam_ban_tin(cfg, hop_le, khung, thu_muc, ngay, nhuong, tien_do)
    kq["muc"] = hop_le
    return kq


def dung_nen(cfg: dict) -> None:
    """Timer "dung-nen" (06:00): bản tin dài từ kho; hẹn đăng 08:00 giờ VN."""
    khoa.ha_uu_tien_tien_trinh()
    tt = trang_thai.mo(cfg)
    kho = don_kho(cfg, doc_kho(cfg))
    ung = sorted((t for t in kho if not t.get("da_ban_tin")), key=nguon.so_sanh_tin)
    if len(ung) < cfg["tin"]["ban_tin_toi_thieu"]:
        log.info("Chỉ có %d tin (< %d): không làm bản tin, gộp sang hôm sau", len(ung), cfg["tin"]["ban_tin_toi_thieu"])
        ghi_kho(cfg, kho)
        return
    if not _du_o_dia(cfg):
        return
    chon = ung[:cfg["tin"]["ban_tin_toi_da"]]
    tz = ZoneInfo(cfg["lich"].get("mui_gio", "Asia/Ho_Chi_Minh"))
    thu_muc = _ch.duong_dau_ra(cfg) / "ban_tin" / datetime.now(tz).strftime("%Y%m%d")
    try:
        kq = tao_ban_tin(cfg, chon, thu_muc, tt, datetime.now(ZoneInfo(MUI_GIO_MY)), nhuong=khoa.nhuong_uu_tien)
    finally:
        ghi_kho(cfg, kho)  # lưu kịch bản đã viết (kb_dai)
    if not kq:
        log.warning("Không đủ chương hợp lệ cho bản tin hôm nay, tin ở lại kho")
        return
    gio = youtube.gio_dang_ke_tiep(cfg)
    tt.them_hang_doi(kq["video"], gio, tieu_de=kq["tieu_de"], mo_ta=kq["mo_ta"], the=kq["the"], thumbnail=kq["thumbnail"],
                     loai="ban_tin", meta={"thoi_luong": round(kq["thoi_luong"], 1), "so_tin": len(kq["muc"])})
    dung_hang = {m["tin"]["url"] for m in kq["muc"]}
    ghi_kho(cfg, [t for t in kho if t["url"] not in dung_hang])
    shutil.rmtree(thu_muc / "media", ignore_errors=True)
    (thu_muc / "ban_tin.wav").unlink(missing_ok=True)
    log.info("Đã xếp hàng bản tin %.1f phút, %d tin, hẹn %s", kq["thoi_luong"] / 60, len(kq["muc"]), gio)


# ---------------------------------------------------------------- làm thử
def lam_thu(cfg: dict, thu_muc: Path) -> Path | None:
    """Làm thử 1 Short từ tin tốt nhất 24 giờ qua, KHÔNG đăng và KHÔNG ghi trạng thái chống trùng."""
    thu_muc = Path(thu_muc)
    tt = trang_thai.mo(cfg)
    ds = []
    for t in nguon.thu_thap(cfg):
        try:
            t["van_ban"], html = nguon.lay_van_ban(t, cfg)
        except Exception:  # noqa: BLE001
            continue
        if len(t["van_ban"]) < cfg["tin"]["ky_tu_toi_thieu"] or not nguon.bai_dung_duoc(t["van_ban"]):
            continue
        t["anh_urls"] = hinh.anh_bai_viet(html, t["url"], t["ngay"]) if html else []
        t["diem"], t["ly_do"] = nguon.cham_diem(t)
        ds.append(t)
        if len(ds) >= 8:
            break
    for t in sorted(ds, key=nguon.so_sanh_tin):
        kq = tao_short(cfg, t, thu_muc, tt)
        if kq:
            (thu_muc / "mo_ta.txt").write_text(f"{kq['tieu_de']}\n\n{kq['mo_ta']}\n\nTags: {', '.join(kq['the'])}\n", "utf-8")
            return kq["video"]
    return None
