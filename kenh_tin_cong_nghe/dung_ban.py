"""Dựng Short (dọc) và bản tin dài (ngang), mô tả YouTube có chương, thumbnail."""
from __future__ import annotations

import logging
import re
from datetime import datetime
from pathlib import Path

from kenh_chung import bien_tap, dung_video, giong_doc, thumbnail

from . import canh as _canh
from . import kich_ban

log = logging.getLogger("kenh_tin_cong_nghe.dung_ban")

THU_VIET = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def ngay_chu(d: datetime, day_dai: bool = True) -> str:
    thang = d.strftime("%B") if day_dai else THU_VIET[d.month - 1]
    return f"{thang} {d.day}"


NEN = {"AI": "luoi", "TECH": "cheo", "SECURITY": "dong_muc"}
NHAN_MANG = {"AI": "AI NEWS", "TECH": "TECH NEWS", "SECURITY": "SECURITY ALERT"}


def canh_cua_tin(kb: dict, mang: str, nhan: str, *, them_cau: list[str] | None = None) -> list[dict]:
    """Mỗi câu một cảnh đồ hoạ khớp nội dung. Câu đầu là tiêu đề lớn; phần "ảnh hưởng gì đến bạn" có cảnh nhận diện riêng của kênh."""
    cau = [(m, c) for m in kich_ban.MUC for c in kb.get(m, [])] + [("moi", c) for c in them_cau or []]
    td = tieu_de_man_hinh(kb["title"], 70)
    ra, gan, da_hinh, da_so = [], [], [], set()
    for i, (m, c) in enumerate(cau):
        if i == 0:
            d = {"loai": "mo_dau", "nhan": nhan, "chu": td, "noi_bat": bien_tap.tu_noi_bat(td), "hinh": _canh.chon_hinh(kb["title"])}
        else:
            d = _canh.canh_cho_cau(c, gan, da_hinh, tac_dong=m == "why_it_matters")
            if d["loai"] == "so_lieu" and d["so"] in da_so:          # cùng một con số chỉ phóng to một lần
                d = {"loai": "cau_lon", "hinh": _canh.chon_hinh(c, da_hinh)}
        if d["loai"] == "so_lieu":
            da_so.add(d["so"])
        if d.get("hinh"):
            da_hinh.append(d["hinh"])
        d["nen"] = NEN.get(mang, "luoi")
        gan.append(d["loai"])
        ra.append({"dong": d, "cau": [c]})
    return ra


def tieu_de_man_hinh(t: str, toi_da: int = 64) -> str:
    """Tiêu đề trên hình (Short): cụm đầu của tiêu đề, cắt ở liên từ để không bị cụt chữ."""
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) <= toi_da:
        return t
    for nhom in ((" as ", " while ", " after ", " before ", " but ", " with ", " and ", ", ", ": "),
                 (" from ", " that ", " into ", " off ", " for ", " to ", " in ", " at ", " of ")):
        vt = [i for lt in nhom for i in [t.rfind(lt, 0, toi_da + len(lt))] if 16 <= i <= toi_da]
        if vt:
            return re.sub(r" (that|which|who)( \w+){1,3}$", "", t[:max(vt)])     # không để mệnh đề phụ cụt đuôi
    return t[:toi_da].rsplit(" ", 1)[0].rstrip(",:;-")


def tieu_de_ngan(t: str, toi_da: int = 70) -> str:
    t = re.sub(r"\s+", " ", t).strip()
    if len(t) <= toi_da:
        return t
    return t[:toi_da].rsplit(" ", 1)[0].rstrip(",:;-") + "…"


# ---------------------------------------------------------------- Short
def lam_short(cfg: dict, tin: dict, kb: dict, thu_muc: Path, nhuong=None) -> dict:
    """Dựng Short 1080x1920, dài tối đa `short.giay_toi_da` giây. Trả về dict gồm video, thumbnail, tieu_de, mo_ta, the, thoi_luong."""
    thu_muc.mkdir(parents=True, exist_ok=True)
    cau = kich_ban.cau_cua(kb) + [cfg["short"]["cau_moi"]]
    g = cfg["giong"]
    wav = thu_muc / "short.wav"
    toc_do = float(g.get("toc_do", 1.0))
    for lan in range(4):
        tg = giong_doc.doc(cau, g["lang"], g.get("voice") or None, wav, toc_do=toc_do,
                           khoang_lang=g.get("khoang_lang_giay", 0.25), phat_am=g.get("phat_am") or None)
        dai = tg[-1]["end"]
        if dai <= cfg["short"]["giay_toi_da"]:
            break
        if toc_do < 1.12:
            toc_do = min(1.12, toc_do * dai / (cfg["short"]["giay_toi_da"] - 1.5))
        elif len(cau) > 6:
            # vẫn dài: bỏ câu bối cảnh cuối, hết bối cảnh thì bỏ câu sát câu mời; luôn giữ phần ảnh hưởng đến người xem
            nen = [c for c in kb["context"] if c in cau]
            cau.remove(nen[-1] if nen else cau[-2])
        else:
            break
        if nhuong:
            nhuong()
    noi_dung = {m: list(kb.get(m, [])) for m in kich_ban.MUC}
    con = cau[:-1]
    for m in kich_ban.MUC:                     # câu đã bị bớt cho vừa giới hạn giây thì bỏ khỏi kế hoạch cảnh
        noi_dung[m] = [c for c in noi_dung[m] if c in con]
    canh = canh_cua_tin({**kb, **noi_dung}, tin.get("mang", "TECH"), NHAN_MANG.get(tin.get("mang"), "TECH NEWS"), them_cau=[cau[-1]])
    out = thu_muc / "short.mp4"
    dung_video.dung(canh, wav, tg, out, khung="short", cfg=cfg, tieu_de=tieu_de_man_hinh(kb["title"]), nhuong=nhuong)
    thumb = tao_thumbnail(cfg, kb, thu_muc)
    return {"video": out, "thumbnail": thumb, "tieu_de": kb["title"][:100], "mo_ta": mo_ta_short(cfg, tin, kb),
            "the": the_tu_tin(cfg, kb), "thoi_luong": tg[-1]["end"], "so_cau": len(cau)}


def tao_thumbnail(cfg: dict, kb: dict, thu_muc: Path) -> Path:
    """Thumbnail đồ hoạ sáng với hình vẽ nét đúng chủ đề (không dùng ảnh hay logo của hãng)."""
    chu = kb.get("thumb_words") or tieu_de_man_hinh(kb["title"], 40)
    return thumbnail.tao_do_hoa(chu[:1].upper() + chu[1:], _canh.chon_hinh(kb["title"]), thu_muc / "thumbnail.jpg", cfg)


def the_tu_tin(cfg: dict, kb: dict | None, them: list[str] | None = None) -> list[str]:
    ds = list(cfg["youtube"].get("the_mac_dinh", [])) + (them or [])
    if kb:
        ds += [m.lower() for m in dict.fromkeys(re.findall(r"\b[A-Z][A-Za-z]{2,}(?: [A-Z][A-Za-z]+)?\b", kb["title"][1:]))][:4]
    thay, ra = set(), []
    for t in ds:
        t = t.replace(",", "")
        k = t.lower().strip()
        if k and k not in thay:
            thay.add(k)
            ra.append(t.strip())
    return ra[:15]


def mo_ta_short(cfg: dict, tin: dict, kb: dict) -> str:
    chinh = " ".join(kb["what_happened"][:2] + kb["why_it_matters"][:1])
    return (f"{chinh}\n\nThe full daily roundup is on this channel, with what each story means for you.\n\n"
            f"{cfg['kenh']['ten']}: the day's AI, tech and security news, explained simply.\n\n"
            "#Shorts #AI #technology #technews")


# ---------------------------------------------------------------- bản tin dài
def _hms(giay: float) -> str:
    giay = int(giay)
    h, m, s = giay // 3600, giay % 3600 // 60, giay % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def mo_ta_ban_tin(cfg: dict, cac_muc: list[dict], moc: list[tuple[float, str]], ngay: datetime) -> str:
    dong = [f"Today's AI, tech and security news for {ngay_chu(ngay)}, {ngay.year}: " +
            "; ".join(m["kb"]["title"] for m in cac_muc[:3]) + (" and more." if len(cac_muc) > 3 else "."), "",
            "CHAPTERS"]
    dong += [f"{_hms(t)} {nhan}" for t, nhan in moc]
    dong += ["", f"{cfg['kenh']['ten']}: the day's AI, tech and security news, and what it means for you.",
             "Subscribe so you do not miss tomorrow's roundup.", "",
             "#AI #technews #technology #cybersecurity"]
    return "\n".join(dong)


def tieu_de_ban_tin(cac_muc: list[dict], ngay: datetime) -> str:
    duoi = f" | Tech News {ngay_chu(ngay, False)}"
    them = f" + {len(cac_muc) - 1} More Stories" if len(cac_muc) > 1 else ""
    dau = cac_muc[0]["kb"]["title"]
    dau = tieu_de_man_hinh(dau, 100 - len(duoi) - len(them))
    return dau + them + duoi


def lam_ban_tin(cfg: dict, cac_muc: list[dict], khung_bt: dict, thu_muc: Path, ngay: datetime, nhuong=None,
                tien_do=None) -> dict:
    """Dựng bản tin ngang 1920x1080. `cac_muc`: [{"tin","kb"}], đã sắp thứ tự phát.
    `khung_bt`: {"mo_dau":[...],"ket":[...]}. Mỗi mục là một chương (biển tiêu đề đầu chương + mốc trong mô tả)."""
    thu_muc.mkdir(parents=True, exist_ok=True)
    canh, cau_dau_chuong = [], []  # chỉ số câu đầu mỗi chương
    mo = f"AI and tech news, {ngay_chu(ngay)}"
    for i, c in enumerate(khung_bt["mo_dau"]):
        canh.append({"dong": {"loai": "mo_dau", "nhan": "DAILY ROUNDUP", "chu": mo, "noi_bat": ngay_chu(ngay).split(), "hinh": "robot", "nen": "luoi"} if i == 0 else
                     {"loai": "cau_lon", "hinh": _canh.chon_hinh(c, ["robot"]), "nen": "luoi"}, "cau": [c]})
    so_cau = len(khung_bt["mo_dau"])
    for i, m in enumerate(cac_muc, 1):
        cs = canh_cua_tin(m["kb"], m["tin"].get("mang", "TECH"), f"STORY {i}")
        cs[0]["tieu_de_chuong"] = f"{i}. {m['kb'].get('thumb_words') or tieu_de_man_hinh(m['kb']['title'], 40)}"
        cau_dau_chuong.append(so_cau)
        so_cau += len(cs)
        canh += cs
    canh.append({"dong": {"loai": "cau_lon", "hinh": "loi_noi", "nen": "luoi"}, "cau": list(khung_bt["ket"])})
    cau_tat_ca = dung_video.gom_cau(canh)
    g = cfg["giong"]
    wav = thu_muc / "ban_tin.wav"
    if nhuong:
        nhuong()
    tg = giong_doc.doc(cau_tat_ca, g["lang"], g.get("voice") or None, wav, toc_do=g.get("toc_do", 1.0),
                       khoang_lang=g.get("khoang_lang_giay", 0.25), phat_am=g.get("phat_am") or None)
    moc = [(0.0, "Intro and headlines")]
    for i, m in enumerate(cac_muc):
        moc.append((tg[cau_dau_chuong[i]]["start"], tieu_de_ngan(m["kb"]["title"], 80)))
    tieu_de = tieu_de_ban_tin(cac_muc, ngay)
    out = thu_muc / "ban_tin.mp4"
    dung_video.dung(canh, wav, tg, out, khung="dai", cfg=cfg, tieu_de=tieu_de, nhuong=nhuong, tien_do=tien_do)
    top = max(cac_muc, key=lambda m: m["tin"].get("diem", 0))  # hoà điểm: tin dẫn đầu (đứng trước)
    thumb = tao_thumbnail(cfg, top["kb"], thu_muc)
    them = [m["kb"]["thumb_words"].lower() for m in cac_muc if m["kb"].get("thumb_words")]
    return {"video": out, "thumbnail": thumb, "tieu_de": tieu_de, "mo_ta": mo_ta_ban_tin(cfg, cac_muc, moc, ngay),
            "the": the_tu_tin(cfg, None, them), "thoi_luong": tg[-1]["end"], "moc": moc}
