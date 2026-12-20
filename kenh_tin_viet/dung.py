"""Dựng Short và bản tin dài: kế hoạch cảnh (thẻ chữ/số liệu/bản đồ/ảnh Commons PD), giọng đọc, ghép video."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from pathlib import Path

from kenh_chung import bien_tap, cau_hinh, dung_video, giong_doc, nguon_media

from . import ban_do, do_hoa, phat_am
from .loc_tin import bo_dau

log = logging.getLogger("kenh_tin_viet.dung")

CO_HINH = {"short": (1040, 840), "dai": (1920, 1080)}  # khớp khung media của kenh_chung.dung_video.KHO


def mau_do_hoa(cfg: dict) -> dict:
    m = cfg["mau"]
    nen = list(m["the_nen"])
    return {"nen": nen, "nen2": [min(255, int(c * 1.9) + 6) for c in nen], "nhan": list(m["nhan"]),
            "vn": [34, 58, 104]}


def _dt_vn(iso: str):
    from datetime import datetime, timedelta, timezone
    return datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).astimezone(timezone(timedelta(hours=7)))


def _hat(s: str) -> int:
    return int(hashlib.md5(s.encode()).hexdigest()[:8], 16)


def chia_deu(n: int, k: int) -> list[int]:
    """Chia n câu thành k nhóm liên tiếp, mỗi nhóm >= 1 (k <= n)."""
    k = max(1, min(k, n))
    c, du = divmod(n, k)
    return [c + (1 if i < du else 0) for i in range(k)]


_TU_CHUNG = {"viet", "nam", "vietnam", "cropped", "crop", "view", "panorama", "city", "province", "tinh", "thanh", "pho", "jpg", "jpeg",
             "png", "tif", "tiff", "edit", "edited", "hdr", "of", "in", "at", "the", "and", "a", "from"}


def dung_dia_danh(tieu_de_file: str, ten: str) -> bool:
    """Tên file Commons phải nêu đúng địa danh và KHÔNG nêu thêm địa điểm/công trình khác (chỉ cho phép từ chung chung, số):
    tránh dùng ảnh của nơi khác (hoặc một điểm cụ thể không chắc thuộc nội dung tin) làm minh hoạ cho địa phương."""
    t = " " + re.sub(r"[_\-.,()]+", " ", bo_dau(tieu_de_file)) + " "
    k = " " + bo_dau(ten) + " "
    if k not in t:
        return False
    con_lai = re.sub(r"\d+", " ", t.replace(k, " ", 1)).split()
    return all(w in _TU_CHUNG for w in con_lai)


def anh_dia_danh(cfg: dict, ten: str, thu_muc: Path) -> Path | None:
    """Ảnh Commons PD/CC0 ĐÚNG địa danh (tên địa danh có trong tên file hoặc mô tả). Không có thì None."""
    try:
        kq = nguon_media.tim_wikimedia(f"{ten} Việt Nam", 10, cfg)
    except Exception as e:  # noqa: BLE001
        log.info("Không tìm được ảnh Commons cho %s: %s", ten, e)
        return None
    for k in kq:
        if dung_dia_danh(k.get("tieu_de", ""), ten) and k.get("rong", 0) >= 1200:
            try:
                p = nguon_media.tai(k, thu_muc, cfg)
            except Exception as e:  # noqa: BLE001
                log.info("Tải ảnh lỗi: %s", e)
                continue
            if p:
                return p
    return None


def ke_hoach(tin: dict, khung: str, thu_muc: Path, cfg: dict, dung_commons: bool = True, chuong: bool = False) -> list[dict]:
    """Danh sách thẻ hình cho một tin: [{"kieu","anh"}]. Mở đầu thay đổi theo từng tin (băm id)."""
    rong, cao = CO_HINH[khung]
    font = cau_hinh.duong_font(cfg)
    mau = mau_do_hoa(cfg)
    thu_muc.mkdir(parents=True, exist_ok=True)
    cau = tin["cau"]
    muc = do_hoa.chuyen_muc(tin["tieu_de"], " ".join(cau))
    h = _hat(tin["id"])
    dd = ban_do.tim_dia_danh(" ".join(cau), uu_tien=tin["tieu_de"] + " " + tin["chinh"]["tieu_de"])
    so = do_hoa.tim_so_lieu(cau)
    the = {}
    if khung == "short":  # Short đã có tiêu đề cố định phía trên, thẻ mở đầu là chuyên mục + ngày đưa tin
        ngay = _dt_vn(tin["chinh"]["ngay"])
        the["tieu_de"] = do_hoa.the_chuyen_muc(muc, f"Tin ngày {ngay.day}/{ngay.month}/{ngay.year}", rong, cao, font, mau,
                                               thu_muc / "tieu_de.jpg", tin["id"])
    else:
        the["tieu_de"] = do_hoa.the_tieu_de(muc, tin["tieu_de"], rong, cao, font, mau, thu_muc / "tieu_de.jpg", tin["id"])
    if dd:
        the["ban_do"] = do_hoa.ban_do_dia_phuong(dd[0], dd[1], rong, cao, font, mau, thu_muc / "ban_do.jpg")
    if so:
        the["so_lieu"] = do_hoa.the_so_lieu(so[0], so[1], rong, cao, font, mau, thu_muc / "so_lieu.jpg", tin["id"] + "s")
    ngan = [c.rstrip(".") for c in cau[2:] if 25 <= len(c) <= 80]
    if len(ngan) >= 2:
        the["y_chinh"] = do_hoa.the_y_chinh(muc, ngan[:3], rong, cao, font, mau, thu_muc / "y_chinh.jpg", tin["id"] + "y")
    if dd and dung_commons and cfg.get("tin", {}).get("anh_commons", True):
        p = anh_dia_danh(cfg, dd[0], thu_muc / "commons")
        if p:
            the["anh_dia_danh"] = p
    # thứ tự: mở đầu đổi theo tin. Cảnh đầu của chương (có biển tên chương ở giữa màn) dùng nền ít chữ, tránh đè chữ lên chữ.
    if chuong:
        the["nen_chuong"] = do_hoa.the_nen_chuong(muc, rong, cao, font, mau, thu_muc / "nen_chuong.jpg", tin["id"] + "c")
        dau = "nen_chuong"
        phu = [k for k in ("tieu_de", "ban_do", "anh_dia_danh", "so_lieu", "y_chinh") if k in the]
        phu = phu[h % len(phu):] + phu[:h % len(phu)]
        thu_tu = [dau] + phu
    else:
        mo = [k for k in (("tieu_de", "so_lieu", "ban_do")) if k in the]
        dau = mo[h % len(mo)]
        thu_tu = [dau] + [k for k in ("ban_do", "anh_dia_danh", "so_lieu", "y_chinh") if k in the and k != dau]
    toi_da = 4 if khung == "short" else 5
    thu_tu = thu_tu[:toi_da]
    while len(thu_tu) < 3:
        thu_tu.append("tieu_de2")
    if "tieu_de2" in thu_tu:
        the["tieu_de2"] = (do_hoa.the_chuyen_muc(muc, "Tin nhanh", rong, cao, font, mau, thu_muc / "tieu_de2.jpg", tin["id"] + "z")
                           if khung == "short" else
                           do_hoa.the_tieu_de(muc, tin["tieu_de"], rong, cao, font, mau, thu_muc / "tieu_de2.jpg", tin["id"] + "z"))
    return [{"kieu": k, "anh": the[k]} for k in thu_tu]


def _dong(cfg: dict) -> bool:
    return bool(cfg.get("phong_cach", {}).get("do_hoa_dong", True))


def canh_dong(tin: dict, khung: str, thu_muc: Path, cfg: dict, nhan: str | None = None) -> list[dict]:
    """Mỗi câu một cảnh động khớp nội dung: số liệu của chính câu đó, địa phương nêu trong câu, hoặc câu lớn kèm hình vẽ nét."""
    thu_muc.mkdir(parents=True, exist_ok=True)
    muc = do_hoa.chuyen_muc(tin["tieu_de"], " ".join(tin["cau"]))
    b = dung_video.KHO[khung]
    nho: dict = {}

    # tin đã nêu địa phương ở tiêu đề thì bản đồ chỉ được chỉ địa phương đó (tránh chỉ nhầm sang nơi khác được nhắc thoáng qua)
    chinh_dia = ban_do.tim_chat(tin["tieu_de"])

    def so(c):
        r = do_hoa.tim_so_lieu([c])
        return do_hoa.nhan_gon(c, *r) if r else None

    def ban(c):
        ten = ban_do.tim_chat(c)
        if not ten or ten not in ban_do.DIA_DANH or (chinh_dia and ten != chinh_dia):
            return None
        if "px" not in nho:
            m = mau_do_hoa(cfg)
            nho["anh"], nho["px"] = ban_do.ve_nen(b["W"], b["H"], cau_hinh.duong_font(cfg),
                                                  {"nen": m["nen"], "vien": m["nhan"], "vn": m["vn"]}, thu_muc.parent / f"ban_do_{khung}.png")
        return {"anh": str(nho["anh"]), "diem": list(nho["px"](*ban_do.DIA_DANH[ten])), "ten": ten}
    return bien_tap.ke_hoach(tin["cau"], tin["tieu_de"], nhan or muc, tim_so=so, tim_ban_do=ban)


def canh_tu_tin(tin: dict, khung: str, thu_muc: Path, cfg: dict, tieu_de_chuong: str | None = None) -> list[dict]:
    """Các cảnh dựng cho một tin; cảnh đầu có `tieu_de_chuong` (bản dài)."""
    if _dong(cfg):
        so_tin = re.match(r"Tin \d+", tieu_de_chuong or "")
        muc = do_hoa.chuyen_muc(tin["tieu_de"], " ".join(tin["cau"]))
        canh = canh_dong(tin, khung, thu_muc, cfg, f"{so_tin.group(0).upper()} · {muc}" if so_tin else None)
        if tieu_de_chuong:
            canh[0]["tieu_de_chuong"] = tieu_de_chuong
        return canh
    kh = ke_hoach(tin, khung, thu_muc, cfg, chuong=bool(tieu_de_chuong))
    nhom = chia_deu(len(tin["cau"]), len(kh))
    canh, i = [], 0
    for k, n in zip(kh, nhom):
        c = {"media": str(k["anh"]), "cau": tin["cau"][i:i + n], "kieu": k["kieu"]}
        i += n
        canh.append(c)
    if tieu_de_chuong:
        canh[0]["tieu_de_chuong"] = tieu_de_chuong
    return canh


def doc_giong(cfg: dict, cau: list[str], out_wav: Path, toc_do: float | None = None) -> list[dict]:
    """Đọc giọng Minh Đức. Cùng lời đọc + cùng thiết lập thì dùng lại file wav đã có (không đọc lại)."""
    g = cfg["giong"]
    bang = phat_am.bang(cfg)
    khoa = hashlib.sha1(json.dumps([cau, g.get("voice"), toc_do or g.get("toc_do", 1.0), g.get("khoang_lang_giay", 0.3), bang],
                                   ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    out_wav = Path(out_wav)
    dau_van, js = out_wav.with_suffix(".key"), Path(str(out_wav) + ".json")
    if out_wav.exists() and js.exists() and dau_van.exists() and dau_van.read_text() == khoa and not os.environ.get("KENH_KHONG_CACHE_GIONG"):
        return [{"text": x["text"], "start": x["start"], "end": x["end"]} for x in json.loads(js.read_text("utf-8"))["sentences"]]
    tg = giong_doc.doc(cau, "vi", g.get("voice") or None, out_wav, toc_do=toc_do or g.get("toc_do", 1.0),
                       khoang_lang=g.get("khoang_lang_giay", 0.3), phat_am=bang)
    dau_van.write_text(khoa)
    return tg


def doc_vua_do_dai(cfg: dict, cau: list[str], out_wav: Path, toi_da_giay: float, toi_thieu_giay: float = 0.0,
                   giu_cuoi: int = 0) -> tuple[list[str], list[dict]]:
    """Đọc giọng; nếu dài hơn `toi_da_giay` thì bỏ câu ở cuối (giữ `giu_cuoi` câu chót) và đọc lại. Trả về (câu còn lại, thời gian)."""
    cau = list(cau)
    for _ in range(6):
        tg = doc_giong(cfg, cau, out_wav)
        if toi_thieu_giay and tg[-1]["end"] < toi_thieu_giay:   # hơi ngắn: đọc thong thả hơn một chút (chậm nhất 92%)
            goc = float(cfg["giong"].get("toc_do", 1.0))
            return cau, doc_giong(cfg, cau, out_wav, toc_do=max(0.92 * goc, goc * tg[-1]["end"] / (toi_thieu_giay + 0.6)))
        if tg[-1]["end"] <= toi_da_giay or len(cau) <= 5:
            return cau, tg
        cat = len(cau) - 1 - giu_cuoi
        if cat <= 2:
            return cau, tg
        log.info("Lời đọc %.1fs > %.0fs, bỏ câu '%s'", tg[-1]["end"], toi_da_giay, cau[cat][:40])
        del cau[cat]
    return cau, tg


def dung_short(cfg: dict, tin: dict, thu_muc: Path, out_mp4: Path, nhuong=None) -> dict:
    """Short dọc 45-60s từ một tin đã có kịch bản. `tin`: {"id","chinh","tieu_de","cau"}."""
    t = cfg["tin"]
    canh = canh_tu_tin(tin, "short", thu_muc / "hinh", cfg)
    cau_goc = [c for cn in canh for c in cn["cau"]]
    cau, tg = doc_vua_do_dai(cfg, cau_goc, thu_muc / "giong.wav", t["short_giay_toi_da"] - 1.5, t["short_giay_toi_thieu"],
                             giu_cuoi=1)
    if len(cau) != len(cau_goc):  # đã bỏ câu: dựng lại kế hoạch cảnh theo số câu còn lại
        tin = dict(tin, cau=cau)
        canh = canh_tu_tin(tin, "short", thu_muc / "hinh", cfg)
    dung_video.dung(canh, thu_muc / "giong.wav", tg, out_mp4, khung="short", cfg=cfg, tieu_de=tin["tieu_de"], nhuong=nhuong)
    return {"video": out_mp4, "thoi_luong": tg[-1]["end"], "thoi_gian": tg, "cau": cau}


def dung_ban_tin(cfg: dict, tin_ds: list[dict], thu_muc: Path, out_mp4: Path, nhuong=None, ngay_chu: str = "") -> dict:
    """Bản tin dài 1920x1080 có chương: mở đầu + mỗi tin một chương + kết. Trả về cả mốc chương (giây)."""
    font = cau_hinh.duong_font(cfg)
    mau = mau_do_hoa(cfg)
    rong, cao = CO_HINH["dai"]
    ten_kenh = cfg["kenh"]["ten"]
    n = len(tin_ds)
    so_chu = {1: "một", 2: "hai", 3: "ba", 4: "bốn", 5: "năm", 6: "sáu"}
    mo = [f"Xin chào quý vị và các bạn, đây là bản tin tổng hợp tối {ngay_chu} của kênh {ten_kenh}.".replace("  ", " "),
          f"Sau đây là {so_chu.get(n, str(n))} tin đáng chú ý trong ngày."]
    ket = ["Trên đây là các tin đáng chú ý trong ngày.", "Cảm ơn quý vị đã theo dõi, hẹn gặp lại trong bản tin sau."]
    canh = [{"media": str(do_hoa.the_chuong("BẢN TIN TỐI", ngay_chu.upper() or ten_kenh.upper(), rong, cao, font, mau,
                                          thu_muc / "hinh" / "mo_dau.jpg")),
             "cau": mo}]   # thẻ mở đầu đã có chữ, không thêm biển chương để khỏi đè chữ
    if _dong(cfg):
        canh = [{"dong": {"loai": "mo_dau", "nhan": ten_kenh.upper(), "chu": f"Bản tin tối {ngay_chu}".strip(),
                          "noi_bat": ngay_chu.split()[1:2]}, "cau": mo[:1]},
                {"dong": {"loai": "so_lieu", "so": f"{n} tin", "nhan": "Đáng chú ý trong ngày"}, "cau": mo[1:]}]
    chuong_dau = [0]  # chỉ số câu đầu của mỗi chương
    nhan_chuong = ["Mở đầu"]
    dem = len(mo)
    for i, tin in enumerate(tin_ds, 1):
        cs = canh_tu_tin(tin, "dai", thu_muc / "hinh" / f"tin{i}", cfg, tieu_de_chuong=f"Tin {i}: {tin['tieu_de_ngan']}")
        canh += cs
        chuong_dau.append(dem)
        nhan_chuong.append(tin["tieu_de"])
        dem += sum(len(c["cau"]) for c in cs)
    if _dong(cfg):
        canh.append({"dong": {"loai": "cau_lon", "hinh": "loi_noi"}, "cau": ket})
    else:
        canh.append({"media": str(do_hoa.the_chuong("CẢM ƠN QUÝ VỊ", "ĐÃ THEO DÕI", rong, cao, font, mau, thu_muc / "hinh" / "ket.jpg")),
                     "cau": ket})
    chuong_dau.append(dem)
    nhan_chuong.append("Kết bản tin")
    cau = [c for cn in canh for c in cn["cau"]]
    tg = doc_giong(cfg, cau, thu_muc / "giong.wav")
    if nhuong:
        nhuong()
    dung_video.dung(canh, thu_muc / "giong.wav", tg, out_mp4, khung="dai", cfg=cfg, tieu_de=None, nhuong=nhuong)
    moc = [(nhan, tg[ci]["start"]) for nhan, ci in zip(nhan_chuong, chuong_dau)]
    return {"video": out_mp4, "thoi_luong": tg[-1]["end"], "moc_chuong": moc, "thoi_gian": tg}


def dinh_dang_gio(giay: float) -> str:
    giay = int(giay)
    return f"{giay // 60:02d}:{giay % 60:02d}"
