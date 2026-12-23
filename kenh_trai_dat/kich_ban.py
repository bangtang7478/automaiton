"""Viết kịch bản bằng Ollama (kenh_chung.ollama) và kiểm định bằng kenh_chung.kiem_dinh.

Phần số liệu của sự kiện (vị trí, độ lớn, độ sâu) KHÔNG do mô hình viết: sinh từ dữ liệu ở su_kien.py.
Mô hình chỉ viết: hook (không có số), giải thích khoa học vì sao xảy ra ở đó (why), bối cảnh (context).
Mọi con số, ngày, tên riêng trong phần mô hình viết phải có trong `van_ban_nguon`; sai thì viết lại, quá số lần thì bỏ.
"""
from __future__ import annotations

import logging
import re

from kenh_chung import kiem_dinh, ollama

log = logging.getLogger("kenh_trai_dat.kich_ban")

HE_THONG = (
    "You write calm, precise narration for an Earth science YouTube channel that explains natural events with data and maps. "
    "STRICT RULES: (1) Use ONLY facts stated in the SOURCES. Never add numbers, dates, names or places that are not written there. "
    "(2) Write in your own words; never copy a long phrase from the sources. "
    "(3) Spoken English for the ear: short sentences, at most 24 words, everyday words, explain jargon in a few words, no lists, no emojis, no stage directions. "
    "(4) Calm and scientific tone. Never mention casualties, deaths, injuries, victims or damage, and never use dramatic words such as devastating, "
    "catastrophic, tragic, terrifying, deadly or horrifying. (5) Do not say 'the article' or 'the source', and do not mention that you are an AI. "
    "(6) Do not predict future events or say when something will happen. Reply with JSON only."
)

MO_DAU = [
    "Start the hook with the setting: name the region and the two things that meet there.",
    "Start the hook with a short question a curious viewer would ask about where this happened.",
    "Start the hook with a contrast between how calm the surface looks and the forces underneath.",
    "Start the hook with what is moving under the ground in this region.",
]

_CHET = re.compile(r"\b(dead|death|deaths|deadly|died|die|dies|killed|kills?|killing|injur\w+|casualt\w+|victims?|fatalit\w+|wounded|bodies|toll|"
                   r"destroy\w*|devastat\w*|catastroph\w*|tragic\w*|terrif\w*|panic\w*|horrif\w*|disaster|collaps\w+|trapped|missing)\b", re.I)
_CHUAN = re.compile(r"(?<=[.!?])(?<![A-Z]\.)\s+(?=[A-Z])")
_NHAC_NGUON = re.compile(r"\b(the article|the sources?|source \d|according to the (text|page))\b", re.I)


def _cau(v) -> list[str]:
    if isinstance(v, str):
        v = [v]
    return [re.sub(r"\s+", " ", x).strip() for c in (v or []) for x in _CHUAN.split(str(c)) if x.strip()]


def dem_tu(x) -> int:
    if isinstance(x, dict):
        x = [c for k, v in x.items() if isinstance(v, list) for c in v]
    if isinstance(x, list):
        x = " ".join(x)
    return len(re.findall(r"[\w'’-]+", x or ""))


def loi_an_toan(cau: list[str], nguon: str) -> str:
    """Quy tắc an toàn quảng cáo: không từ ngữ thương vong/giật gân nếu nguồn không có; tối đa một câu nhắc thương vong."""
    n = nguon.lower()
    co = []
    for c in cau:
        for m in _CHET.finditer(c):
            if m[0].lower() not in n:
                return f"Remove the word '{m[0]}': this channel never mentions casualties or damage unless the sources do, and keeps a calm tone."
            co.append(c)
    if len(set(co)) > 1:
        return "Mention casualties or damage in at most one sentence, using only the official figure from the sources."
    if m := _NHAC_NGUON.search(" ".join(cau)):
        return f"Do not say '{m[0]}'."
    return ""


def loi_du_kien(kb_text, nguon: str, cho_phep: tuple) -> list[dict]:
    return kiem_dinh.kiem_tra_du_kien(kb_text, nguon, cho_phep)


def ke_hoach_cau(so_tu: int) -> dict[str, int]:
    n = max(5, round(so_tu / 13))
    why = max(3, round((n - 1) * 0.7))
    return {"hook": 1, "why": why, "context": max(1, n - 1 - why)}


def chon_mo_dau(tt, ten: str = "mo_dau") -> str:
    """Kiểu mở đầu kế tiếp (xoay vòng, lưu trong trang_thai.tien_do)."""
    td = tt.lay_tien_do(ten)["tap"]
    tt.dat_tien_do(ten, td + 1)
    return MO_DAU[td % len(MO_DAU)]


def _prompt_su_kien(e: dict, nguon: str, so_tu: int, mo_dau: str, loai: str, loi: str, cu: dict | None) -> str:
    kh = ke_hoach_cau(so_tu)
    p = [f"Write the science narration for one natural event, as part of {'a vertical Short' if loai == 'short' else 'one chapter of a longer video'} "
         f"of about {so_tu} words. The channel narrates the place, time, magnitude and depth separately, so do NOT repeat numbers, dates or times.",
         "Sections in this order: hook (one teaser sentence about the setting, with no numbers) -> why (explain, in plain words, why this kind of event "
         "happens in this part of the world, using the TECTONIC SETTING or BACKGROUND in the sources) -> context (what scientists measure or watch "
         "for events like this, only if the sources say so).",
         mo_dau, "Length plan (sentences): " + ", ".join(f"{k} {v}" for k, v in kh.items()) + f". About {so_tu} words in total.",
         "Do NOT end with a goodbye or a call to action.",
         f"Event: {e['ten']}", "SOURCES (the only allowed facts):\n\"\"\"\n" + nguon[:6500] + "\n\"\"\"",
         'Return JSON exactly in this shape: {"title": "<headline in sentence case, max 80 characters, says what and where>", '
         '"thumb_words": "<3 or 4 punchy words for a thumbnail, from the sources, no numbers>", "hook": ["<sentence>"], '
         '"why": ["<sentences>"], "context": ["<sentences>"]}']
    if loi:
        p.append("YOUR PREVIOUS ATTEMPT WAS REJECTED. " + loi + " Rewrite everything and fix this.")
        if cu:
            p.append("Previous attempt (for reference): " + " ".join(cu.get("hook", []) + cu.get("why", []) + cu.get("context", []))[:1200])
    return "\n\n".join(p)


def _chuan_su_kien(r: dict) -> dict:
    if not isinstance(r, dict):
        raise ValueError("không phải dict")
    kb = {"title": re.sub(r"\s+", " ", str(r.get("title", ""))).strip().strip('"'),
          "thumb_words": " ".join(str(r.get("thumb_words", "")).split()[:4]),
          "hook": _cau(r.get("hook"))[:1], "why": _cau(r.get("why")), "context": _cau(r.get("context"))}
    if not kb["title"] or not kb["hook"] or not kb["why"]:
        raise ValueError("thiếu title/hook/why")
    return kb


def viet_su_kien(cfg: dict, e: dict, nguon: str, so_tu: int, mo_dau: str, loai: str = "dai", cho_phep: tuple = ()) -> dict | None:
    """Viết phần giải thích khoa học của một sự kiện và kiểm định. Trả về {"title","thumb_words","hook","why","context"} hoặc None."""
    toi_da = int(cfg["kich_ban"]["so_lan_viet_lai"])
    loi_txt, cu = "", None
    for lan in range(toi_da + 1):
        try:
            kb = _chuan_su_kien(ollama.sinh_json(cfg, _prompt_su_kien(e, nguon, so_tu, mo_dau, loai, loi_txt, cu), HE_THONG,
                                                 toi_da_token=int(so_tu * 2.2) + 300))
        except ValueError as ex:
            log.warning("Kịch bản '%s' lần %d hỏng định dạng: %s", e["ten"][:50], lan + 1, ex)
            loi_txt, cu = f"The JSON was malformed or incomplete ({ex}).", None
            continue
        cau = kb["hook"] + kb["why"] + kb["context"]
        loi = loi_du_kien({"t": kb["title"], "w": kb["thumb_words"].lower(), "c": cau}, nguon, cho_phep)
        if loi:
            loi_txt, cu = kiem_dinh.tom_tat_loi(loi), kb
            log.warning("Kịch bản '%s' lần %d sai dữ kiện: %s", e["ten"][:50], lan + 1, loi_txt)
            continue
        if lv := loi_an_toan(cau + [kb["title"]], nguon):
            loi_txt, cu = lv, kb
            log.warning("Kịch bản '%s' lần %d: %s", e["ten"][:50], lan + 1, lv)
            continue
        if re.search(r"\d", " ".join(kb["hook"])):
            loi_txt, cu = "The hook must not contain numbers.", kb
            log.warning("Kịch bản '%s' lần %d: hook có số", e["ten"][:50], lan + 1)
            continue
        n = dem_tu(cau)
        lo, hi = int(so_tu * 0.25), int(so_tu * 1.6)          # mô hình 7B hay viết chỉ 30–50% số từ nhắm tới
        if not lo <= n <= hi:
            loi_txt = f"The script had {n} words but must have between {lo} and {hi} words (aim for about {so_tu})."
            cu = kb
            log.warning("Kịch bản '%s' lần %d dài %d từ (cần %d-%d)", e["ten"][:50], lan + 1, n, lo, hi)
            if lan == toi_da and n >= lo * 0.75:
                return kb
            continue
        return kb
    log.warning("Bỏ sự kiện '%s' sau %d lần viết", e["ten"][:60], toi_da + 1)
    return None


# ---------------------------------------------------------------- chủ đề (video dự phòng và mục "Earth explained")
def _prompt_chu_de(cd: dict, nguon: str, so_tu: int, loai: str, loi: str, cu: dict | None) -> str:
    if loai == "giai_thich":
        cau_truc = (f"Write a short 'Earth explained' segment of about {so_tu} words on this topic, for the end of a daily Earth science video. "
                    'Return JSON: {"sentences": ["<sentence>", "..."]}. About ' + str(max(5, round(so_tu / 14))) + " sentences. Start by saying what the topic is, then explain how it works.")
    else:
        cau_truc = (f"Write a full explainer video script of about {so_tu} words on this topic for a calm Earth science channel. Structure: a hook (one sentence), "
                    "then the explanation in clear steps, then a short recap. About " + str(max(20, round(so_tu / 14))) + " sentences in total. "
                    'Return JSON: {"title": "<video title in sentence case, max 80 characters>", "thumb_words": "<3 or 4 words, from the sources>", '
                    '"hook": ["<sentence>"], "body": ["<sentences>"], "recap": ["<sentences>"]}')
    p = [cau_truc, f"Topic: {cd['tieu_de']}", "SOURCES (the only allowed facts):\n\"\"\"\n" + nguon[:9000] + "\n\"\"\"",
         "Do NOT end with a goodbye or a call to action."]
    if loi:
        p.append("YOUR PREVIOUS ATTEMPT WAS REJECTED. " + loi + " Rewrite everything and fix this.")
    return "\n\n".join(p)


def viet_chu_de(cfg: dict, cd: dict, nguon: str, so_tu: int, loai: str = "dai", cho_phep: tuple = ()) -> dict | None:
    """Kịch bản chủ đề. loai "dai": {"title","thumb_words","hook","body","recap"}; "giai_thich": {"sentences"}. None nếu bỏ."""
    toi_da = int(cfg["kich_ban"]["so_lan_viet_lai"])
    loi_txt = ""
    for lan in range(toi_da + 1):
        try:
            r = ollama.sinh_json(cfg, _prompt_chu_de(cd, nguon, so_tu, loai, loi_txt, None), HE_THONG, toi_da_token=int(so_tu * 2.2) + 300)
            if loai == "giai_thich":
                kb = {"sentences": _cau(r.get("sentences"))}
                if len(kb["sentences"]) < 3:
                    raise ValueError("quá ít câu")
                cau = kb["sentences"]
            else:
                kb = {"title": re.sub(r"\s+", " ", str(r.get("title", ""))).strip().strip('"') or cd["tieu_de"],
                      "thumb_words": " ".join(str(r.get("thumb_words", "")).split()[:4]),
                      "hook": _cau(r.get("hook"))[:1], "body": _cau(r.get("body")), "recap": _cau(r.get("recap"))}
                if not kb["hook"] or len(kb["body"]) < 5:
                    raise ValueError("thiếu hook/body")
                cau = kb["hook"] + kb["body"] + kb["recap"]
        except (ValueError, AttributeError) as ex:
            loi_txt = f"The JSON was malformed or incomplete ({ex})."
            log.warning("Chủ đề '%s' lần %d hỏng định dạng: %s", cd["tieu_de"][:50], lan + 1, ex)
            continue
        loi = loi_du_kien({"c": cau, "t": kb.get("title", "")}, nguon, cho_phep + tuple(re.findall(r"[\w'-]+", cd["tieu_de"])))
        if loi:
            loi_txt = kiem_dinh.tom_tat_loi(loi)
            log.warning("Chủ đề '%s' lần %d sai dữ kiện: %s", cd["tieu_de"][:50], lan + 1, loi_txt)
            continue
        if lv := loi_an_toan(cau, nguon):
            loi_txt = lv
            continue
        n = dem_tu(cau)
        lo, hi = int(so_tu * (0.35 if loai == "dai" else 0.5)), int(so_tu * 1.6)
        if not lo <= n <= hi:
            loi_txt = f"The script had {n} words but must have between {lo} and {hi} words (aim for about {so_tu})."
            log.warning("Chủ đề '%s' lần %d dài %d từ (cần %d-%d)", cd["tieu_de"][:50], lan + 1, n, lo, hi)
            if lan == toi_da and n >= lo * 0.7:
                return kb
            continue
        return kb
    log.warning("Bỏ chủ đề '%s' sau %d lần viết", cd["tieu_de"][:60], toi_da + 1)
    return None
