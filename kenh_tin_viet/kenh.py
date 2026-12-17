"""Điều phối kênh Tin Việt: săn tin (Short), dựng bản tin dài, làm thử.

Luồng:
- san_tin (mỗi 30 phút 06:00-23:00, giữ khoá ưu tiên): đọc feed -> lọc -> gom cụm -> quy tắc nguồn -> chống trùng ->
  nạp kho ứng viên; tin nóng thì viết kịch bản (Ollama + kiểm định) và dựng Short (tối đa 4/ngày). Tin xuất hiện trong
  đêm (23:00-06:00) được gom ở lần chạy đầu tiên lúc 06:00 và hẹn đăng 06:30.
- dung_nen (17:15): chọn 3-5 tin trong 24 giờ qua từ kho, dựng bản tin ngang có chương, hẹn đăng 19:00; < 3 tin thì bỏ.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

from kenh_chung import cau_hinh, khoa, nguon_media, ollama, thumbnail, trang_thai, youtube

from . import dung, do_hoa, kich_ban, loc_tin, mo_ta, nguon
from .loc_tin import bo_dau

log = logging.getLogger("kenh_tin_viet")
TZ = ZoneInfo("Asia/Ho_Chi_Minh")


# ------------------------------------------------------------------ tiện ích
def bay_gio(cfg: dict | None = None) -> datetime:
    return datetime.now(TZ)


def _slug(s: str, n: int = 40) -> str:
    return re.sub(r"[^a-z0-9]+", "-", bo_dau(s)).strip("-")[:n] or "tin"


def _dt(iso: str) -> datetime:
    return datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _hm(s: str) -> tuple[int, int]:
    h, m = s.split(":")
    return int(h), int(m)


def _kho_path(cfg: dict) -> Path:
    return cau_hinh.duong_du_lieu(cfg) / "ung_vien.json"


def doc_kho(cfg: dict) -> dict:
    p = _kho_path(cfg)
    return json.loads(p.read_text("utf-8")) if p.exists() else {}


def ghi_kho(cfg: dict, kho: dict, bay: datetime | None = None) -> None:
    bay = (bay or datetime.now(timezone.utc)).astimezone(timezone.utc)
    han = bay - timedelta(hours=36)
    kho = {k: v for k, v in kho.items() if _dt(v["chinh"]["ngay"]) >= han}
    _kho_path(cfg).write_text(json.dumps(kho, ensure_ascii=False, indent=1), "utf-8")


def luu_nguon_noi_bo(cfg: dict, tin: dict) -> Path:
    """Lưu URL nguồn, tên báo và kịch bản của tin vào du_lieu/<ma>/nguon_noi_bo/ (không đưa lên hình)."""
    d = nguon_media.thu_muc_nguon_noi_bo(cfg)
    p = d / f"tin_{_slug(tin['id'], 60)}.json"
    p.write_text(json.dumps({"id": tin["id"], "tieu_de": tin["tieu_de"], "chinh": tin["chinh"]["url"],
                             "cum": [{"nguon": t["nguon"], "loai": t["loai"], "url": t["url"], "ngay": t["ngay"],
                                      "tieu_de": t["tieu_de"]} for t in tin["chinh_cum"]],
                             "cau": tin["cau"], "mo hinh": cfg["ollama"]["model"]}, ensure_ascii=False, indent=1), "utf-8")
    return p


_DUOI_YEU = {"của", "vừa", "được", "về", "trong", "và", "với", "để", "cho", "tại", "từ", "là", "có", "đã", "sẽ", "các", "những",
             "tháng", "năm", "ngày", "số", "thông", "đối", "hoàn", "lên", "tăng", "giảm", "gần", "hơn", "khoảng", "làm", "tự", "ngay", "ở"}


def rut_gon(tieu_de: str, toi_da: int) -> str:
    """Cắt ở ranh giới từ, bỏ từ yếu ở đuôi; không để cụt giữa chữ."""
    t = re.sub(r"\s+", " ", tieu_de).strip()
    if len(t) <= toi_da:
        return t
    tu = t[:toi_da + 1].split(" ")[:-1]
    while len(tu) > 2 and tu[-1].lower().strip(",;:") in _DUOI_YEU:
        tu.pop()
    return " ".join(tu).rstrip(",;:")


def tieu_de_ban_tin(bay: datetime, kb_ds: list[dict]) -> str:
    """Tiêu đề bản tin dài: 'Bản tin tối 11/12: <tin nổi bật nhất> và N tin khác' (<= 95 ký tự, không cụt chữ)."""
    dau = f"Bản tin tối {bay.day}/{bay.month}: "
    duoi = f" và {len(kb_ds) - 1} tin khác" if len(kb_ds) > 1 else ""
    td = kb_ds[0]["tieu_de"]
    if len(dau) + len(td) + len(duoi) > 95:
        duoi = ""        # ưu tiên nguyên tiêu đề tin nổi bật hơn là cụm "và N tin khác"
    return dau + rut_gon(td, 95 - len(dau) - len(duoi)) + duoi


# ------------------------------------------------------------------ kịch bản
def viet_tin(cfg: dict, uv: dict, kieu: str, sinh=None, nam: int | None = None) -> dict | None:
    """Tải bài nguồn, viết + kiểm định kịch bản. None nếu bỏ tin (bài lỗi hoặc kịch bản sai quá số lần)."""
    chinh = uv["chinh"]
    try:
        van_ban = nguon.noi_dung_bai(chinh["url"], cfg)
    except Exception as e:  # noqa: BLE001
        log.warning("Không tải được bài %s: %s", chinh["url"], e)
        return None
    if len(van_ban) < 700:     # ngắn hơn thì không đủ dữ kiện cho 110 từ, mô hình dễ bịa
        log.info("Bài quá ngắn (%d ký tự), bỏ: %s", len(van_ban), chinh["tieu_de"])
        return None
    try:
        kb = kich_ban.viet(cfg, chinh, van_ban, kieu, nam or bay_gio(cfg).year, sinh=sinh)
    except kich_ban.KhongViet as e:
        log.warning("Bỏ tin '%s' sau %d lần viết: %s", chinh["tieu_de"], 1 + cfg["kich_ban"]["so_lan_viet_lai"], e)
        return None
    ngan = rut_gon(kb["tieu_de"], 88)
    return {"id": uv["id"], "chinh": chinh, "chinh_cum": uv["cum"], "tieu_de": kb["tieu_de"],
            "tieu_de_ngan": ngan[:70], "cau": kb["cau"], "so_lan_viet": kb["so_lan"], "diem": uv["diem"]}


# ------------------------------------------------------------------ Short
def lam_short(cfg: dict, tin: dict, thu_muc: Path, gio_dang: datetime | None, nhuong=None, bay: datetime | None = None) -> dict:
    """Dựng Short + thumbnail + ghi hàng đợi. Trả về {"video","thumbnail","hang_doi_id","thoi_luong"}."""
    thu_muc.mkdir(parents=True, exist_ok=True)
    kq = dung.dung_short(cfg, tin, thu_muc, thu_muc / "short.mp4", nhuong=nhuong)
    tin = dict(tin, cau=kq["cau"])
    tn = tao_thumbnail(cfg, tin["tieu_de"], tin["id"], thu_muc / "thumbnail.jpg", thu_muc / "hinh")
    tt = trang_thai.mo(cfg)
    luu_nguon_noi_bo(cfg, tin)
    tieu_de = mo_ta.tieu_de_yt(tin["tieu_de"], True)
    hid = tt.them_hang_doi(kq["video"], gio_dang, tieu_de=tieu_de, mo_ta=mo_ta.mo_ta_short(cfg, tin),
                           the=mo_ta.the_yt(cfg, tin["tieu_de"]), thumbnail=tn, loai="short",
                           meta={"id": tin["id"], "diem": tin["diem"], "thoi_luong": kq["thoi_luong"],
                                 "ngay_vn": (bay or bay_gio(cfg)).strftime("%Y-%m-%d")})
    for t in tin["chinh_cum"]:
        tt.ghi_tin(t["url"], t["tieu_de"], "short")
    return {"video": kq["video"], "thumbnail": tn, "hang_doi_id": hid, "thoi_luong": kq["thoi_luong"], "tin": tin,
            "mo_ta": mo_ta.mo_ta_short(cfg, tin)}


def chu_thumbnail(tieu_de: str) -> str:
    """Chữ thumbnail cho Short: cụm đầu tiêu đề, cắt ở ranh giới từ (<= 28 ký tự, <= 5 từ)."""
    return " ".join(rut_gon(re.split(r"[:;]", tieu_de)[0], 28).split()[:5])


_SO_TIEU_DE = re.compile(r"\d[\d.,]*\d?\s*(?:%|(?:nghìn |triệu |tỷ )?(?:đồng|usd|người|căn|hộ|nước|dự án|km|tấn|ha)?)", re.I)


def chu_do_hoa(tieu_de: str) -> tuple[str, str]:
    """(chữ lớn, dòng phụ): con số kèm đơn vị trong tiêu đề làm chữ lớn, phần trước số làm dòng phụ; không có số thì cụm đầu."""
    m = _SO_TIEU_DE.search(tieu_de)
    if m and len(m.group(0).strip()) >= 2 and not re.fullmatch(r"(19|20)\d\d", m.group(0).strip()):
        dau = re.sub(r"\s+(tới|đến|gần|hơn|khoảng|đạt|vào|là|chi)$", "", tieu_de[:m.start()].strip())
        return m.group(0).strip(), rut_gon(dau, 24)
    return rut_gon(re.split(r"[:;]", tieu_de)[0], 40), ""


def tao_thumbnail(cfg: dict, tieu_de: str, seed: str, out: Path, thu_muc_hinh: Path, anh_nen: Path | None = None,
                  chu: str | None = None) -> Path:
    if anh_nen is None and cfg.get("phong_cach", {}).get("do_hoa_dong", True):
        from kenh_chung import bien_tap
        lon, phu = (chu, "") if chu is not None else chu_do_hoa(tieu_de)
        return thumbnail.tao_do_hoa(lon, bien_tap.chon_hinh(tieu_de) if tieu_de else "lich", out, cfg, phu=phu)
    thu_muc_hinh.mkdir(parents=True, exist_ok=True)
    if anh_nen is None:
        font = cau_hinh.duong_font(cfg)
        anh_nen = do_hoa.the_chuong("", "", 1280, 720, font, dung.mau_do_hoa(cfg), thu_muc_hinh / "nen_thumb.jpg")
    chu = chu_thumbnail(tieu_de) if chu is None else chu
    return thumbnail.tao(anh_nen, chu, out, cfg, so_tu_nhan=2 if len(chu.split()) > 2 else 1)


# ------------------------------------------------------------------ săn tin
def so_hom_nay(cfg: dict, bay: datetime, loai: str) -> int:
    """Số video `loai` đã xếp hàng trong ngày VN của `bay` (đếm theo meta.ngay_vn)."""
    ngay = bay.strftime("%Y-%m-%d")
    return sum(1 for h in trang_thai.mo(cfg).hang_doi() if h["loai"] == loai and h["meta"].get("ngay_vn") == ngay)


def chon_cho_short(cfg: dict, uvs: list[dict], bay: datetime, kho: dict) -> tuple[list[dict], datetime | None]:
    """Chọn ứng viên làm Short lần này. Trả về (ds, gio_dang). Tin đêm gom ở lần chạy 06:00 -> hẹn 06:30."""
    t = cfg["tin"]
    con = t["short_toi_da_moi_ngay"] - so_hom_nay(cfg, bay, "short")
    if con <= 0:
        return [], None
    gom_h, gom_m = _hm(t["gio_gom_dem"])
    moc_gom = bay.replace(hour=gom_h, minute=gom_m, second=0, microsecond=0)
    dau_ngay_tin = bay.replace(hour=6, minute=0, second=0, microsecond=0)
    lan_gom = bay < moc_gom
    ds = []
    for u in uvs:
        if kho.get(u["id"], {}).get("short"):
            continue
        if u["diem"] < t["diem_short_toi_thieu"]:
            continue
        ngay_tin = _dt(u["chinh"]["ngay"]).astimezone(TZ)
        if lan_gom:  # lần 06:00: chỉ tin đêm qua (từ 23:00) đến nay
            if ngay_tin < bay.replace(hour=23, minute=0, second=0, microsecond=0) - timedelta(days=1):
                continue
        elif ngay_tin < dau_ngay_tin:  # tin trước 06:00 đã thuộc lượt gom đêm
            continue
        ds.append(u)
    ds.sort(key=lambda x: -x["diem"])
    return ds[:min(con, t.get("short_moi_lan", 2) if not lan_gom else con)], (moc_gom if lan_gom else None)


def san_tin(cfg: dict, bay: datetime | None = None, sinh=None) -> dict:
    """Một lượt săn tin. Trả về thống kê (dùng cho test/nhật ký)."""
    bay = (bay or bay_gio(cfg)).astimezone(TZ)
    tk = {"tin": 0, "ung_vien": 0, "short": [], "bo": []}
    if bay.hour == 23 and bay.minute >= 30:
        log.info("Ngoài khung săn tin 06:00-23:00")
        return tk
    tt = trang_thai.mo(cfg)
    tin, bao_cao = nguon.doc_tat_ca(cfg, cfg["tin"]["gio_toi_da"], bay.astimezone(timezone.utc))
    tk["tin"] = len(tin)
    log.info("Đọc %d tin; feed: %s", len(tin), json.dumps(bao_cao, ensure_ascii=False)[:400])

    def da_dung(tieu_de, url):
        return tt.da_dung_url(url) or tt.da_dung_gan_giong(tieu_de, 0.8, 60)

    uvs = loc_tin.chon_ung_vien(tin, bay.astimezone(timezone.utc), da_dung)
    tk["ung_vien"] = len(uvs)
    kho = doc_kho(cfg)
    for u in uvs:  # nạp kho cho bản tin dài (kể cả tin chưa nóng đủ làm Short)
        cu = kho.get(u["id"], {})
        kho[u["id"]] = {"id": u["id"], "chinh": u["chinh"], "cum": list(u["cum"]),
                        "diem": u["diem"], "short": cu.get("short", False), "ban_tin": cu.get("ban_tin", False),
                        **{k: cu[k] for k in ("kb_short", "dung_hong") if k in cu}}
    ghi_kho(cfg, kho, bay)
    chon, gio_dang = chon_cho_short(cfg, uvs, bay, kho)
    for u in chon:
        tin_kb = kho[u["id"]].get("kb_short")     # đã viết ở lượt trước nhưng dựng hỏng: không viết lại
        try:
            if not tin_kb:
                with ollama.ollama(cfg):
                    tin_kb = viet_tin(cfg, u, "short", sinh=sinh, nam=bay.year)
        except (requests.RequestException, RuntimeError) as e:
            log.error("Ollama hỏng, để tin lại cho lượt sau: %s", e)
            break
        if not tin_kb:
            kho[u["id"]]["short"] = True  # đã thử và bỏ: không thử lại
            tk["bo"].append(u["chinh"]["tieu_de"])
            ghi_kho(cfg, kho, bay)
            continue
        thu = cau_hinh.duong_dau_ra(cfg) / "short" / f"{bay:%Y%m%d_%H%M}_{_slug(tin_kb['tieu_de'])}"
        kho[u["id"]]["kb_short"] = tin_kb
        ghi_kho(cfg, kho, bay)
        try:
            kq = lam_short(cfg, tin_kb, thu, gio_dang, bay=bay)
        except Exception:  # noqa: BLE001
            hong = kho[u["id"]]["dung_hong"] = kho[u["id"]].get("dung_hong", 0) + 1
            kho[u["id"]]["short"] = hong >= 3     # thử tối đa 3 lượt rồi bỏ
            log.exception("Dựng Short hỏng (lần %d): %s", hong, tin_kb["tieu_de"])
            ghi_kho(cfg, kho, bay)
            continue
        kho[u["id"]]["short"] = True
        kho[u["id"]].pop("kb_short", None)
        tk["short"].append(str(kq["video"]))
        ghi_kho(cfg, kho, bay)
    return tk


# ------------------------------------------------------------------ bản tin dài
def _khac_nhau(ds: list[dict]) -> list[dict]:
    """Bỏ tin quá giống nhau (cùng sự việc ở hai cụm)."""
    kq = []
    for u in ds:
        if all(loc_tin.giong_nhau(u["chinh"], x["chinh"]) < 0.5 for x in kq):
            kq.append(u)
    return kq


def chon_cho_ban_tin(cfg: dict, kho: dict, bay: datetime) -> list[dict]:
    t = cfg["tin"]
    han = bay.astimezone(timezone.utc) - timedelta(hours=t["gio_toi_da"])
    ds = [v for v in kho.values() if not v["ban_tin"] and _dt(v["chinh"]["ngay"]) >= han]
    ds.sort(key=lambda v: -v["diem"])
    return _khac_nhau(ds)


def dung_nen(cfg: dict, bay: datetime | None = None, sinh=None, nhuong=khoa.nhuong_uu_tien) -> dict | None:
    """Dựng bản tin dài (17:15 -> 18:30), hẹn đăng 19:00. Ít hơn `tin_dai_toi_thieu` tin thì không làm."""
    bay = (bay or bay_gio(cfg)).astimezone(TZ)
    t = cfg["tin"]
    tt = trang_thai.mo(cfg)
    if so_hom_nay(cfg, bay, "ban_tin_dai"):
        log.info("Hôm nay đã có bản tin dài")
        return None
    kho = doc_kho(cfg)
    ung = chon_cho_ban_tin(cfg, kho, bay)
    if len(ung) < t["tin_dai_toi_thieu"]:
        log.info("Chỉ có %d tin (< %d), không làm bản tin dài", len(ung), t["tin_dai_toi_thieu"])
        return None
    h, m = _hm(t["han_chot_viet"])
    han_chot = bay.replace(hour=h, minute=m, second=0, microsecond=0)  # sau mốc này chỉ dựng với tin đã viết
    kb_ds = []
    for u in ung:
        if len(kb_ds) >= t["tin_dai_toi_da"]:
            break
        nhuong()
        if bay_gio(cfg) > han_chot and len(kb_ds) >= t["tin_dai_toi_thieu"]:
            log.warning("Quá %s, dừng viết thêm tin, dựng với số tin đã có", t["han_chot_viet"])
            break
        with ollama.ollama(cfg):
            tin_kb = viet_tin(cfg, u, "dai", sinh=sinh, nam=bay.year)
        if tin_kb:
            kb_ds.append(tin_kb)
    if len(kb_ds) < t["tin_dai_toi_thieu"]:
        log.info("Chỉ viết được %d tin đạt kiểm định, không làm bản tin dài", len(kb_ds))
        return None
    thu = cau_hinh.duong_dau_ra(cfg) / "ban_tin" / f"{bay:%Y%m%d}"
    thu.mkdir(parents=True, exist_ok=True)
    ngay_chu = f"ngày {bay.day} tháng {bay.month} năm {bay.year}"
    kq = dung.dung_ban_tin(cfg, kb_ds, thu, thu / "ban_tin_dai.mp4", nhuong=nhuong, ngay_chu=ngay_chu)
    tn = tao_thumbnail(cfg, "", "ban_tin", thu / "thumbnail.jpg", thu / "hinh", chu=f"Bản tin {bay.day}/{bay.month}")
    md = mo_ta.mo_ta_ban_tin(cfg, kb_ds, kq["moc_chuong"], f"{bay.day}/{bay.month}/{bay.year}")
    gio = youtube.gio_dang_ke_tiep(cfg, bay_gio=bay)
    for tin in kb_ds:
        luu_nguon_noi_bo(cfg, tin)
        kho[tin["id"]]["ban_tin"] = True
        for x in tin["chinh_cum"]:
            tt.ghi_tin(x["url"], x["tieu_de"], "ban_tin")
    ghi_kho(cfg, kho, bay)
    hid = tt.them_hang_doi(kq["video"], gio, tieu_de=tieu_de_ban_tin(bay, kb_ds), mo_ta=md, the=cfg["youtube"].get("the_mac_dinh", []), thumbnail=tn,
        loai="ban_tin_dai", meta={"so_tin": len(kb_ds), "thoi_luong": kq["thoi_luong"], "ngay_vn": bay.strftime("%Y-%m-%d")})
    return {"video": kq["video"], "hang_doi_id": hid, "thoi_luong": kq["thoi_luong"], "so_tin": len(kb_ds)}


# ------------------------------------------------------------------ làm thử
def lam_thu(cfg: dict, thu_muc: Path) -> Path | None:
    """Làm thử 1 Short từ tin thật hiện có, KHÔNG đăng, không ghi hàng đợi/SQLite."""
    thu_muc = Path(thu_muc)
    bay = bay_gio(cfg)
    tin, _ = nguon.doc_tat_ca(cfg, 24)
    uvs = loc_tin.chon_ung_vien(tin)
    with ollama.ollama(cfg):
        for u in uvs[:6]:
            tin_kb = viet_tin(cfg, u, "short", nam=bay.year)
            if tin_kb:
                kq = dung.dung_short(cfg, tin_kb, thu_muc, thu_muc / "thu_short.mp4")
                return kq["video"]
    return None
