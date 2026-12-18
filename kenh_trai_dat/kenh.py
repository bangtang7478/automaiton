"""Hợp đồng gói kênh với kenh_chung: san_tin(cfg), dung_nen(cfg), lam_thu(cfg, thu_muc).

san_tin (mỗi giờ, nhẹ): tải dữ liệu USGS / NASA EONET / NOAA NHC vào kho `du_lieu/trai_dat/kho.json`.
dung_nen (07:00 New York, nice 19): chọn 3-5 sự kiện đáng kể của 48 giờ qua, viết, dựng 1 video dài + 1 Short, xếp hàng đăng
18:30 (dài) và 13:00 (Short) giờ New York. Dưới 3 sự kiện thì dựng video giải thích một chủ đề từ chu_de.json.
Sự kiện đã làm ghi vào SQLite theo URL sự kiện (trang_thai.ghi_tin), không bao giờ làm lại.
"""
from __future__ import annotations

import json
import logging
import os
import random
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from kenh_chung import cau_hinh as _ch
from kenh_chung import khoa, ollama, rss, trang_thai, youtube

from . import dung_ban, kich_ban, nguon, su_kien

log = logging.getLogger("kenh_trai_dat")
MUI_GIO_MY = "America/New_York"
CHU_DE = Path(__file__).with_name("chu_de.json")
NHOM_THEO_LOAI = {"quake": ("dong_dat", "kien_tao", "song_than"), "volcano": ("nui_lua", "kien_tao"), "storm": ("bao", "oceano"),
                  "wildfire": ("cay_chay", "bao"), "flood": ("bao", "oceano"), "landslide": ("dong_dat", "nui_lua")}


# ---------------------------------------------------------------- kho
def _duong_kho(cfg: dict) -> Path:
    return _ch.duong_du_lieu(cfg) / "kho.json"


def doc_kho(cfg: dict) -> dict:
    p = _duong_kho(cfg)
    if p.exists():
        try:
            d = json.loads(p.read_text("utf-8"))
            return {"su_kien": d.get("su_kien", {}), "tinh_trang": d.get("tinh_trang", {}), "cap_nhat": d.get("cap_nhat", "")}
        except (ValueError, AttributeError):
            log.warning("Kho sự kiện hỏng, bắt đầu lại")
    return {"su_kien": {}, "tinh_trang": {}, "cap_nhat": ""}


def ghi_kho(cfg: dict, kho: dict) -> None:
    p = _duong_kho(cfg)
    tam = p.with_suffix(".tmp")
    tam.write_text(json.dumps(kho, ensure_ascii=False, indent=1), "utf-8")
    os.replace(tam, p)


def cap_nhat_kho(cfg: dict, kho: dict, bay_gio: datetime | None = None, moi: list[dict] | None = None, tinh_trang: dict | None = None) -> int:
    """Gộp sự kiện mới tải (bản mới thay bản cũ cùng id), bỏ sự kiện quá `gio_giu` giờ. Trả về số sự kiện mới."""
    bay_gio = bay_gio or datetime.now(timezone.utc)
    if moi is None:
        moi, tinh_trang = nguon.thu_thap(cfg)
    them = 0
    for e in moi:
        them += e["id"] not in kho["su_kien"]
        kho["su_kien"][e["id"]] = e
    han = timedelta(hours=cfg["su_kien"]["gio_giu"])
    kho["su_kien"] = {i: e for i, e in kho["su_kien"].items() if bay_gio - su_kien.luc(e["gio"]) <= han}
    kho["tinh_trang"] = tinh_trang or kho.get("tinh_trang", {})
    kho["cap_nhat"] = bay_gio.strftime("%Y-%m-%dT%H:%M:%SZ")
    return them


def san_tin(cfg: dict) -> None:
    """Timer "san-tin": chỉ tải dữ liệu vào kho (nhẹ), không dựng gì."""
    kho = doc_kho(cfg)
    moi = cap_nhat_kho(cfg, kho)
    ghi_kho(cfg, kho)
    tt = trang_thai.mo(cfg)
    ung = su_kien.chon(cfg, list(kho["su_kien"].values()), tt.da_dung_url)
    log.info("%d sự kiện mới, %d trong kho, %d đáng kể chưa làm; nguồn: %s", moi, len(kho["su_kien"]), len(ung), kho["tinh_trang"])


# ---------------------------------------------------------------- tiện ích
def _ngay(cfg: dict, bay_gio: datetime | None = None) -> str:
    tz = ZoneInfo(cfg["lich"].get("mui_gio", MUI_GIO_MY))
    return (bay_gio or datetime.now(tz)).astimezone(tz).strftime("%Y-%m-%d")


def _du_o_dia(cfg: dict) -> bool:
    gb = shutil.disk_usage(_ch.duong_du_lieu(cfg)).free / 2**30
    if gb < cfg["chung"]["dung_luong_toi_thieu_gb"]:
        log.warning("Ổ đĩa còn %.1f GB < %s GB: không tạo video mới", gb, cfg["chung"]["dung_luong_toi_thieu_gb"])
        return False
    return True


def _cho_phep(cfg: dict) -> tuple:
    import re
    return tuple(re.findall(r"\w+", cfg["kich_ban"]["dong_ten"])) + tuple(su_kien.THANG)


def tai_van_ban(url: str, cfg: dict) -> str:
    """Văn bản trang nguồn (hàm riêng để test mock)."""
    return rss.noi_dung_bai(url, cfg)


def doc_chu_de() -> list[dict]:
    return json.loads(CHU_DE.read_text("utf-8"))


def chon_chu_de(cfg: dict, tt, nhom: tuple = (), tai=None, bay_gio: datetime | None = None) -> tuple[dict, str] | None:
    """Chủ đề chưa dùng, nhóm ưu tiên trước, thứ tự xáo cố định theo ngày; trả (chủ đề, văn bản nguồn) khi đủ chữ."""
    tai = tai or tai_van_ban
    ds = [c for c in doc_chu_de() if not tt.da_dung_url(url_chu_de(c))]
    random.Random(_ngay(cfg, bay_gio)).shuffle(ds)
    ds.sort(key=lambda c: 0 if c["nhom"] in nhom else 1)
    for c in ds[:12]:
        van = []
        for u in [c["url"]] + list(c.get("them", [])):
            try:
                van.append(tai(u, cfg))
            except Exception as e:  # noqa: BLE001
                log.warning("Không tải được %s: %s", u, e)
        van_ban = "\n\n".join(v for v in van if v)
        if len(van_ban) >= cfg["kich_ban"]["ky_tu_chu_de_toi_thieu"]:
            return c, van_ban
        log.info("Bỏ chủ đề %s: nguồn quá ngắn (%d ký tự)", c["id"], len(van_ban))
    return None


def url_chu_de(c: dict) -> str:
    return f"https://chu-de.trai-dat.invalid/{c['id']}"


def tim_anh(cfg: dict, e: dict, thu_muc: Path) -> list[Path]:
    """Ảnh NASA/Wikimedia (PD) cho bão, núi lửa, cháy rừng; lỗi thì không có ảnh, video vẫn dựng."""
    if not cfg["su_kien"].get("dung_anh_nasa") or e["loai"] not in ("storm", "volcano", "wildfire"):
        return []
    from kenh_chung import nguon_media
    tu = {"storm": "tropical cyclone satellite", "volcano": "volcano eruption satellite", "wildfire": "wildfire satellite"}[e["loai"]]
    try:
        return nguon_media.tim_va_tai(cfg, tu, thu_muc / "anh", so_luong=1, nguon=("nasa",))
    except Exception as ex:  # noqa: BLE001
        log.warning("Không tìm được ảnh cho %s: %s", e["ten"], ex)
        return []


def viet_cac_su_kien(cfg: dict, ds: list[dict], tt, nhuong=None, tai_nen=None) -> list[dict]:
    """Viết phần giải thích cho từng sự kiện (cần đang trong `ollama.ollama(cfg)`). Trả về [{"e","kb","nguon"}]; sự kiện hỏng bị bỏ."""
    nen_cache: dict[str, str] = {}
    ra = []
    for e in ds:
        if nhuong:
            nhuong()
        if e["loai"] not in nen_cache:
            nen_cache[e["loai"]] = su_kien.tai_nen(cfg, e["loai"], tai_nen)
        van = su_kien.van_ban_nguon(cfg, e, nen_cache[e["loai"]])
        kb = kich_ban.viet_su_kien(cfg, e, van, cfg["kich_ban"]["tu_moi_su_kien"], kich_ban.chon_mo_dau(tt), "dai", _cho_phep(cfg))
        if kb:
            ra.append({"e": e, "kb": dung_ban.hoan_chinh(e, kb), "nguon": van})
    return ra


def _ghi_da_lam(tt, e: dict) -> None:
    tt.ghi_tin(e["url"], e["ten"], e["nguon"])
    for c in e.get("cum", []):
        tt.ghi_tin(f"{e['url']}#cum-{c['id']}", f"{e['ten']} (cụm {c['id']})", e["nguon"])


# ---------------------------------------------------------------- dựng nền
def dung_nen(cfg: dict, bay_gio: datetime | None = None) -> None:
    """Timer "dung-nen": 1 video dài + 1 Short, hẹn đăng 18:30 / 13:00 giờ New York."""
    khoa.ha_uu_tien_tien_trinh()
    tt, kho = trang_thai.mo(cfg), doc_kho(cfg)
    ngay = _ngay(cfg, bay_gio)
    if tt.lay_tien_do("dung_nen_ngay")["meta"].get("ngay") == ngay:
        log.info("Hôm nay (%s) đã dựng, bỏ qua", ngay)
        return
    cap_nhat_kho(cfg, kho, bay_gio)
    ghi_kho(cfg, kho)
    if not _du_o_dia(cfg):
        return
    ung = su_kien.chon(cfg, list(kho["su_kien"].values()), tt.da_dung_url, bay_gio)[:cfg["su_kien"]["ban_tin_toi_da"] + 2]
    thu_muc = _ch.duong_dau_ra(cfg) / ngay.replace("-", "")
    thu_muc.mkdir(parents=True, exist_ok=True)
    now = (bay_gio or datetime.now(ZoneInfo(MUI_GIO_MY))).astimezone(ZoneInfo(MUI_GIO_MY))
    nhuong = khoa.nhuong_uu_tien
    muc, gt, cd, short_muc = [], None, None, None
    with ollama.ollama(cfg):
        muc = viet_cac_su_kien(cfg, ung, tt, nhuong)[:cfg["su_kien"]["ban_tin_toi_da"]]
        if len(muc) >= cfg["su_kien"]["ban_tin_toi_thieu"]:
            nhom = NHOM_THEO_LOAI.get(muc[0]["e"]["loai"], ())
            x = chon_chu_de(cfg, tt, nhom)
            if x:
                cd_gt, van = x
                kb = kich_ban.viet_chu_de(cfg, cd_gt, van, cfg["kich_ban"]["tu_giai_thich"], "giai_thich", _cho_phep(cfg))
                if kb:
                    gt, cd = {"tieu_de": cd_gt["tieu_de"], "cau": kb["sentences"], "cd": cd_gt}, cd_gt
            top = muc[0]
            short_muc = _viet_short(cfg, top["e"], top["nguon"], tt)
        else:
            log.warning("Chỉ có %d sự kiện đáng kể: dựng video chủ đề dự phòng", len(muc))
            x = chon_chu_de(cfg, tt, NHOM_THEO_LOAI.get(ung[0]["loai"], ()) if ung else ())
            if not x:
                log.error("Không có chủ đề dự phòng nào đủ nguồn")
                return
            cd, van = x
            kb_cd = kich_ban.viet_chu_de(cfg, cd, van, cfg["kich_ban"]["tu_chu_de"], "dai", _cho_phep(cfg))
            if not kb_cd:
                return
            if ung:
                top = viet_cac_su_kien(cfg, ung[:1], tt, nhuong)
                short_muc = _viet_short(cfg, ung[0], top[0]["nguon"], tt) if top else None
    # --- dựng (đã tắt Ollama)
    if len(muc) >= cfg["su_kien"]["ban_tin_toi_thieu"]:
        anh = {m["e"]["id"]: tim_anh(cfg, m["e"], thu_muc) for m in muc}
        kq = dung_ban.lam_ban_tin(cfg, muc, gt, thu_muc, now, nhuong=nhuong, bien=_bien(tt), anh=anh)
        da_lam = [m["e"] for m in muc]
        loai_q, meta = "ban_tin", {"so_su_kien": len(muc), "su_kien": [m["e"]["id"] for m in muc]}
    else:
        kq = dung_ban.lam_chu_de(cfg, cd, kb_cd, thu_muc, now, nhuong=nhuong)
        da_lam, loai_q, meta = [], "chu_de", {"chu_de": cd["id"], "nguon": [cd["url"]] + cd.get("them", [])}
    gio = youtube.gio_dang_ke_tiep(cfg)
    tt.them_hang_doi(kq["video"], gio, tieu_de=kq["tieu_de"], mo_ta=kq["mo_ta"], the=kq["the"], thumbnail=kq["thumbnail"], loai=loai_q,
                     meta={**meta, "thoi_luong": round(kq["thoi_luong"], 1)})
    (thu_muc / "ban_tin.wav").unlink(missing_ok=True)
    (thu_muc / "chu_de.wav").unlink(missing_ok=True)
    for e in da_lam:
        _ghi_da_lam(tt, e)
    if cd:
        tt.ghi_tin(url_chu_de(cd), cd["tieu_de"], "chu_de")
    if short_muc:
        ts = _dung_short(cfg, short_muc, thu_muc / "short", tt, nhuong)
        if ts:
            _ghi_da_lam(tt, short_muc["e"])
    tt.dat_tien_do("dung_nen_ngay", 1, {"ngay": ngay})
    log.info("Đã xếp hàng video %s %.1f phút, hẹn %s", loai_q, kq["thoi_luong"] / 60, gio)


def _bien(tt) -> int:
    n = tt.lay_tien_do("bien_mo_dau")["tap"]
    tt.dat_tien_do("bien_mo_dau", n + 1)
    return n


def _viet_short(cfg: dict, e: dict, van_ban: str, tt) -> dict | None:
    kb = kich_ban.viet_su_kien(cfg, e, van_ban, 55, kich_ban.chon_mo_dau(tt, "mo_dau_short"), "short", _cho_phep(cfg))
    return {"e": e, "kb": dung_ban.hoan_chinh(e, kb)} if kb else None


def _dung_short(cfg: dict, m: dict, thu_muc: Path, tt, nhuong=None) -> dict | None:
    try:
        kq = dung_ban.lam_short(cfg, m["e"], m["kb"], thu_muc, nhuong)
    except Exception:  # noqa: BLE001
        log.exception("Dựng Short lỗi: %s", m["e"]["ten"])
        return None
    gio = youtube.gio_dang_ke_tiep(cfg, cfg["youtube"]["gio_short"])
    tt.them_hang_doi(kq["video"], gio, tieu_de=kq["tieu_de"], mo_ta=kq["mo_ta"], the=kq["the"], thumbnail=kq["thumbnail"], loai="short",
                     meta={"su_kien": m["e"]["id"], "thoi_luong": round(kq["thoi_luong"], 1)})
    (thu_muc / "short.wav").unlink(missing_ok=True)
    return kq


# ---------------------------------------------------------------- làm thử
def lam_thu(cfg: dict, thu_muc: Path) -> Path | None:
    """Làm thử 1 Short từ sự kiện lớn nhất 48 giờ qua, KHÔNG đăng và KHÔNG ghi là đã làm."""
    thu_muc, tt, kho = Path(thu_muc), trang_thai.mo(cfg), {"su_kien": {}, "tinh_trang": {}}
    cap_nhat_kho(cfg, kho)
    ung = su_kien.chon(cfg, list(kho["su_kien"].values()), lambda _u: False)
    if not ung:
        log.warning("Không có sự kiện đáng kể để làm thử")
        return None
    with ollama.ollama(cfg):
        for e in ung[:3]:
            van = su_kien.van_ban_nguon(cfg, e, su_kien.tai_nen(cfg, e["loai"]))
            m = _viet_short(cfg, e, van, tt)
            if m:
                break
        else:
            return None
    kq = dung_ban.lam_short(cfg, m["e"], m["kb"], thu_muc)
    (thu_muc / "mo_ta.txt").write_text(f"{kq['tieu_de']}\n\n{kq['mo_ta']}\n\nTags: {', '.join(kq['the'])}\n", "utf-8")
    return kq["video"]
