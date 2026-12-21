"""Hợp đồng gói kênh với kenh_chung: san_tin(cfg), dung_nen(cfg), lam_thu(cfg, thu_muc).

san_tin (mỗi 30 phút): gom bài 24 giờ qua vào kho -> gom cụm. Sắp tới một khung Short còn trống (`[youtube] gio_short`,
trước `[tin] short_truoc_gio` giờ) thì lấy tin nóng nhất lúc đó làm Short, hẹn đúng khung. Mọi giờ là giờ New York.
dung_nen: chọn 5 tin lớn nhất, viết, dựng bản tổng hợp, hẹn đăng 08:15. Thiếu tin thì làm với ít nhất 2 tin, mỗi tin sâu hơn.

Kho (`du_lieu/<ma>/kho.json`): {"bai": [bài thô], "chuyen": [chuyện đã làm: {tieu_de, tom_tat, ngay, short, ban_tin, loi}]}.
"Chuyện đã làm" giữ 7 ngày để không kể lại, kể cả khi báo khác đăng lại với tiêu đề khác.
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from kenh_chung import cau_hinh as _ch
from kenh_chung import khoa, ollama, trang_thai, youtube

from . import dung_ban, kich_ban, loc_tin, nguon

log = logging.getLogger("kenh_tin_cong_nghe")
MUI_GIO_MY = "America/New_York"


def _luc(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------- kho
def _duong_kho(cfg: dict) -> Path:
    return _ch.duong_du_lieu(cfg) / "kho.json"


def doc_kho(cfg: dict) -> dict:
    p = _duong_kho(cfg)
    if p.exists():
        try:
            d = json.loads(p.read_text("utf-8"))
            return {"bai": d.get("bai", []), "chuyen": d.get("chuyen", [])}
        except (ValueError, AttributeError):
            log.warning("Kho tin hỏng, bắt đầu lại")
    return {"bai": [], "chuyen": []}


def ghi_kho(cfg: dict, kho: dict) -> None:
    p = _duong_kho(cfg)
    tam = p.with_suffix(".tmp")
    tam.write_text(json.dumps(kho, ensure_ascii=False, indent=1), "utf-8")
    os.replace(tam, p)


def cap_nhat_kho(cfg: dict, kho: dict, bay_gio: datetime | None = None, bai_moi: list[dict] | None = None) -> int:
    """Thêm bài mới, bỏ bài quá `gio_giu` giờ và chuyện quá 7 ngày. Trả về số bài mới."""
    bay_gio = bay_gio or datetime.now(timezone.utc)
    co = {b["url"] for b in kho["bai"]}
    moi = [b for b in (bai_moi if bai_moi is not None else nguon.thu_thap(cfg, bay_gio)) if b["url"] not in co and not loc_tin.ly_do_bo(b)]
    kho["bai"] = [b for b in kho["bai"] + moi if bay_gio - _luc(b["ngay"]) <= timedelta(hours=cfg["tin"]["gio_giu"])]
    kho["chuyen"] = [c for c in kho["chuyen"] if bay_gio - _luc(c["ngay"]) <= timedelta(days=7)]
    return len(moi)


def _da_ke(cum: list[dict], chuyen: list[dict]) -> dict | None:
    """Chuyện đã làm trùng với cụm này (cùng url, hoặc cùng sự việc dù tiêu đề khác)."""
    url = {t["url"] for t in cum}
    for c in chuyen:
        if url & set(c.get("url", [])):
            return c
    if chuyen:
        idf = loc_tin._idf(cum + chuyen)
        for c in chuyen:
            if max(loc_tin.giong(t, c, idf) for t in cum) >= loc_tin.NGUONG + 0.12:
                return c
    return None


def ung_vien(cfg: dict, kho: dict, bay_gio: datetime | None = None) -> list[dict]:
    """Các chuyện trong 24 giờ đạt quy tắc nguồn, điểm cao trước: {"tieu_de","mang","diem","ly_do","cum","chinh","da"}."""
    bay_gio = bay_gio or datetime.now(timezone.utc)
    bai = [b for b in kho["bai"] if bay_gio - _luc(b["ngay"]) <= timedelta(hours=cfg["tin"]["gio_toi_da"])]
    ra = []
    for cum in loc_tin.gom_cum(bai):
        if not loc_tin.dat_quy_tac_nguon(cum, bool(cfg["tin"].get("cho_tin_mot_bao"))):
            continue
        diem, ly = loc_tin.cham_diem(cum, bay_gio)
        chinh = loc_tin.bai_chinh(cum)
        ra.append({"tieu_de": chinh["tieu_de"], "url": chinh["url"], "ngay": max(t["ngay"] for t in cum), "mang": loc_tin.ngach(chinh) or "TECH",
                   "diem": diem, "ly_do": ly, "cum": cum, "chinh": chinh, "da": _da_ke(cum, kho["chuyen"]) or {}})
    return sorted(ra, key=lambda t: -t["diem"])


def danh_dau(kho: dict, tin: dict, viec: str) -> None:
    """Ghi nhớ chuyện đã làm (`viec`: short | ban_tin | loi)."""
    c = _da_ke(tin["cum"], kho["chuyen"])
    if c is None:
        c = {"tieu_de": tin["tieu_de"], "tom_tat": (tin["chinh"].get("tom_tat") or "")[:300], "ngay": tin["ngay"], "url": []}
        kho["chuyen"].append(c)
    c["url"] = sorted(set(c["url"]) | {t["url"] for t in tin["cum"]})
    c[viec] = True


def doc_bai(cfg: dict, tin: dict) -> bool:
    """Lấy văn bản các bài của chuyện vào `tin["van_ban"]`. False nếu không đủ dữ kiện hoặc không còn đạt quy tắc nguồn."""
    if tin.get("van_ban"):
        return True
    bai = nguon.van_ban_cum(tin["cum"], tin["chinh"], cfg)
    hang = {t["nguon"] for t in tin["cum"] if t.get("nhom") == "hang"}
    if sum(len(b["chu"]) for b in bai) < cfg["tin"]["ky_tu_toi_thieu"] or not ({b["nguon"] for b in bai} & hang or len(bai) >= 2):
        log.info("Bỏ (không đọc đủ bài nguồn): %s", tin["tieu_de"][:80])
        return False
    tin["van_ban"] = kich_ban.ghep_nguon(bai)
    return True


# ---------------------------------------------------------------- Short
def _cho_phep(cfg: dict) -> tuple:
    return tuple(re.findall(r"\w+", cfg["tin"]["dong_ten"]))


def tao_short(cfg: dict, tin: dict, thu_muc: Path, tt, nhuong=None) -> dict | None:
    """Đọc nguồn -> viết (Ollama) -> kiểm định -> dựng một Short. None nếu bỏ tin."""
    thu_muc.mkdir(parents=True, exist_ok=True)
    if not doc_bai(cfg, tin):
        return None
    _, mo_dau = kich_ban.chon_mo_dau(tt, "mo_dau_short")
    with ollama.ollama(cfg):
        kb = kich_ban.viet_muc(cfg, tin, tin["van_ban"], int(cfg["short"].get("tu_muc_tieu", 125)), mo_dau, "short", _cho_phep(cfg))
    if not kb:
        return None
    if nhuong:
        nhuong()
    kq = dung_ban.lam_short(cfg, tin, kb, thu_muc, nhuong)
    kq["kb"], kq["tin"] = kb, tin
    return kq


def _ngay(cfg: dict, bay_gio: datetime | None = None) -> str:
    tz = ZoneInfo(cfg["lich"].get("mui_gio", "Asia/Ho_Chi_Minh"))
    return (bay_gio or datetime.now(tz)).astimezone(tz).strftime("%Y-%m-%d")


def so_short_hom_nay(cfg: dict, tt, bay_gio: datetime | None = None) -> int:
    td = tt.lay_tien_do("short_ngay")
    return td["tap"] if td["meta"].get("ngay") == _ngay(cfg, bay_gio) else 0


def _du_o_dia(cfg: dict) -> bool:
    gb = shutil.disk_usage(_ch.duong_du_lieu(cfg)).free / 2**30
    if gb < cfg["chung"]["dung_luong_toi_thieu_gb"]:
        log.warning("Ổ đĩa còn %.1f GB < %s GB: không tạo video mới", gb, cfg["chung"]["dung_luong_toi_thieu_gb"])
        return False
    return True


def khung_short(cfg: dict, tt, bay_gio: datetime | None = None) -> datetime | None:
    """Khung giờ Short kế tiếp còn trống nếu đã tới lúc làm (trước `short_truoc_gio` giờ); None nếu còn sớm.
    Làm sát giờ để tin còn mới; chừa 40 phút cho viết, dựng và tải lên."""
    ban = {_luc(h["gio_dang"]) for h in tt.hang_doi() if h["loai"] == "short" and h["gio_dang"] and h["trang_thai"] != "loi"}
    bay_gio = bay_gio or datetime.now(timezone.utc)
    gio = youtube.gio_dang_ke_tiep(cfg, cfg["youtube"]["gio_short"], bay_gio, cach_toi_thieu_phut=40, bo_qua=ban)
    return gio if gio and gio - bay_gio <= timedelta(hours=float(cfg["tin"]["short_truoc_gio"])) else None


def duoc_dang_ngay(cfg: dict, tt, bay_gio: datetime | None = None) -> bool:
    """Chế độ đăng ngay: chỉ trong giờ người xem thức (giờ New York) và cách Short trước tối thiểu `cach_short_phut`."""
    bay_gio = bay_gio or datetime.now(timezone.utc)
    c = cfg["tin"]
    gio_nguoi_xem = bay_gio.astimezone(ZoneInfo(cfg["youtube"]["mui_gio"])).hour
    if not int(c.get("dang_ngay_tu_gio", 7)) <= gio_nguoi_xem < int(c.get("dang_ngay_den_gio", 23)):
        return False
    cuoi = tt.lay_tien_do("short_cuoi")["meta"].get("luc")
    return not (cuoi and bay_gio - datetime.fromisoformat(cuoi) < timedelta(minutes=float(c.get("cach_short_phut", 60))))


def lam_short_nong(cfg: dict, tt, kho: dict, ung: list[dict], nhuong=None, bay_gio: datetime | None = None) -> int:
    """Làm Short cho chuyện đủ nóng chưa làm. Mỗi lượt săn tối đa 1 Short.
    `[tin] dang_ngay = true`: có tin là làm và đăng công khai ngay; false: hẹn vào khung `gio_short` kế tiếp."""
    if cfg["tin"].get("dang_ngay"):
        if not duoc_dang_ngay(cfg, tt, bay_gio):
            return 0
        gio = None
    else:
        gio = khung_short(cfg, tt, bay_gio)
        if gio is None:
            return 0
    for t in ung:
        n = so_short_hom_nay(cfg, tt, bay_gio)
        if t["diem"] < cfg["tin"]["diem_short"] or n >= cfg["tin"]["so_short_toi_da_ngay"] or not _du_o_dia(cfg):
            return 0
        if t["da"]:
            continue
        log.info("Làm Short (điểm %.1f, %s): %s", t["diem"], ", ".join(t["ly_do"]), t["tieu_de"][:80])
        thu_muc = _ch.duong_dau_ra(cfg) / "short" / datetime.now().strftime("%Y%m%d_%H%M%S")
        try:
            kq = tao_short(cfg, t, thu_muc, tt, nhuong)
        except Exception:  # noqa: BLE001
            log.exception("Làm Short lỗi: %s", t["tieu_de"][:60])
            kq = None
        if not kq:
            danh_dau(kho, t, "loi")
            shutil.rmtree(thu_muc, ignore_errors=True)
            ghi_kho(cfg, kho)
            continue
        tt.them_hang_doi(kq["video"], gio, tieu_de=kq["tieu_de"], mo_ta=kq["mo_ta"], the=kq["the"], thumbnail=kq["thumbnail"], loai="short",
                         meta={"url_tin": t["url"], "thoi_luong": round(kq["thoi_luong"], 1), "diem": t["diem"], "nguon": sorted({x["nguon"] for x in t["cum"]})})
        (thu_muc / "short.wav").unlink(missing_ok=True)
        danh_dau(kho, t, "short")
        tt.dat_tien_do("short_ngay", n + 1, {"ngay": _ngay(cfg, bay_gio)})
        tt.dat_tien_do("short_cuoi", n + 1, {"luc": (bay_gio or datetime.now(timezone.utc)).isoformat()})
        return 1
    return 0


def san_tin(cfg: dict) -> None:
    """Timer "san-tin" (giữ khoá ưu tiên nếu [lich] giu_khoa_uu_tien)."""
    tt, kho = trang_thai.mo(cfg), doc_kho(cfg)
    moi = cap_nhat_kho(cfg, kho)
    ghi_kho(cfg, kho)
    ung = ung_vien(cfg, kho)
    log.info("%d bài mới, %d chuyện đạt quy tắc nguồn", moi, len(ung))
    lam_short_nong(cfg, tt, kho, ung)
    ghi_kho(cfg, kho)


# ---------------------------------------------------------------- bản tổng hợp
def chon_ban_tin(cfg: dict, ung: list[dict]) -> list[dict]:
    """Ứng viên cho bản tổng hợp: chưa vào bản tin nào, điểm đủ, đa dạng hãng và mảng. Trả về dư vài tin để thay tin hỏng."""
    c = cfg["tin"]
    con = [t for t in ung if not t["da"].get("ban_tin") and t["diem"] >= c["diem_ban_tin"]]
    chon = loc_tin.chon_da_dang(con, c["ban_tin_so_tin"])
    return chon + [t for t in con if t not in chon][:4]


def so_tu_moi_tin(cfg: dict, n: int) -> int:
    """Ít tin thì mỗi tin sâu hơn, để bản tổng hợp vẫn đủ dài."""
    c = cfg["tin"]
    return int(max(c["tu_moi_tin"], min(c["tu_moi_tin_toi_da"], c["tu_moi_tin"] * c["ban_tin_so_tin"] / max(n, 1))))


def tao_ban_tin(cfg: dict, ung: list[dict], thu_muc: Path, tt, ngay: datetime, nhuong=None, tien_do=None) -> dict | None:
    """Viết từng tin cho tới đủ `ban_tin_so_tin`, viết mở/kết, dựng. None nếu còn dưới `ban_tin_toi_thieu` tin đạt."""
    thu_muc.mkdir(parents=True, exist_ok=True)
    c = cfg["tin"]
    doc_duoc = []
    for t in ung:
        if len(doc_duoc) >= c["ban_tin_so_tin"] + 2:
            break
        if doc_bai(cfg, t):
            doc_duoc.append(t)
    so_tu = so_tu_moi_tin(cfg, min(len(doc_duoc), c["ban_tin_so_tin"]))
    muc = []
    with ollama.ollama(cfg):
        for t in doc_duoc:
            if len(muc) >= c["ban_tin_so_tin"]:
                break
            if nhuong:
                nhuong()
            _, mo_dau = kich_ban.chon_mo_dau(tt, "mo_dau_ban_tin")           # mỗi tin một kiểu mở, không lặp khuôn trong cùng video
            kb = kich_ban.viet_muc(cfg, t, t["van_ban"], so_tu, mo_dau, "dai", _cho_phep(cfg))
            if kb:
                muc.append({"tin": t, "kb": kb})
        if len(muc) < c["ban_tin_toi_thieu"]:
            return None
        khung = None
        for _ in range(2):
            khung = kich_ban.viet_khung_ban_tin(cfg, [m["kb"]["title"] for m in muc], dung_ban.ngay_chu(ngay), kich_ban.MO_DAU[1])
            if khung:
                break
    khung = khung or kich_ban.khung_du_phong(cfg, dung_ban.ngay_chu(ngay), len(muc))
    muc.sort(key=lambda m: -m["tin"]["diem"])
    kq = dung_ban.lam_ban_tin(cfg, muc, khung, thu_muc, ngay, nhuong, tien_do)
    kq["muc"] = muc
    return kq


def dung_nen(cfg: dict) -> None:
    """Timer "dung-nen": bản tổng hợp hẹn đăng 08:15 giờ New York."""
    khoa.ha_uu_tien_tien_trinh()
    tt, kho = trang_thai.mo(cfg), doc_kho(cfg)
    cap_nhat_kho(cfg, kho)
    ghi_kho(cfg, kho)
    ung = chon_ban_tin(cfg, ung_vien(cfg, kho))
    if len(ung) < cfg["tin"]["ban_tin_toi_thieu"]:
        log.warning("Chỉ có %d tin đạt, không làm bản tổng hợp hôm nay", len(ung))
        return
    if not _du_o_dia(cfg):
        return
    thu_muc = _ch.duong_dau_ra(cfg) / "ban_tin" / _ngay(cfg).replace("-", "")
    kq = tao_ban_tin(cfg, ung, thu_muc, tt, datetime.now(ZoneInfo(MUI_GIO_MY)), nhuong=khoa.nhuong_uu_tien)
    if not kq:
        log.warning("Không đủ tin qua kiểm định cho bản tổng hợp hôm nay")
        return
    gio = youtube.gio_dang_ke_tiep(cfg)
    tt.them_hang_doi(kq["video"], gio, tieu_de=kq["tieu_de"], mo_ta=kq["mo_ta"], the=kq["the"], thumbnail=kq["thumbnail"], loai="ban_tin",
                     meta={"thoi_luong": round(kq["thoi_luong"], 1), "so_tin": len(kq["muc"]), "nguon": {m["tin"]["url"]: sorted({x["nguon"] for x in m["tin"]["cum"]}) for m in kq["muc"]}})
    kho = doc_kho(cfg)                       # lượt săn tin có thể đã ghi kho trong lúc dựng
    for m in kq["muc"]:
        danh_dau(kho, m["tin"], "ban_tin")
    ghi_kho(cfg, kho)
    (thu_muc / "ban_tin.wav").unlink(missing_ok=True)
    log.info("Đã xếp hàng bản tổng hợp %.1f phút, %d tin, hẹn %s", kq["thoi_luong"] / 60, len(kq["muc"]), gio)


# ---------------------------------------------------------------- làm thử
def lam_thu(cfg: dict, thu_muc: Path) -> Path | None:
    """Làm thử 1 Short từ tin lớn nhất 24 giờ qua, KHÔNG đăng và KHÔNG ghi là đã làm."""
    thu_muc, tt, kho = Path(thu_muc), trang_thai.mo(cfg), {"bai": [], "chuyen": []}
    cap_nhat_kho(cfg, kho)
    for t in ung_vien(cfg, kho)[:6]:
        kq = tao_short(cfg, t, thu_muc, tt)
        if kq:
            (thu_muc / "mo_ta.txt").write_text(f"{kq['tieu_de']}\n\n{kq['mo_ta']}\n\nTags: {', '.join(kq['the'])}\n", "utf-8")
            return kq["video"]
    return None
