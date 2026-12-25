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
CAU_KET = {"meo": "The full breakdown is in tomorrow's long video. Follow so you don't miss it.",
           "tin": "The full story is in tomorrow's long video. Follow so you don't miss it."}

HE_THONG = ("You write scripts for short vertical personal finance videos for an American audience. Plain spoken English, short sentences, "
            "warm and direct, no hype. Write every number with digits and symbols, like $400, 7%, 30 years. Reply with JSON only.")

_HINH_MAU_CU = """Each sentence has a "show" object, the animation on screen while it is spoken. Choose one:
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


def _cau_thuong(x: str) -> str:
    """Mô hình nhỏ hay viết TOÀN CHỮ HOA: đổi về chữ thường kiểu câu, giữ $ và số."""
    x = re.sub(r"\s+", " ", str(x)).strip()
    x = re.sub(r"[<>*_#`\[\]{}|\\]+", "", x).strip(" \"'")          # rác định dạng mô hình hay chèn (vd "?>")
    x = re.sub(r"([.!?])[.!?,;:]+$", r"\1", x)
    chu_cai = [ch for ch in x if ch.isalpha()]
    if chu_cai and sum(ch.isupper() for ch in chu_cai) / len(chu_cai) > .6:
        x = x.lower()
        x = re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m[1] + m[2].upper(), x)
        x = re.sub(r"\b(i|ira|irs|401\(k\)|apr|apy|fdic|fed|u\.s\.)\b", lambda m: m[0].upper(), x)
    if x:
        x = x[0].upper() + x[1:]
        if x[-1] not in ".!?":
            x += "."
    return x


def _chuan(r: dict) -> dict:
    cau = [{"say": _cau_thuong(x.get("say", "")), "key": " ".join(str(x.get("key") or "").split()[:3]).upper(), "show": x.get("show") if isinstance(x.get("show"), dict) else {}}
           for x in (r.get("sentences") or []) if isinstance(x, dict) and str(x.get("say", "")).strip()]
    title = _cau_thuong(str(r.get("title", "")).strip())
    if len(title) > 70:
        title = title[:70].rsplit(" ", 1)[0]
    dong = [str(x).strip().upper() for x in (r.get("title_lines") or []) if str(x).strip()][:3]
    if not dong or any(len(x) > 20 for x in dong):
        dong = _chia_tieu_de(cau[0]["say"] if cau else title)
    return {"title": title or (cau[0]["say"][:70] if cau else ""), "title_lines": dong, "thumb": " ".join(str(r.get("thumb", "")).split()[:4]), "sentences": cau}


def _chia_tieu_de(x: str) -> list[str]:
    dong, cur = [], ""
    for tu in x.upper().split():
        if cur and len(cur) + 1 + len(tu) > 18:
            dong.append(cur); cur = tu
        else:
            cur = (cur + " " + tu).strip()
    return (dong + [cur])[:3]


_TOKEN = re.compile(r"\$\d[\d,]*(?:\.\d+)?(?:\s?(?:thousand|million|billion|trillion)\b)?|\d+(?:\.\d+)?%")


def gan_hinh(r: dict, chinh: dict | None = None) -> None:
    """Gắn hình cho từng câu (trừ câu đầu): hình chính soạn sẵn vào câu chứa nhiều số của nó nhất;
    câu có số tiền/phần trăm -> number; còn lại -> word (chữ khoá). Hai câu liền nhau không cùng kiểu."""
    cau = r["sentences"]
    for c in cau:
        c["show"] = {}
    if chinh:
        so_chinh = set(cac_so(json.dumps(chinh)))
        diem = [(len(set(cac_so(c["say"])) & so_chinh), -i, i) for i, c in enumerate(cau) if i]
        if diem:
            cau[max(diem)[2]]["show"] = dict(chinh)
    truoc = "title"
    for i, c in enumerate(cau):
        if not i:
            continue
        if not c["show"]:
            m = _TOKEN.search(c["say"])
            if m and truoc != "number":
                c["show"] = {"type": "number", "value": m[0], "label": c["key"] or ""}
            else:
                tu = c["key"] or " ".join(w for w in re.findall(r"[A-Za-z']+", c["say"]) if len(w) > 3)[:0]
                c["show"] = {"type": "word", "text": tu or " ".join(c["say"].upper().rstrip(".!?").split()[-3:])}
        truoc = c["show"]["type"]


_PHE = re.compile(r"\b(democrat\w*|republican\w*|gop|trump|biden|harris|vance|liberal\w*|conservative\w*)\b", re.I)


def cac_chu_so(van: str) -> list[str]:
    """Các cụm có chữ số trong một dòng chữ trên hình (vd "30 YEARS" -> ["30"])."""
    return re.findall(r"\$?\d[\d,.]*%?", van)


SO_CAU = {"meo": (10, 13), "tin": (9, 12)}
SO_TU = (90, 240)                               # Short ~1 phút: viết 2 lượt (mỗi lượt 6 câu) vì qwen2.5:7b mỗi lượt chỉ viết 50–80 từ


def kiem(r: dict, loai: str, so_duoc_phep: set[float] | None = None, nguon: str | None = None,
         gioi_han: tuple[int, int, int, int] | None = None, can_you: bool = True) -> str | None:
    """Lỗi đầu tiên (câu tiếng Anh để gửi lại cho mô hình) hoặc None nếu đạt. Hình growth được gắn `final`.
    `gioi_han` = (số câu ít nhất, nhiều nhất, số từ ít nhất, nhiều nhất); mặc định là của Short."""
    cau = r["sentences"]
    lo, hi, tu_lo, tu_hi = gioi_han or (*SO_CAU[loai], *SO_TU)
    if not (lo <= len(cau) <= hi):
        return f"write {lo} to {hi} sentences"
    tong = sum(dem_tu(c["say"]) for c in cau)
    if not (tu_lo <= tong <= tu_hi):
        return f"the sentences have {tong} words in total; write longer sentences, 12 to 18 words each"
    for i, c in enumerate(cau):
        if not 3 <= dem_tu(c["say"]) <= 30:
            return f"sentence {i + 1} must be 3 to 26 words"
        if i and c["show"] and (e := _kiem_hinh(c["show"], i)):
            return e
    if not r["title"] or len(r["title"]) > 70:
        return "title must be 1 to 70 characters"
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
        so_hinh += [" ".join(cac_chu_so(str(c["show"].get(k, "")))) for c in cau[1:] for k in ("text", "label") if cac_chu_so(str(c["show"].get(k, "")))]
        toan = " ".join([r["title"]] + [c["say"] for c in cau] + [json.dumps(c["show"], ensure_ascii=False) for c in cau]).lower()
        goc = (nguon or "").lower()
        for tu in ("decade", "century", "double", "triple", "quadruple", "half", "percent"):
            if tu in toan and tu not in goc:
                return f'do not say "{tu}" unless the source says it; use the exact numbers from the source'
        if _PHE.search(toan):
            return "do not name political parties or politicians; say what changes for the viewer's money"
        loi = kiem_dinh.kiem_tra_du_kien([r["title"]] + [c["say"] for c in cau] + so_hinh, viet_ro_so(nguon or ""))       # chữ trên hình chỉ dò số
        if loi:
            return "these facts are not in the sources, remove or fix them: " + kiem_dinh.tom_tat_loi(loi)[:300]
        if can_you and not any(re.search(r"\byou(r)?\b", c["say"], re.I) for c in cau[1:]):
            return "one sentence must tell the viewer what this means for their money, using the word you"
    return None


_TAT = {"K": "thousand", "M": "million", "B": "billion", "T": "trillion"}


def viet_ro_so(s: str) -> str:
    """$200M -> $200 million, để bộ dò và giọng đọc cùng hiểu."""
    return re.sub(r"(?<=\d)\s?([KMBT])\b(?!\w)", lambda m: " " + _TAT[m[1]], s)


def _hai_luot(cfg: dict, prompt, loi: str | None) -> dict:
    """`prompt` là chuỗi (một lượt) hoặc (lượt 1, hàm(lượt 1) -> lượt 2): Short viết 2 nửa rồi ghép cho đủ ~1 phút."""
    them = f"\n\nYour previous answer had a problem: {loi}. Fix it and answer again." if loi else ""
    if isinstance(prompt, str):
        return _chuan(ollama.sinh_json(cfg, prompt + them, HE_THONG, toi_da_token=1800))
    p1, p2 = prompt
    a = _chuan(ollama.sinh_json(cfg, p1 + them, HE_THONG, toi_da_token=1200))
    b = _chuan(ollama.sinh_json(cfg, p2(a) + them, HE_THONG, toi_da_token=1200))
    a["sentences"] += b["sentences"]
    return a


def _goi(cfg: dict, prompt, loai: str, so_duoc_phep=None, nguon=None, lan: int = 3, chinh: dict | None = None, cau_hoi: str = "") -> dict | None:
    loi = None
    for k in range(lan):
        try:
            r = _hai_luot(cfg, prompt, loi)
        except (ValueError, AttributeError, TypeError, KeyError) as e:
            loi = f"invalid JSON ({e})"
            continue
        if r["sentences"] and not r["sentences"][0]["say"].endswith("?") and cau_hoi:
            r["sentences"][0]["say"] = cau_hoi                 # câu mở luôn là câu hỏi
            r["title_lines"] = _chia_tieu_de(cau_hoi)
        gan_hinh(r, chinh)
        if loai == "tin" and len(r["sentences"]) > 1:
            r["sentences"][1]["show"] = {"type": "headline", "text": r["title"], "tag": "MONEY NEWS"}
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


KHUNG_MEO = """{
 "title": "<YouTube title, max 70 characters, curious but honest>",
 "thumb": "<max 4 words>",
 "sentences": [
  {"say": "<1. the question, as a hook, 6 to 12 words, ends with ?>", "key": ""},
  {"say": "<2. why this question matters to ordinary people, 12 to 18 words>", "key": "<2 or 3 words>"},
  {"say": "<3. a short everyday situation: imagine someone facing this, 12 to 18 words>", "key": "<2 or 3 words>"},
  {"say": "<4. start the example with its first number, 12 to 18 words>", "key": "<2 or 3 words>"},
  {"say": "<5. the example's next numbers, 12 to 18 words>", "key": "<2 or 3 words>"},
  {"say": "<6. the surprising result the numbers add up to, 12 to 18 words>", "key": "<2 or 3 words>"}
 ]
}"""

KHUNG_MEO_2 = """{
 "sentences": [
  {"say": "<7. compare with what happens if you do nothing, same numbers, 12 to 18 words>", "key": "<2 or 3 words>"},
  {"say": "<8. why it works, 12 to 18 words>", "key": "<2 or 3 words>"},
  {"say": "<9. CAUTION_OR_TIP, 12 to 18 words>", "key": "<2 or 3 words>"},
  {"say": "<10. how to start small, 12 to 18 words>", "key": "<2 or 3 words>"},
  {"say": "<11. one action the viewer can take today, 12 to 18 words>", "key": "<2 or 3 words>"},
  {"say": "<12. a punchy one-line recap of the idea, 8 to 14 words>", "key": "<2 or 3 words>"}
 ]
}"""


def _de_meo(cd: dict) -> str:
    return f"""Question: {cd['cau_hoi']}
Main idea: {cd['y_chinh']}
Worked example (use ONLY these numbers, written with digits like $400 and 7%): {cd['vi_du']}
Do not cite statistics, studies or surveys. Do not promise returns. Do not name products, brands or investments. No goodbye line."""


def _da_viet(r: dict) -> str:
    return " ".join(c["say"] for c in r["sentences"])


def viet_meo(cfg: dict, cd: dict) -> dict | None:
    """Kịch bản Short mẹo (~1 phút) cho chủ đề `cd` (một mục của chu_de.json), viết 2 nửa."""
    meo = "this caution: " + cd["can_than"] if cd.get("can_than") else "a common mistake to avoid"
    p1 = f"""Write the FIRST HALF of a one-minute YouTube Short about ONE money idea, in normal sentence case (not all capitals).
The opening must hook a scrolling viewer in 2 seconds: a question they have wondered about, then a reason to keep watching.
{_de_meo(cd)}

Fill in every field of this JSON, keep all 6 sentences:
{KHUNG_MEO}"""
    p2 = lambda a: f"""Write the SECOND HALF of the same one-minute YouTube Short, in normal sentence case. Continue naturally; do not repeat the first half.
{_de_meo(cd)}
First half already written: {_da_viet(a)}

Fill in every field of this JSON, keep all 6 sentences:
{KHUNG_MEO_2.replace("CAUTION_OR_TIP", meo)}"""
    nguon = " ".join([cd["cau_hoi"], cd["y_chinh"], cd["vi_du"]])
    r = _goi(cfg, (p1, p2), "meo", set(cac_so(nguon)), chinh=cd.get("hinh_chinh"), cau_hoi=cd["cau_hoi"])
    if not r:
        return None
    kb = _kb(r, "meo", "MONEY TIP")
    kb["mo_ta_y"] = {"y": cd["y_chinh"], "vi_du": cd["vi_du"], "can_than": cd.get("can_than", ""), "ma": cd["ma"]}
    kb["noi_dung"] = _da_viet(r)
    return kb


KHUNG_TIN = """{
 "title": "<the news as a YouTube title, max 70 characters>",
 "thumb": "<max 4 words>",
 "sentences": [
  {"say": "<1. a short question about the news, 6 to 12 words, ends with ?>", "key": ""},
  {"say": "<2. what happened, with the key number, 12 to 18 words>", "key": "<2 or 3 words>"},
  {"say": "<3. who announced it and when, 12 to 18 words>", "key": "<2 or 3 words>"},
  {"say": "<4. more detail from the sources, 12 to 18 words>", "key": "<2 or 3 words>"},
  {"say": "<5. how this compares with before, only numbers from the sources, 12 to 18 words>", "key": "<2 or 3 words>"},
  {"say": "<6. why it happened, 12 to 18 words>", "key": "<2 or 3 words>"}
 ]
}"""

KHUNG_TIN_2 = """{
 "sentences": [
  {"say": "<7. who is affected most, 12 to 18 words>", "key": "<2 or 3 words>"},
  {"say": "<8. what it means for your money, use the word you, 12 to 18 words>", "key": "<2 or 3 words>"},
  {"say": "<9. one practical thing to check or do, no buy or sell advice, 12 to 18 words>", "key": "<2 or 3 words>"},
  {"say": "<10. what to watch next, 12 to 18 words>", "key": "<2 or 3 words>"},
  {"say": "<11. a one-line recap, 8 to 14 words>", "key": "<2 or 3 words>"}
 ]
}"""


def viet_tin(cfg: dict, tin: dict, van_ban: str) -> dict | None:
    """Kịch bản tin tài chính; `van_ban` là chữ các bài nguồn đã gộp."""
    prompt = f"""Write a YouTube Short script about today's money news, in normal sentence case. Use ONLY facts from the sources below.
Headline: {tin['tieu_de']}
Every number, name and date must appear in the sources; write numbers with digits. Keep the same certainty: a proposal or forecast is not a done deal.
Give no advice to buy or sell any investment.

Fill in every field of this JSON, keep all 6 sentences (this is the first half of a one-minute Short):
{KHUNG_TIN}

SOURCES:
{van_ban[:4500]}"""
    p2 = lambda a: f"""Write the SECOND HALF of the same one-minute YouTube Short about today's money news, in normal sentence case. Use ONLY facts from the sources.
First half already written: {_da_viet(a)}
Give no advice to buy or sell any investment. Do not repeat the first half.

Fill in every field of this JSON, keep all 5 sentences:
{KHUNG_TIN_2}

SOURCES:
{van_ban[:4500]}"""
    r = _goi(cfg, (prompt, p2), "tin", nguon=van_ban)
    if not r:
        return None
    kb = _kb(r, "tin", "MONEY NEWS")
    kb["mo_ta_y"] = {"tin": tin["tieu_de"], "nguon": sorted({x["nguon"] for x in tin.get("cum", [tin])})}
    kb["noi_dung"] = _da_viet(r)
    return kb
