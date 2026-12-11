"""Viết kịch bản bằng Ollama (kenh_chung.ollama) + tự kiểm (kenh_chung.kiem_dinh) với văn bản bài nguồn.

Cấu trúc giải thích: chuyện gì xảy ra -> vì sao quan trọng -> bối cảnh/so sánh dễ hiểu -> điều gì tiếp theo.
Kịch bản trả về (dict): {"title","thumb_words","key_number","media_queries","hook","what_happened",
"why_it_matters","context","what_next"} - các mục từ "hook" đến "what_next" là danh sách câu.
"""
from __future__ import annotations

import logging
import re

from kenh_chung import kiem_dinh, ollama

log = logging.getLogger("kenh_tin_khoa_hoc.kich_ban")

MUC = ("hook", "what_happened", "why_it_matters", "context", "what_next")

# Kiểu mở đầu: xoay vòng giữa các video để không lặp một khuôn
MO_DAU = [
    "Open with the most surprising concrete detail from the article, stated plainly in one sentence.",
    "Open with a short question that the story answers.",
    "Open with a one-sentence picture of the scene: what a viewer would see if they were there.",
    "Open with a contrast between what people might expect and what actually happened.",
    "Open by speaking directly to the viewer, for example 'Here is something new from ...'.",
    "Open with the single biggest number from the article, then say what it measures.",
]

HE_THONG = (
    "You write narration for a science news YouTube channel. You are a careful, friendly explainer. "
    "STRICT RULES: (1) Use ONLY facts stated in the SOURCE ARTICLE. Never add numbers, dates, years, names of people, "
    "places, missions, instruments or organizations that are not written in the article. (2) You may add a plain "
    "everyday comparison to help understanding, but it must not contain any number or proper name. (3) Spoken English "
    "for the ear: short sentences, at most 25 words each, no lists, no emojis, no hashtags, no stage directions. "
    "(4) Do not mention that you are an AI, do not say 'the article', and do not mention websites. (5) If the article "
    "does not say something, do not guess; leave it out. Reply with JSON only."
)

SCHEMA = (
    '{"title": "<specific headline in sentence case (only the first word and proper nouns capitalized), max 80 characters, says exactly what happened, includes the key subject>", '
    '"thumb_words": "<2 to 4 punchy words for the thumbnail, taken from the article>", '
    '"key_number": "<one short figure from the article such as \\"1,000+\\" or \\"M6.8\\", or empty string>", '
    '"media_queries": ["<3 short search phrases for NASA photo/video archives matching the topic>"], '
    '"hook": ["<opening sentence(s)>"], "what_happened": ["<sentences>"], "why_it_matters": ["<sentences>"], '
    '"context": ["<sentences with a simple comparison or background from the article>"], '
    '"what_next": ["<sentences about what comes next, only if the article says so>"]}'
)


def chon_mo_dau(tt, ten: str = "mo_dau") -> tuple[int, str]:
    """Chọn kiểu mở đầu kế tiếp (xoay vòng, lưu trong trang_thai.tien_do). Trả về (chỉ số, chỉ dẫn)."""
    i = tt.lay_tien_do(ten)["tap"] % len(MO_DAU)
    tt.dat_tien_do(ten, tt.lay_tien_do(ten)["tap"] + 1)
    return i, MO_DAU[i]


def dem_tu(x) -> int:
    if isinstance(x, dict):
        x = [c for m in MUC for c in x.get(m, [])]
    if isinstance(x, list):
        x = " ".join(x)
    return len(re.findall(r"[\w'’-]+", x or ""))


def cau_cua(kb: dict) -> list[str]:
    return [c for m in MUC for c in kb.get(m, [])]


def _chuan(kb: dict) -> dict:
    """Chuẩn hoá kết quả LLM: mỗi mục là list[str] không rỗng; ném ValueError nếu thiếu."""
    if not isinstance(kb, dict):
        raise ValueError("không phải dict")
    ra = {"title": str(kb.get("title", "")).strip().strip('"'), "thumb_words": str(kb.get("thumb_words", "")).strip(),
          "key_number": str(kb.get("key_number", "") or "").strip(),
          "media_queries": [str(q).strip() for q in (kb.get("media_queries") or []) if str(q).strip()][:4]}
    for m in MUC:
        v = kb.get(m) or []
        if isinstance(v, str):
            v = re.split(r"(?<=[.!?])\s+", v)
        v = [re.sub(r"\s+", " ", str(c)).strip() for c in v if str(c).strip()]
        ra[m] = v
    if not ra["title"]:
        raise ValueError("thiếu title")
    for m in ("hook", "what_happened", "why_it_matters"):
        if not ra[m]:
            raise ValueError(f"thiếu mục {m}")
    ra["hook"], ra["what_happened"] = ra["hook"][:2], ra["what_happened"]
    # câu quá dài (> 220 ký tự) tách ở dấu phẩy/chấm phẩy gần giữa để đọc và phụ đề gọn
    for m in MUC:
        moi = []
        for c in ra[m]:
            while len(c) > 220:
                cat = max(c.rfind(", ", 0, 200), c.rfind("; ", 0, 200))
                if cat < 60:
                    break
                moi.append(c[:cat + 1].rstrip(",;") + ".")
                c = c[cat + 2:].strip()
                c = c[0].upper() + c[1:] if c else c
            moi.append(c)
        ra[m] = moi
    return ra


def ke_hoach_cau(so_tu: int) -> dict[str, int]:
    """Số câu mỗi mục (mỗi câu ~13 từ) để mô hình nhỏ bám độ dài: hook 1, what_happened ~35%, why ~25%, context ~25%, next ~15%."""
    n = max(8, round(so_tu / 13))
    kh = {"hook": 1}
    con = n - 1
    kh["what_happened"] = max(3, round(con * 0.36))
    kh["why_it_matters"] = max(2, round(con * 0.26))
    kh["context"] = max(2, round(con * 0.24))
    kh["what_next"] = max(1, con - kh["what_happened"] - kh["why_it_matters"] - kh["context"])
    return kh


def _prompt(tin: dict, van_ban: str, so_tu: int, mo_dau: str, loai: str, loi: str = "", cu: dict | None = None) -> str:
    cau_truc = {
        "short": "a vertical Short of about {n} words in total",
        "dai": "one chapter of a longer news roundup of about {n} words in total",
    }[loai].format(n=so_tu)
    p = [f"Write {cau_truc}, on this one story. Structure, in this order: "
         "hook (one sentence) -> what_happened -> why_it_matters -> context (simple comparison or background) -> what_next. "
         f"{mo_dau} ",
         "Length plan (sentences per section, each sentence about 13 words): " +
         ", ".join(f"{k} {v}" for k, v in ke_hoach_cau(so_tu).items()) + f". Total about {so_tu} words.",
         "Do NOT end with a goodbye or a call to action; the channel adds that itself.",
         f"Today's story headline: {tin['tieu_de']}",
         "SOURCE ARTICLE (the only allowed facts):\n\"\"\"\n" + van_ban[:7000] + "\n\"\"\"",
         "Return JSON exactly in this shape: " + SCHEMA]
    if loi:
        p.append("YOUR PREVIOUS ATTEMPT WAS REJECTED by a fact check. " + loi +
                 " Rewrite the whole script and remove or replace every flagged item with facts that are in the source article.")
        if cu:
            p.append("Previous attempt (for reference): " + " ".join(cau_cua(cu))[:1500])
    return "\n\n".join(p)


def viet_muc(cfg: dict, tin: dict, van_ban: str, so_tu: int, mo_dau: str, loai: str = "short",
             cho_phep: tuple = ()) -> dict | None:
    """Viết + kiểm định một tin. Sai thì viết lại tối đa `tin.so_lan_viet_lai` lần; vẫn sai/hỏng -> None (bỏ tin)."""
    toi_da = int(cfg["tin"]["so_lan_viet_lai"])
    loi_txt, cu = "", None
    for lan in range(toi_da + 1):
        try:
            kb = _chuan(ollama.sinh_json(cfg, _prompt(tin, van_ban, so_tu, mo_dau, loai, loi_txt, cu), HE_THONG,
                                         toi_da_token=int(so_tu * 2.2) + 350))
        except ValueError as e:
            log.warning("Kịch bản '%s' lần %d hỏng định dạng: %s", tin["tieu_de"][:50], lan + 1, e)
            loi_txt, cu = f"The JSON was malformed or incomplete ({e}).", None
            continue
        n = dem_tu(kb)
        lo, hi = (cfg["short"]["tu_toi_thieu"], cfg["short"]["tu_toi_da"]) if loai == "short" else (int(so_tu * 0.6), int(so_tu * 1.5))
        loi = kiem_dinh.kiem_tra_du_kien({"tieu_de": kb["title"], "thumb": kb["thumb_words"].lower(), "kb": cau_cua(kb),
                                          "so": kb["key_number"]}, van_ban, cho_phep)
        if loi:
            log.warning("Kịch bản '%s' lần %d sai dữ kiện: %s", tin["tieu_de"][:50], lan + 1, kiem_dinh.tom_tat_loi(loi))
            loi_txt, cu = kiem_dinh.tom_tat_loi(loi), kb
            continue
        if not lo <= n <= hi:
            log.warning("Kịch bản '%s' lần %d dài %d từ (cần %d-%d)", tin["tieu_de"][:50], lan + 1, n, lo, hi)
            loi_txt = (f"The script had {n} words but must have between {lo} and {hi} words "
                       f"(aim for about {so_tu}).")
            cu = kb
            if lan == toi_da and loai == "dai" and n >= lo * 0.8:
                return kb  # dài hơn/ngắn hơn nhẹ vẫn dùng được, dữ kiện đã đạt
            continue
        return kb
    log.warning("Bỏ tin '%s' sau %d lần viết", tin["tieu_de"][:60], toi_da + 1)
    return None


# ---------------------------------------------------------------- mở đầu / kết bản tin dài
def viet_khung_ban_tin(cfg: dict, tieu_de: list[str], ngay_chu: str, mo_dau: str) -> dict | None:
    """Mở đầu và kết của bản tin dài. Nguồn kiểm định = các tiêu đề + ngày; trả về {"mo_dau":[...], "ket":[...]}."""
    van_ban = " ".join(tieu_de) + " " + ngay_chu
    cho_phep = tuple(re.findall(r"\w+", cfg["tin"]["dong_ten"])) + (ngay_chu,)
    ds = "\n".join(f"- {t}" for t in tieu_de)
    p = (f"Write the opening and closing narration for today's science news roundup ({ngay_chu}) on the channel "
         f"'{cfg['tin']['dong_ten']}'. Opening: 2 or 3 spoken sentences that welcome the viewer and tease the "
         f"stories below without detail. {mo_dau} Closing: 2 short spoken sentences that thank the viewer and invite "
         "them to come back tomorrow and subscribe. Use only the headlines below; no new facts, numbers or names.\n"
         f"Headlines:\n{ds}\nReturn JSON: " + '{"mo_dau": ["<sentences>"], "ket": ["<sentences>"]}')
    loi_txt = ""
    for _ in range(int(cfg["tin"]["so_lan_viet_lai"]) + 1):
        try:
            kb = ollama.sinh_json(cfg, p + (" " + loi_txt if loi_txt else ""), HE_THONG, toi_da_token=260)
            md = [str(x).strip() for x in kb.get("mo_dau", []) if str(x).strip()]
            ket = [str(x).strip() for x in kb.get("ket", []) if str(x).strip()]
            if not md or not ket:
                raise ValueError("thiếu mo_dau/ket")
        except (ValueError, AttributeError) as e:
            loi_txt = f"Previous reply was malformed ({e})."
            continue
        loi = kiem_dinh.kiem_tra_du_kien(md + ket, van_ban, cho_phep)
        if not loi:
            return {"mo_dau": md[:3], "ket": ket[:2]}
        loi_txt = "Rejected by fact check. " + kiem_dinh.tom_tat_loi(loi)
    return None
