"""Kế hoạch cảnh, dựng bản dài (1920x1080), Short (1080x1920), thumbnail và mô tả YouTube.

Mỗi cảnh là một ảnh đồ hoạ do canh.py vẽ (đúng khổ khung) kèm các câu lời đọc; kenh_chung.dung_video lo giọng, phụ đề, chuyển cảnh, nhạc nền.
Kokoro không tải được thì dựng im lặng (thời gian ước lượng) và ghi `im_lang` trong kết quả.
"""
from __future__ import annotations

import logging
import re
from pathlib import Path

from kenh_chung import dung_video, giong_doc

from . import canh as C
from . import kich_ban as KB

log = logging.getLogger("kenh_lua_dao.dung_ban")


def _luu(thu_muc: Path, ten: str, im) -> str:
    return str(C.luu(im, Path(thu_muc) / "anh" / f"{ten}.png"))


def rut_nhan(s: str, n: int = 6) -> str:
    tu = re.sub(r"[.!?]+$", "", s).split()
    return " ".join(tu[:n]).rstrip(",;:")


def canh_dai(kb: dict, thu_muc: Path) -> tuple[list[dict], list[tuple[int, str]]]:
    """(cảnh, chương): chương = [(chỉ số cảnh đầu chương, tên chương)]."""
    k = "dai"
    ra, chuong = [], []

    def them(ten: str, im, cau: list[str], ten_chuong: str | None = None):
        if not cau:
            return
        d = {"media": _luu(thu_muc, f"{len(ra):03d}_{ten}", im), "cau": list(cau)}
        if ten_chuong:
            chuong.append((len(ra), ten_chuong))
        ra.append(d)

    n_co = len(kb["co_do"])
    cum = [f["cum"] for f in kb["co_do"]]
    tin = lambda **kw: C.ve_tin_nhan(k, kb["kenh"], kb["nguoi_gui"], kb["tin_mau"], tieu_email=kb.get("tieu_email", ""), **kw)  # noqa: E731

    them("mo_dau", C.ve_mo_dau(k, "SCAM ALERT", kb["title"]), kb["hook"], "Intro")
    st = kb["story"]
    cat = min(4, max(2, len(st) // 3))
    them("tin", tin(), st[:cat], "The message")
    if kb.get("dong_tien") and len(kb["dong_tien"]) >= 3:
        them("dong_tien", C.ve_dong_tien(k, kb["dong_tien"], "How the loss happens, step by step"), st[cat:])
    else:
        them("tin_b", tin(), st[cat:])
    for i, f in enumerate(kb["co_do"], 1):
        say = f["say"]
        them(f"co_do{i}_tin", tin(cum=cum, noi_bat=i, ghi_chu=f["nhan"]), say[:1], "Red flags" if i == 1 else None)
        them(f"co_do{i}_the", C.ve_co_do(k, i, n_co, f["nhan"]), say[1:])
    if kb["why"]:
        nhan = [x["nhan"] or f"Reason {j}" for j, x in enumerate(kb["why"], 1)]
        for j, x in enumerate(kb["why"], 1):
            them(f"why{j}", C.ve_ly_do(k, "Why it works", nhan, j), x["say"], "Why people fall for it" if j == 1 else None)
    pr = kb["protect"]
    nhan_p = [x["nhan"] or f"Step {j}" for j, x in enumerate(pr, 1)]
    for j, x in enumerate(pr, 1):
        them(f"bv{j}", C.ve_checklist(k, "How to protect yourself", nhan_p, j), x["say"], "How to protect yourself" if j == 1 else None)
    ih = kb.get("if_hit") or []
    if ih:
        nhan_h = [x["nhan"] or f"Step {j}" for j, x in enumerate(ih, 1)]
        for j, x in enumerate(ih, 1):
            them(f"lo{j}", C.ve_checklist(k, "If you already responded", nhan_h, j, mau_tieu=C.DO_NHAT), x["say"], "If you already responded" if j == 1 else None)
    bao_cao = KB.BAO_CAO[: int(kb.get("so_bao_cao") or len(KB.BAO_CAO))]
    for j, b in enumerate(bao_cao, 1):
        them(f"bc{j}", C.ve_bao_cao(k, "Where to report it", bao_cao, j), (KB.MO_BAO_CAO if j == 1 else []) + b["say"], "Where to report it" if j == 1 else None)
    them("ket", C.ve_ket(k, "Pause. Verify. Then act.", kb.get("thumb_words") or kb["title"]), list(kb.get("recap", [])) + list(kb.get("ket") or KB.KET_DAI))
    return ra, chuong


def canh_short(cfg: dict, kb: dict, thu_muc: Path) -> list[dict]:
    k = "short"
    ra = []

    def them(ten: str, im, cau: list[str]):
        if cau:
            ra.append({"media": _luu(thu_muc, f"{len(ra):03d}_{ten}", im), "cau": list(cau)})

    cum = [f["cum"] for f in kb["co_do"]]
    tin = lambda **kw: C.ve_tin_nhan(k, kb["kenh"], kb["nguoi_gui"], kb["tin_mau"], tieu_email=kb.get("tieu_email", ""), **kw)  # noqa: E731
    them("mo_dau", C.ve_mo_dau(k, "SCAM ALERT", kb["title"]), kb["hook"])
    them("tin", tin(), kb["how"])
    for i, f in enumerate(kb["co_do"], 1):
        them(f"co_do{i}", tin(cum=cum, noi_bat=i), f["say"])
    muc = (kb.get("tip_nhan") or [rut_nhan(x, 7) for x in kb["tip"]])[:3]
    them("tip", C.ve_checklist(k, "What to do", muc, len(muc)), kb["tip"])
    them("ket", C.ve_ket(k, "Full walkthrough on the channel", kb.get("thumb_words") or kb["title"]), [cfg["short"]["cau_moi"]])
    return ra


def doc_giong(cfg: dict, canh: list[dict], wav: Path, nhuong=None) -> tuple[list[dict], Path | None, bool]:
    """(thời gian, wav hoặc None, im_lang). Không có Kokoro/giọng thì ước lượng thời gian và dựng im lặng."""
    g = cfg["giong"]
    cau = dung_video.gom_cau(canh)
    try:
        tg = giong_doc.doc(cau, g["lang"], g.get("voice") or None, wav, toc_do=g.get("toc_do", 1.0),
                           khoang_lang=g.get("khoang_lang_giay", 0.25), phat_am=g.get("phat_am") or None)
        return tg, wav, False
    except Exception as e:  # noqa: BLE001
        log.warning("Không đọc được giọng (%s): dựng im lặng với thời gian ước lượng", str(e)[:120])
        return dung_video.uoc_luong_thoi_gian(cau, g["lang"]), None, True


def _hms(giay: float) -> str:
    giay = int(giay)
    h, m, s = giay // 3600, giay % 3600 // 60, giay % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def mo_ta_dai(cfg: dict, kb: dict, moc: list[tuple[float, str]]) -> str:
    dong = [" ".join(kb["hook"]), "", "In this video:"] + [f"{_hms(t)} {n}" for t, n in moc]
    dong += ["", "Where to report a scam in the U.S.:", "- reportfraud.ftc.gov (Federal Trade Commission)", "- ic3.gov (FBI Internet Crime Complaint Center)",
             "- identitytheft.gov (if your identity was used)", "", cfg["lua_dao"]["mien_tru"], "", "#scamalert #fraudprevention #onlinesafety"]
    return "\n".join(dong)


def mo_ta_short(cfg: dict, kb: dict) -> str:
    return (" ".join(kb["hook"] + kb["tip"][:1]) + "\n\nThe full walkthrough, with what to do if you already responded and where to report it, is on this channel.\n\n"
            + cfg["lua_dao"]["mien_tru"] + "\n\n#Shorts #scamalert #fraudprevention")


def the_video(cfg: dict, kb: dict) -> list[str]:
    ds = list(cfg["youtube"].get("the_mac_dinh", [])) + [kb.get("thumb_words", "").lower()] + [kb.get("kenh", "") + " scam"]
    thay, ra = set(), []
    for t in ds:
        t = t.replace(",", "").strip()
        if t and t.lower() not in thay:
            thay.add(t.lower())
            ra.append(t)
    return ra[:15]


def tao_thumbnail(cfg: dict, kb: dict, thu_muc: Path) -> Path:
    chu = kb.get("thumb_words") or " ".join(kb["title"].split()[:4])
    out = Path(thu_muc) / "thumbnail.jpg"
    im = C.ve_thumbnail(chu, kb.get("kenh"), cfg["thumbnail"].get("rong", 1280), cfg["thumbnail"].get("cao", 720))
    out.parent.mkdir(parents=True, exist_ok=True)
    q = 90
    while True:
        im.save(out, "JPEG", quality=q)
        if out.stat().st_size < 1_900_000 or q <= 60:
            break
        q -= 10
    return out


def _dung(cfg: dict, canh: list[dict], khung: str, thu_muc: Path, ten: str, tieu_de: str, nhuong=None, tien_do=None) -> dict:
    C.dat_font(None)
    thu_muc.mkdir(parents=True, exist_ok=True)
    wav = thu_muc / f"{ten}.wav"
    tg, audio, im_lang = doc_giong(cfg, canh, wav, nhuong)
    if nhuong:
        nhuong()
    out = thu_muc / f"{ten}.mp4"
    dung_video.dung(canh, audio, tg, out, khung=khung, cfg=cfg, tieu_de=tieu_de, nhuong=nhuong, tien_do=tien_do)
    return {"video": out, "audio": audio, "thoi_gian": tg, "thoi_luong": tg[-1]["end"], "im_lang": im_lang}


def lam_dai(cfg: dict, kb: dict, thu_muc: Path, nhuong=None, tien_do=None) -> dict:
    """Dựng bản dài. Trả về video, thumbnail, tieu_de, mo_ta, the, thoi_luong, moc, im_lang."""
    thu_muc = Path(thu_muc)
    C.dat_font(None)
    canh, chuong = canh_dai(kb, thu_muc)
    kq = _dung(cfg, canh, "dai", thu_muc, "dai", None, nhuong, tien_do)      # thẻ mở đầu đã có tiêu đề, không phủ thêm
    dau = [0]
    for c in canh:
        dau.append(dau[-1] + len(c["cau"]))
    moc = [(kq["thoi_gian"][dau[i]]["start"] if dau[i] else 0.0, ten) for i, ten in chuong]
    kq.update({"thumbnail": tao_thumbnail(cfg, kb, thu_muc), "tieu_de": kb["title"][:100], "mo_ta": mo_ta_dai(cfg, kb, moc), "the": the_video(cfg, kb), "moc": moc})
    if kq["audio"]:
        Path(kq["audio"]).unlink(missing_ok=True)
    return kq


def lam_short(cfg: dict, kb: dict, thu_muc: Path, nhuong=None, tien_do=None) -> dict:
    thu_muc = Path(thu_muc)
    C.dat_font(None)
    canh = canh_short(cfg, kb, thu_muc)
    kq = _dung(cfg, canh, "short", thu_muc, "short", None, nhuong, tien_do)
    tieu = kb["title"] if len(kb["title"]) <= 88 else kb["title"][:88].rsplit(" ", 1)[0]
    kq.update({"thumbnail": tao_thumbnail(cfg, kb, thu_muc), "tieu_de": (tieu + " #Shorts")[:100], "mo_ta": mo_ta_short(cfg, kb), "the": the_video(cfg, kb)})
    if kq["audio"]:
        Path(kq["audio"]).unlink(missing_ok=True)
    return kq
