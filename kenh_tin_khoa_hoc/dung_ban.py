"""Dựng Short (dọc) và bản tin dài (ngang), mô tả YouTube có chương, thumbnail."""
from __future__ import annotations

import logging
import re
from datetime import datetime
from pathlib import Path

from kenh_chung import bien_tap, dung_video, giong_doc, khoa, thumbnail

from . import hinh, kich_ban

log = logging.getLogger("kenh_tin_khoa_hoc.dung_ban")

THU_VIET = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def ngay_chu(d: datetime, day_dai: bool = True) -> str:
    thang = d.strftime("%B") if day_dai else THU_VIET[d.month - 1]
    return f"{thang} {d.day}"


def _chia_canh(cau: list[str], media: list[dict], toi_da_tu: int, bat_dau_media: int = 0) -> list[dict]:
    """Gom câu thành cảnh (mỗi cảnh ≤ `toi_da_tu` từ), gán media xoay vòng."""
    nhom, cur, n = [], [], 0
    for c in cau:
        w = len(c.split())
        if cur and n + w > toi_da_tu:
            nhom.append(cur)
            cur, n = [], 0
        cur.append(c)
        n += w
    if cur:
        nhom.append(cur)
    return [{"media": str(media[(bat_dau_media + i) % len(media)]["file"]), "cau": g} for i, g in enumerate(nhom)]


def dung_dong(cfg: dict) -> bool:
    return bool(cfg.get("phong_cach", {}).get("do_hoa_dong", True))


def canh_xen_ke(cau: list[str], media: list[dict], tieu_de: str, nhan: str, *, mo_bang_tieu_de: bool = False,
                lap_toi_da: int = 2) -> list[dict]:
    """Mỗi câu một cảnh: hình/clip thật của tin xen với cảnh động (số của chính câu đó, câu lớn kèm hình vẽ nét).

    Hình thật được ưu tiên, mỗi hình dùng tối đa `lap_toi_da` lần và không lặp liền nhau. Thẻ tĩnh tự vẽ ("do_hoa") không
    dùng nữa vì cảnh động thay thế. Không có hình thật thì mở đầu bằng tiêu đề lớn."""
    that = [m for m in media if m.get("loai") != "do_hoa"]
    dong = bien_tap.ke_hoach(cau, tieu_de, nhan, tim_so=bien_tap.tim_so_en, mo_dau=mo_bang_tieu_de or not that)
    dung, ra, truoc = [0] * len(that), [], None
    for i, (c, cd) in enumerate(zip(cau, dong)):
        loai = cd["dong"]["loai"]
        con = [j for j in range(len(that)) if dung[j] < lap_toi_da and j != truoc]
        if loai == "mo_dau" or not con or (loai == "so_lieu" and i > 0 and truoc is not None):
            ra.append(cd)
            truoc = None
            continue
        j = min(con, key=lambda x: (dung[x], x))
        dung[j] += 1
        truoc = j
        ra.append({"media": str(that[j]["file"]), "cau": [c]})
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
def lam_short(cfg: dict, tin: dict, kb: dict, media: list[dict], thu_muc: Path, nhuong=None) -> dict:
    """Dựng Short 1080x1920 45-60 giây. Trả về dict gồm video, thumbnail, tieu_de, mo_ta, the, thoi_luong."""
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
            # vẫn dài: bỏ câu bối cảnh cuối trước câu mời xem
            cau.pop(-2)
        else:
            break
        if nhuong:
            nhuong()
    # cảnh: ~2 câu/cảnh
    n_cau_noi_dung = len(cau) - 1
    if dung_dong(cfg):
        canh = canh_xen_ke(cau, media, tieu_de_man_hinh(kb["title"]), "SCIENCE NEWS")
    else:
        canh = _chia_canh(cau[:-1], media, 30)
        canh[-1]["cau"].append(cau[-1])  # câu mời xem nằm trong cảnh cuối
        if kb.get("key_number") and len(canh) >= 2:
            canh[1]["the_so"] = kb["key_number"]
    out = thu_muc / "short.mp4"
    dung_video.dung(canh, wav, tg, out, khung="short", cfg=cfg, tieu_de=tieu_de_man_hinh(kb["title"]), nhuong=nhuong)
    thumb = tao_thumbnail(cfg, media, kb, thu_muc)
    return {"video": out, "thumbnail": thumb, "tieu_de": kb["title"][:100], "mo_ta": mo_ta_short(cfg, tin, kb),
            "the": the_tu_tin(cfg, kb), "thoi_luong": tg[-1]["end"], "so_cau": n_cau_noi_dung + 1}


def tao_thumbnail(cfg: dict, media: list[dict], kb: dict, thu_muc: Path) -> Path:
    """Ảnh thật của tin làm nền; không có ảnh thật thì thumbnail đồ hoạ sáng với hình vẽ nét đúng chủ đề."""
    nen = hinh.anh_nen_thumbnail(media, thu_muc)
    if nen is None and dung_dong(cfg):
        chu = kb.get("thumb_words") or tieu_de_man_hinh(kb["title"], 40)
        return thumbnail.tao_do_hoa(chu[:1].upper() + chu[1:], bien_tap.chon_hinh(kb["title"]), thu_muc / "thumbnail.jpg", cfg)
    return thumbnail.tao(nen, kb["thumb_words"] or kb["title"], thu_muc / "thumbnail.jpg", cfg, so_tu_nhan=1)


def the_tu_tin(cfg: dict, kb: dict | None, them: list[str] | None = None) -> list[str]:
    ds = list(cfg["youtube"].get("the_mac_dinh", [])) + (them or [])
    if kb:
        ds += [q.lower() for q in kb.get("media_queries", [])][:3]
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
    return (f"{chinh}\n\nWatch the full daily science news roundup on this channel, with every story explained.\n\n"
            f"{cfg['kenh']['ten']}: space, Earth and science news explained simply, every day.\n\n"
            "#Shorts #science #space #news")


# ---------------------------------------------------------------- bản tin dài
def _hms(giay: float) -> str:
    giay = int(giay)
    h, m, s = giay // 3600, giay % 3600 // 60, giay % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def mo_ta_ban_tin(cfg: dict, cac_muc: list[dict], moc: list[tuple[float, str]], ngay: datetime) -> str:
    dong = [f"Today's science, space and Earth news for {ngay_chu(ngay)}, {ngay.year}: " +
            "; ".join(m["kb"]["title"] for m in cac_muc[:3]) + (" and more." if len(cac_muc) > 3 else "."), "",
            "CHAPTERS"]
    dong += [f"{_hms(t)} {nhan}" for t, nhan in moc]
    dong += ["", f"{cfg['kenh']['ten']}: space, Earth and science news explained simply, every day.",
             "Subscribe so you do not miss tomorrow's roundup.", "",
             "#science #space #news #NASA #earthscience"]
    return "\n".join(dong)


def tieu_de_ban_tin(cac_muc: list[dict], ngay: datetime) -> str:
    duoi = f" | Science News {ngay_chu(ngay, False)}"
    them = f" + {len(cac_muc) - 1} More Stories" if len(cac_muc) > 1 else ""
    dau = cac_muc[0]["kb"]["title"]
    dau = tieu_de_man_hinh(dau, 100 - len(duoi) - len(them))
    return dau + them + duoi


def lam_ban_tin(cfg: dict, cac_muc: list[dict], khung_bt: dict, thu_muc: Path, ngay: datetime, nhuong=None,
                tien_do=None) -> dict:
    """Dựng bản tin ngang 1920x1080. `cac_muc`: [{"tin","kb","media":[{"file","loai"}]}], đã sắp thứ tự phát.
    `khung_bt`: {"mo_dau":[...],"ket":[...]}. Mỗi mục là một chương (biển tiêu đề đầu chương + mốc trong mô tả)."""
    thu_muc.mkdir(parents=True, exist_ok=True)
    canh, cau_dau_chuong = [], []  # chỉ số câu đầu mỗi chương
    media_dau = cac_muc[0]["media"]
    dong = dung_dong(cfg)
    if dong:
        canh += canh_xen_ke(khung_bt["mo_dau"], [m["media"][0] for m in cac_muc if m["media"]], f"Science news, {ngay_chu(ngay)}",
                            "DAILY ROUNDUP", mo_bang_tieu_de=True)
    else:
        canh += _chia_canh(khung_bt["mo_dau"], media_dau, 60)
    so_cau = len(khung_bt["mo_dau"])
    gioi_han = cfg["hinh"].get("giay_moi_canh", 14)
    toi_da_tu = int(gioi_han * 2.6)
    for i, m in enumerate(cac_muc, 1):
        cau = kich_ban.cau_cua(m["kb"])
        if dong:
            cs = canh_xen_ke(cau, m["media"], tieu_de_man_hinh(m["kb"]["title"], 70), f"STORY {i}", mo_bang_tieu_de=True, lap_toi_da=3)
        else:
            cs = _chia_canh(cau, m["media"], toi_da_tu, bat_dau_media=0)
        cs[0]["tieu_de_chuong"] = f"{i}. {m['kb'].get('thumb_words') or tieu_de_man_hinh(m['kb']['title'], 40)}"
        # thẻ số không đè lên bản đồ định vị (bản đồ đã tự có nhãn)
        ung = [] if dong else [c for c in cs[1:] if "ban_do" not in c["media"]]
        if m["kb"].get("key_number") and ung:
            ung[0]["the_so"] = m["kb"]["key_number"]
        cau_dau_chuong.append(so_cau)
        so_cau += len(cau)
        canh += cs
    if dong:
        canh.append({"dong": {"loai": "cau_lon", "hinh": "dia_cau"}, "cau": list(khung_bt["ket"])})
    else:
        canh += _chia_canh(khung_bt["ket"], cac_muc[-1]["media"], 60, bat_dau_media=1)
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
    thumb = tao_thumbnail(cfg, top["media"], top["kb"], thu_muc)
    them = [m["kb"]["thumb_words"].lower() for m in cac_muc if m["kb"].get("thumb_words")]
    return {"video": out, "thumbnail": thumb, "tieu_de": tieu_de, "mo_ta": mo_ta_ban_tin(cfg, cac_muc, moc, ngay),
            "the": the_tu_tin(cfg, None, them), "thoi_luong": tg[-1]["end"], "moc": moc}
