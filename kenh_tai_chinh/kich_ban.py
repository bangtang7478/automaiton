"""Viết kịch bản Short tài chính bằng Ollama rồi kiểm, sai thì viết lại.

Hai loại:
  - "meo": mẹo tài chính cá nhân theo một chủ đề trong chu_de.json. Mọi con số phải lấy từ ví dụ của chủ đề,
    hoặc do code tính (đường lãi kép); cấm dẫn thống kê, hứa lợi nhuận, nhắc sản phẩm đầu tư cụ thể.
  - "tin": tin tài chính trong ngày. Mọi con số, tên riêng phải có trong bài nguồn (kiem_dinh).
Kết quả `kb` đưa thẳng cho canh.CanhChung: {kieu, loai, nhan_tren, tieu_de, cau, hinh, tieu_de_yt, thumb, mo_ta_y}.
"""
from __future__ import annotations

import json
import logging
import re

from kenh_chung import kiem_dinh, ollama

from .canh import so

log = logging.getLogger("kenh_tai_chinh.kich_ban")

KIEU_HINH = {"so_sanh": "compare", "danh_sach": "list", "tang_truong": "growth", "chia_phan": "split", "con_so": "number", "truoc_sau": "compare"}
LOAI_HINH = ("number", "compare", "list", "split", "growth", "word", "headline")
CAU_KET = {"meo": "Follow for a new money tip every day.", "tin": "Follow for more money news that hits your wallet."}

HE_THONG = ("You write scripts for short vertical personal finance videos for an American audience. Plain spoken English, short sentences, "
            "warm and direct, no hype. Write every number with digits and symbols, like $400, 7%, 30 years. Reply with JSON only.")

_HINH_MAU = """Each sentence has a "show" object, the animation on screen while it is spoken. Choose one:
 {"type": "number", "value": "$400", "label": "SAVE FIRST"}
 {"type": "compare", "a_label": "BEFORE", "a_value": "$0", "b_label": "AFTER", "b_value": "$400"}
 {"type": "list", "items": ["FEES", "ACCESS", "INSURANCE"]}              (2 or 3 items, max 16 letters each)
 {"type": "split", "total": "$3,000", "parts": [{"label": "NEEDS", "value": "$1,500"}, {"label": "WANTS", "value": "$900"}, {"label": "SAVE", "value": "$600"}]}
 {"type": "growth", "start": "$300", "rate": "7%", "years": 35, "per": "month"}   (per: "month" = added every month, "once" = one lump sum)
 {"type": "word", "text": "PAY YOURSELF FIRST"}                          (max 4 words)
Use the numbers in the show exactly as they appear in the sentence. Vary the types: never the same type twice in a row."""

_THONG_KE = re.compile(r"\b(studies|study|survey|research shows|according to|percent of (americans|people|adults|households)|% of (americans|people|adults|households)|on average,? americans|most americans|experts say)\b", re.I)
_CAM = re.compile(r"\b(guarantee\w*|risk-free|get rich|can't lose|double your money|bitcoin|crypto\w*|ethereum|nfts?|meme stocks?|day trad\w*|options trading|forex|"
                  r"buy (the )?(stock|shares) of|vanguard|fidelity|schwab|robinhood|tesla|nvidia stock|apple stock)\b", re.I)
_SO = re.compile(r"(\$)?(\d[\d,]*(?:\.\d+)?)\s?(%|percent|k\b|thousand|million|billion|trillion)?", re.I)


def dem_tu(s: str) -> int:
    return len(str(s).split())


def cac_so(s: str) -> list[float]:
    """Mọi con số trong chuỗi (đã nhân đơn vị)."""
    ra = []
    for m in _SO.finditer(str(s)):
        x = float(m[2].replace(",", "")) if m[2].replace(",", "").replace(".", "", 1).isdigit() else None
        if x is None:
            continue
        d = (m[3] or "").lower()
        x *= {"k": 1e3, "thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12}.get(d, 1)
        ra.append(x)
    return ra


def tang_truong(h: dict) -> tuple[float, float]:
    """(giá trị cuối, tổng tiền tự góp) của hình growth; tính như canh.CanhChung._growth."""
    bd, r, n = so(h.get("start")), so(h.get("rate")) / 100, max(1, int(so(h.get("years")) or 1))
    if str(h.get("per", "")).startswith("month"):
        i = r / 12
        return bd * (((1 + i) ** (12 * n) - 1) / i if i else 12 * n), bd * 12 * n
    return bd * (1 + r) ** n, bd


def _gan(x: float, ds: set[float], sai: float = .025) -> bool:
    return any(abs(x - y) <= max(.5, abs(y) * sai) for y in ds)


def _kiem_hinh(h, i: int) -> str | None:
    if not isinstance(h, dict) or h.get("type") not in LOAI_HINH:
        return f'sentence {i + 1}: "show" must be one of the listed types'
    ty = h["type"]
    if ty == "number" and not cac_so(h.get("value")):
        return f"sentence {i + 1}: number needs a value with digits"
    if ty == "compare" and not (cac_so(h.get("a_value")) and cac_so(h.get("b_value")) and h.get("a_label") and h.get("b_label")):
        return f"sentence {i + 1}: compare needs a_label, a_value, b_label, b_value with digits"
    if ty == "list":
        it = h.get("items") or []
        if not (2 <= len(it) <= 3) or any(len(str(x)) > 18 for x in it):
            return f"sentence {i + 1}: list needs 2 or 3 short items (max 16 letters)"
    if ty == "split":
        ph = h.get("parts") or []
        if not (2 <= len(ph) <= 4) or not all(isinstance(q, dict) and cac_so(q.get("value")) for q in ph) or not cac_so(h.get("total")):
            return f"sentence {i + 1}: split needs a total and 2 to 4 parts with values"
        if sum(so(q["value"]) for q in ph) > so(h["total"]) * 1.001:
            return f"sentence {i + 1}: the parts of split add up to more than the total"
    if ty == "growth":
        if not (cac_so(h.get("start")) and 0 < so(h.get("rate")) <= 15 and 1 <= so(h.get("years")) <= 60):
            return f"sentence {i + 1}: growth needs start, a rate between 1% and 15%, and years"
    if ty in ("word", "headline") and not str(h.get("text") or "").strip():
        return f"sentence {i + 1}: {ty} needs text"
    return None


def _chuan(r: dict) -> dict:
    cau = [{"say": re.sub(r"\s+", " ", str(x.get("say", ""))).strip(), "show": x.get("show") or {}} for x in (r.get("sentences") or []) if isinstance(x, dict)]
    return {"title": str(r.get("title", "")).strip(), "title_lines": [str(x).strip().upper() for x in (r.get("title_lines") or []) if str(x).strip()][:3],
            "thumb": " ".join(str(r.get("thumb", "")).split()[:4]), "sentences": cau}


def kiem(r: dict, loai: str, so_duoc_phep: set[float] | None = None, nguon: str | None = None) -> str | None:
    """Lỗi đầu tiên (câu tiếng Anh để gửi lại cho mô hình) hoặc None nếu đạt. Hình growth được gắn `final`."""
    cau = r["sentences"]
    lo, hi = (4, 7) if loai == "meo" else (4, 6)
    if not (lo <= len(cau) <= hi):
        return f"write {lo} to {hi} sentences"
    if not cau[0]["say"].endswith("?"):
        return "the first sentence must be a short question that hooks the viewer"
    tong = sum(dem_tu(c["say"]) for c in cau)
    if not (34 <= tong <= 125):                  # video mẫu đã duyệt: khoảng 40 từ, 18 giây
        return f"the sentences have {tong} words in total; write 45 to 100 words"
    for i, c in enumerate(cau):
        if not 3 <= dem_tu(c["say"]) <= 24:
            return f"sentence {i + 1} must be 3 to 22 words"
        if i and (e := _kiem_hinh(c["show"], i)):
            return e
    if not r["title"] or len(r["title"]) > 70:
        return "title must be 1 to 70 characters"
    if not r["title_lines"] or any(len(x) > 20 for x in r["title_lines"]):
        return "title_lines must be 2 or 3 lines of at most 18 letters"
    chu = " ".join([r["title"]] + [c["say"] for c in cau])
    if m := _CAM.search(chu):
        return f'do not mention "{m[0]}": no guarantees, no crypto, no specific investment products or brands'
    if loai == "meo":
        if m := _THONG_KE.search(chu):
            return f'do not cite statistics or studies ("{m[0]}"); explain the idea with the example only'
        cho = set(so_duoc_phep or ())
        for c in cau[1:]:
            h = c["show"]
            if h.get("type") == "growth":
                cuoi, gop = tang_truong(h)
                h["final"] = round(cuoi)
                cho |= {cuoi, gop, cuoi - gop, so(h["start"]), so(h["rate"]), so(h["years"])}
        for i, c in enumerate(cau):
            hinh = c["show"] if i else {}
            for x in cac_so(c["say"] + " " + json.dumps(hinh, ensure_ascii=False)) + cac_so(r["title"]):
                if x <= 12 and x == int(x):
                    continue
                if not _gan(x, cho):
                    return f"the number {x:g} is not in the example. Use only the numbers of the example; do not invent other numbers"
    else:
        so_hinh = [str(v) for c in cau[1:] for k, v in c["show"].items() if k in ("value", "a_value", "b_value", "total", "start", "rate")]
        so_hinh += [str(q.get("value")) for c in cau[1:] for q in (c["show"].get("parts") or []) if isinstance(q, dict)]
        loi = kiem_dinh.kiem_tra_du_kien([r["title"]] + [c["say"] for c in cau] + so_hinh, viet_ro_so(nguon or ""))       # chữ trên hình chỉ dò số
        if loi:
            return "these facts are not in the sources, remove or fix them: " + kiem_dinh.tom_tat_loi(loi)[:300]
        if not any(re.search(r"\byou(r)?\b", c["say"], re.I) for c in cau[1:]):
            return "one sentence must tell the viewer what this means for their money, using the word you"
    return None


_TAT = {"K": "thousand", "M": "million", "B": "billion", "T": "trillion"}


def viet_ro_so(s: str) -> str:
    """$200M -> $200 million, để bộ dò và giọng đọc cùng hiểu."""
    return re.sub(r"(?<=\d)\s?([KMBT])\b(?!\w)", lambda m: " " + _TAT[m[1]], s)


def _goi(cfg: dict, prompt: str, loai: str, so_duoc_phep=None, nguon=None, lan: int = 3) -> dict | None:
    loi = None
    for k in range(lan):
        p = prompt + (f"\n\nYour previous answer had a problem: {loi}. Fix it and answer again." if loi else "")
        try:
            r = _chuan(ollama.sinh_json(cfg, p, HE_THONG, toi_da_token=1100))
        except (ValueError, AttributeError, TypeError) as e:
            loi = f"invalid JSON ({e})"
            continue
        loi = kiem(r, loai, so_duoc_phep, nguon)
        if not loi:
            return r
        log.info("Kịch bản lần %d chưa đạt: %s", k + 1, loi[:160])
    log.warning("Bỏ sau %d lần viết: %s", lan, loi)
    return None


def _kb(r: dict, loai: str, nhan: str) -> dict:
    dong = r["title_lines"][:3]
    tieu = [{"chu": d, "co": 96, "nhan": i == len(dong) - 1} for i, d in enumerate(dong)]
    cau = [c["say"] for c in r["sentences"]] + [CAU_KET[loai]]
    hinh = [{}] + [c["show"] for c in r["sentences"][1:]] + [{}]
    return {"kieu": "chung", "loai": loai, "nhan_tren": nhan, "tieu_de": tieu, "cau": cau, "hinh": hinh,
            "tieu_de_yt": r["title"], "thumb": r["thumb"] or " ".join(dong)}


def viet_meo(cfg: dict, cd: dict) -> dict | None:
    """Kịch bản mẹo cho chủ đề `cd` (một mục của chu_de.json)."""
    goi_y = KIEU_HINH.get(cd.get("kieu_hinh"), "number")
    prompt = f"""Write a 20 to 40 second YouTube Short about ONE money idea.
Question: {cd['cau_hoi']}
Main idea: {cd['y_chinh']}
Worked example (use ONLY these numbers): {cd['vi_du']}
{('Include this caution in one short sentence: ' + cd['can_than']) if cd.get('can_than') else ''}

Rules:
- 5 to 7 sentences, 45 to 100 words in total. Sentence 1 is the question, as a hook. Then explain with the worked example, step by step.
  End with one practical action the viewer can take today. Do not add a goodbye; it is added for you.
- Do not cite statistics, studies or surveys. Do not promise returns. Do not name products, brands or investments.
- The main animation for this idea should be "{goi_y}"; use it for the key sentence.
{_HINH_MAU}

Return JSON:
{{"title": "<YouTube title, max 70 characters, curious but honest>",
  "title_lines": ["<the question in 2 or 3 lines, max 18 letters each, uppercase>"],
  "thumb": "<max 4 words for the thumbnail>",
  "sentences": [{{"say": "<sentence 1, the question>", "show": {{}}}}, {{"say": "...", "show": {{...}}}}]}}"""
    nguon = " ".join([cd["cau_hoi"], cd["y_chinh"], cd["vi_du"]])
    r = _goi(cfg, prompt, "meo", set(cac_so(nguon)))
    if not r:
        return None
    kb = _kb(r, "meo", "MONEY TIP")
    kb["mo_ta_y"] = {"y": cd["y_chinh"], "vi_du": cd["vi_du"], "can_than": cd.get("can_than", ""), "ma": cd["ma"]}
    return kb


def viet_tin(cfg: dict, tin: dict, van_ban: str) -> dict | None:
    """Kịch bản tin tài chính; `van_ban` là chữ các bài nguồn đã gộp."""
    prompt = f"""Write a 20 to 40 second YouTube Short about today's money news. Use ONLY facts from the sources below.
Headline: {tin['tieu_de']}

Rules:
- 4 to 6 sentences, 45 to 100 words in total. Sentence 1 is a short question that hooks the viewer.
- Say what happened, then what it means for an ordinary American's money, using the word "you". Then what to watch next.
- Every number, name and date must appear in the sources. Keep the same level of certainty: a proposal, forecast or estimate is not a done deal.
- Give no advice to buy or sell any investment.
- Sentence 2 must use {{"type": "headline", "text": "<the news in max 12 words>", "tag": "MONEY NEWS"}}.
{_HINH_MAU}

Return JSON:
{{"title": "<YouTube title, max 70 characters>",
  "title_lines": ["<2 or 3 short uppercase lines, max 18 letters each>"],
  "thumb": "<max 4 words>",
  "sentences": [{{"say": "...", "show": {{}}}}, {{"say": "...", "show": {{...}}}}]}}

SOURCES:
{van_ban[:4500]}"""
    r = _goi(cfg, prompt, "tin", nguon=van_ban)
    if not r:
        return None
    kb = _kb(r, "tin", "MONEY NEWS")
    kb["mo_ta_y"] = {"tin": tin["tieu_de"], "nguon": sorted({x["nguon"] for x in tin.get("cum", [tin])})}
    return kb
