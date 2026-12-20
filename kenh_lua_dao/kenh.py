"""Hợp đồng gói kênh với kenh_chung: san_tin(cfg), dung_nen(cfg), lam_thu(cfg, thu_muc). Mọi giờ là giờ New York.

san_tin (mỗi giờ, 06..22): chỉ tải RSS các nguồn chính thống Mỹ vào kho (`du_lieu/<ma>/kho.json`), nhẹ, không giữ khoá ưu tiên.
dung_nen (19:30): mỗi lần 1 chủ đề -> 1 bản dài 6-8 phút + 1 Short cùng chủ đề; ưu tiên thấp, gọi khoa.nhuong_uu_tien() giữa các bước.
  Chủ đề: (a) cảnh báo mới trong 72 giờ từ kho (FTC, FBI IC3, CISA, CFPB, SEC...) chưa làm; (b) không có thì lấy chủ đề dự phòng
  trong chu_de.json (mỗi chủ đề kèm 1-2 trang nguồn chính thống). Không làm lại chủ đề đã làm (SQLite: url + tiêu đề gần giống).
  Bản dài hẹn đăng `gio_dang` (12:00), Short hẹn `gio_short` (21:00) sau bản dài.
"""
from __future__ import annotations

import json
import logging
import os
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from kenh_chung import cau_hinh as _ch
from kenh_chung import khoa, ollama, trang_thai, youtube

from . import dung_ban, kich_ban, nguon

log = logging.getLogger("kenh_lua_dao")
CHU_DE = Path(__file__).with_name("chu_de.json")
THU_TU_NGUON = {"ftc": 0, "ic3": 1, "ftc_bao_chi": 2, "fbi": 3, "cisa": 4, "cfpb": 5, "sec": 6}


def _luc(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------- kho cảnh báo
def _duong_kho(cfg: dict) -> Path:
    return _ch.duong_du_lieu(cfg) / "kho.json"


def doc_kho(cfg: dict) -> dict:
    p = _duong_kho(cfg)
    if p.exists():
        try:
            return {"bai": json.loads(p.read_text("utf-8")).get("bai", [])}
        except (ValueError, AttributeError):
            log.warning("Kho hỏng, bắt đầu lại")
    return {"bai": []}


def ghi_kho(cfg: dict, kho: dict) -> None:
    p = _duong_kho(cfg)
    tam = p.with_suffix(".tmp")
    tam.write_text(json.dumps(kho, ensure_ascii=False, indent=1), "utf-8")
    os.replace(tam, p)


def cap_nhat_kho(cfg: dict, kho: dict, bay_gio: datetime | None = None, bai_moi: list[dict] | None = None) -> int:
    """Thêm cảnh báo mới, bỏ bài quá `gio_giu` giờ. Trả về số bài mới."""
    bay_gio = bay_gio or datetime.now(timezone.utc)
    co = {b["url"] for b in kho["bai"]}
    moi = [b for b in (bai_moi if bai_moi is not None else nguon.thu_thap(cfg, bay_gio)) if b["url"] not in co]
    kho["bai"] = [b for b in kho["bai"] + moi if bay_gio - _luc(b["ngay"]) <= timedelta(hours=cfg["tin"]["gio_giu"])]
    return len(moi)


def san_tin(cfg: dict) -> None:
    """Timer "san-tin": chỉ tải RSS vào kho (không giữ khoá ưu tiên: [lich] giu_khoa_uu_tien = false)."""
    kho = doc_kho(cfg)
    moi = cap_nhat_kho(cfg, kho)
    ghi_kho(cfg, kho)
    log.info("%d cảnh báo mới, kho còn %d", moi, len(kho["bai"]))


# ---------------------------------------------------------------- chọn chủ đề
def ds_chu_de() -> list[dict]:
    """Chủ đề dự phòng xếp xen kẽ các nhóm để hai ngày liền không cùng nhóm."""
    ds = json.loads(CHU_DE.read_text(encoding="utf-8"))
    nhom: dict[str, list] = {}
    for x in ds:
        nhom.setdefault(x["nhom"], []).append(x)
    ra, k = [], list(nhom.values())
    while any(k):
        for q in k:
            if q:
                ra.append(q.pop(0))
    return ra


def _id_chu_de(cd: dict) -> str:
    return "chude:" + cd["id"]


def da_lam(tt, cd: dict) -> bool:
    if cd.get("loai") == "canh_bao":
        return tt.da_dung_url(cd["id"]) or tt.da_dung_gan_giong(cd["ten"], 0.7, 60)
    return tt.da_dung_url(_id_chu_de(cd)) or tt.da_dung_gan_giong(cd["ten"], 0.85, 365)


def ghi_da_lam(tt, cd: dict) -> None:
    if cd.get("loai") == "canh_bao":
        tt.ghi_tin(cd["id"], cd["ten"], cd.get("nhom", ""))
    else:
        tt.ghi_tin(_id_chu_de(cd), cd["ten"], "chu_de")


def ung_vien_canh_bao(cfg: dict, kho: dict, bay_gio: datetime | None = None) -> list[dict]:
    """Cảnh báo trong `gio_toi_da` giờ: nguồn ưu tiên trước (FTC, IC3, ...), mới trước."""
    bay_gio = bay_gio or datetime.now(timezone.utc)
    ds = [b for b in kho["bai"] if bay_gio - _luc(b["ngay"]) <= timedelta(hours=cfg["tin"]["gio_toi_da"])]
    ds.sort(key=lambda b: (THU_TU_NGUON.get(b.get("nhom"), 9), -_luc(b["ngay"]).timestamp()))
    return [{"loai": "canh_bao", "id": b["url"], "ten": b["tieu_de"], "nguon": [b["url"]], "nhom": b.get("nhom", ""), "kenh": "sms"} for b in ds]


def ung_vien(cfg: dict, tt, kho: dict, bay_gio: datetime | None = None) -> list[dict]:
    """Thứ tự thử: cảnh báo mới chưa làm, rồi chủ đề dự phòng chưa làm."""
    ra = [c for c in ung_vien_canh_bao(cfg, kho, bay_gio) if not da_lam(tt, c)]
    ra += [dict(c, loai="chu_de") for c in ds_chu_de() if not da_lam(tt, dict(c, loai="chu_de"))]
    return ra


def doc_nguon(cfg: dict, cd: dict) -> str:
    """Văn bản trang nguồn chính thống của chủ đề; "" nếu không đủ dữ kiện."""
    vb = nguon.van_ban_nhieu(cd["nguon"], cfg)
    if len(vb) < cfg["tin"]["ky_tu_toi_thieu"]:
        log.info("Bỏ (nguồn quá ngắn): %s", cd["ten"][:80])
        return ""
    return vb


# ---------------------------------------------------------------- làm một chủ đề
def giai_phong_mo_hinh(cfg: dict) -> None:
    """Bỏ mô hình viết khỏi RAM trước khi dựng hình."""
    try:
        import requests
        requests.post(cfg["ollama"]["url"].rstrip("/") + "/api/generate", json={"model": cfg["ollama"]["model"], "keep_alive": 0}, timeout=30)
    except Exception:  # noqa: BLE001
        pass


def viet_chu_de(cfg: dict, cd: dict, vb: str) -> tuple[dict, dict] | None:
    """(kb dài, kb short) hoặc None nếu kiểm định không đạt."""
    with ollama.ollama(cfg):
        dai = kich_ban.viet_dai(cfg, cd, vb)
        if not dai:
            return None
        short = kich_ban.viet_short(cfg, cd, dai, vb)
        giai_phong_mo_hinh(cfg)
    return (dai, short) if short else None


def dung_chu_de(cfg: dict, dai: dict, short: dict | None, thu_muc: Path, nhuong=None, tien_do=None) -> dict:
    thu_muc = Path(thu_muc)
    kq = {"dai": dung_ban.lam_dai(cfg, dai, thu_muc / "dai", nhuong, tien_do)}
    if nhuong:
        nhuong()
    kq["short"] = dung_ban.lam_short(cfg, short, thu_muc / "short", nhuong) if short else None
    return kq


def _du_o_dia(cfg: dict) -> bool:
    gb = shutil.disk_usage(_ch.duong_du_lieu(cfg)).free / 2**30
    if gb < cfg["chung"]["dung_luong_toi_thieu_gb"]:
        log.warning("Ổ đĩa còn %.1f GB < %s GB: không tạo video mới", gb, cfg["chung"]["dung_luong_toi_thieu_gb"])
        return False
    return True


def _gio_trong(cfg: dict, tt, loai: str, gio: list[str], sau: datetime | None = None) -> datetime | None:
    ban = {_luc(h["gio_dang"]) for h in tt.hang_doi() if h["loai"] == loai and h["gio_dang"] and h["trang_thai"] != "loi"}
    return youtube.gio_dang_ke_tiep(cfg, gio, sau, cach_toi_thieu_phut=40, bo_qua=ban)


def xep_hang_doi(cfg: dict, tt, cd: dict, kq: dict, bay_gio: datetime | None = None) -> tuple[datetime | None, datetime | None]:
    """Bản dài hẹn `gio_dang`, Short hẹn `gio_short` sau bản dài (Short hé một phần, mời xem bản dài)."""
    y = cfg["youtube"]
    g_dai = _gio_trong(cfg, tt, "dai", y["gio_dang"], bay_gio)
    d = kq["dai"]
    meta = {"chu_de": cd["id"], "ten": cd["ten"], "nguon": cd["nguon"], "thoi_luong": round(d["thoi_luong"], 1), "im_lang": d["im_lang"]}
    tt.them_hang_doi(d["video"], g_dai, tieu_de=d["tieu_de"], mo_ta=d["mo_ta"], the=d["the"], thumbnail=d["thumbnail"], loai="dai", meta=meta)
    g_short = None
    s = kq.get("short")
    if s and s["thoi_luong"] <= 59.5:
        g_short = _gio_trong(cfg, tt, "short", y["gio_short"], g_dai or bay_gio)
        tt.them_hang_doi(s["video"], g_short, tieu_de=s["tieu_de"], mo_ta=s["mo_ta"], the=s["the"], thumbnail=s["thumbnail"], loai="short",
                         meta={**meta, "thoi_luong": round(s["thoi_luong"], 1)})
    elif s:
        log.warning("Short dài %.1f giây (> 59.5): không đăng Short", s["thoi_luong"])
    return g_dai, g_short


def dung_nen(cfg: dict) -> None:
    """Timer "dung-nen" (19:30 New York): 1 chủ đề -> bản dài + Short, xếp hàng hẹn giờ."""
    khoa.ha_uu_tien_tien_trinh()
    tt, kho = trang_thai.mo(cfg), doc_kho(cfg)
    if cap_nhat_kho(cfg, kho):
        ghi_kho(cfg, kho)
    if not _du_o_dia(cfg):
        return
    thu = 0
    for cd in ung_vien(cfg, tt, kho):
        if thu >= cfg["tin"]["so_chu_de_thu"]:
            break
        thu += 1
        khoa.nhuong_uu_tien()
        vb = doc_nguon(cfg, cd)
        if not vb:
            ghi_da_lam(tt, cd)
            continue
        log.info("Làm chủ đề (%s): %s", cd["loai"], cd["ten"][:80])
        kb = viet_chu_de(cfg, cd, vb)
        if not kb:
            log.warning("Kịch bản không qua kiểm định, bỏ chủ đề: %s", cd["ten"][:80])
            ghi_da_lam(tt, cd)
            continue
        thu_muc = _ch.duong_dau_ra(cfg) / datetime.now(ZoneInfo(cfg["lich"]["mui_gio"])).strftime("%Y%m%d")
        try:
            kq = dung_chu_de(cfg, kb[0], kb[1], thu_muc, khoa.nhuong_uu_tien)
        except Exception:  # noqa: BLE001
            log.exception("Dựng lỗi: %s", cd["ten"][:60])
            shutil.rmtree(thu_muc, ignore_errors=True)
            ghi_da_lam(tt, cd)
            continue
        g_dai, g_short = xep_hang_doi(cfg, tt, cd, kq)
        ghi_da_lam(tt, cd)
        shutil.rmtree(thu_muc / "dai" / "anh", ignore_errors=True)
        shutil.rmtree(thu_muc / "short" / "anh", ignore_errors=True)
        log.info("Đã xếp hàng bản dài %.1f phút (hẹn %s) và Short (hẹn %s)", kq["dai"]["thoi_luong"] / 60,
                 youtube.chu_gio(cfg, g_dai) if g_dai else "ngay", youtube.chu_gio(cfg, g_short) if g_short else "không có")
        return
    log.warning("Không làm được chủ đề nào hôm nay (đã thử %d)", thu)


# ---------------------------------------------------------------- làm thử
def lam_thu(cfg: dict, thu_muc: Path) -> Path | None:
    """Làm thử 1 chủ đề kế tiếp (bản dài + Short), KHÔNG đăng và KHÔNG ghi là đã làm. Trả về đường dẫn bản dài."""
    thu_muc = Path(thu_muc)
    tt, kho = trang_thai.mo(cfg), {"bai": []}
    cap_nhat_kho(cfg, kho)
    for cd in ung_vien(cfg, tt, kho)[: cfg["tin"]["so_chu_de_thu"]]:
        vb = doc_nguon(cfg, cd)
        kb = vb and viet_chu_de(cfg, cd, vb)
        if not kb:
            continue
        kq = dung_chu_de(cfg, kb[0], kb[1], thu_muc)
        (thu_muc / "mo_ta.txt").write_text(f"{kq['dai']['tieu_de']}\n\n{kq['dai']['mo_ta']}\n\nTags: {', '.join(kq['dai']['the'])}\n", "utf-8")
        return kq["dai"]["video"]
    return None
