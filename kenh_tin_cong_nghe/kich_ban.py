"""Viết kịch bản bằng Ollama (kenh_chung.ollama) + tự kiểm (kenh_chung.kiem_dinh) với văn bản bài nguồn.

Cấu trúc: chuyện gì xảy ra -> bối cảnh -> tin này ảnh hưởng gì đến người xem -> điều gì tiếp theo.
Kịch bản trả về (dict): {"title","thumb_words","key_number","media_queries","hook","what_happened",
"why_it_matters","context","what_next"} - các mục từ "hook" đến "what_next" là danh sách câu.
"""
from __future__ import annotations

import logging
import re

from kenh_chung import kiem_dinh, ollama

from . import loc_tin

log = logging.getLogger("kenh_tin_cong_nghe.kich_ban")

MUC = ("hook", "what_happened", "context", "why_it_matters", "what_next")

# Kiểu mở đầu: xoay vòng giữa các video để không lặp một khuôn
MO_DAU = [
    "Open with the most surprising concrete detail from the source, stated plainly in one sentence.",
    "Open with a short question a normal user would ask about this news.",
    "Open with a contrast between what people expect from this company or product and what actually happened.",
    "Open by naming who is affected and what changes for them.",
    "Open with the single biggest number from the source, then say what it measures.",
]

HE_THONG = (
    "You write narration for a YouTube channel that explains AI and technology news to ordinary people. You are clear, calm and a little skeptical of marketing. "
    "STRICT RULES: (1) Use ONLY facts stated in the SOURCES. Never add numbers, dates, names, products or companies that are not written there. "
    "(2) Keep the same level of certainty as the sources: if they say reportedly, alleged, claims, plans or could, say so too. Attribute claims about a product to the company that makes them. "
    "(3) Write everything in your own words. Never copy a sentence or a long phrase from the sources. "
    "(4) Spoken English for the ear: short sentences, at most 24 words, everyday words, explain any jargon in a few words, no lists, no emojis, no stage directions. "
    "(5) Do not mention that you are an AI, do not say 'the article' or 'the source', and do not name the news websites. "
    "(6) No hype words such as revolutionary, game-changing, groundbreaking, unprecedented. No insults or opinions about real people. Reply with JSON only."
)

SCHEMA = (
    '{"title": "<specific headline in sentence case, max 80 characters, says exactly what happened and to whom>", '
    '"thumb_words": "<2 to 4 punchy words for the thumbnail, taken from the sources>", '
    '"key_number": "<one short figure from the sources such as \\"$2 billion\\", or empty string>", '
    '"hook": ["<opening sentence>"], "what_happened": ["<sentences>"], '
    '"context": ["<sentences with background from the sources, or what a technical term means>"], '
    '"why_it_matters": ["<sentences that speak to the viewer as you: what this changes for people who use the product, their money, their privacy, their work or their kids, and what they can check or do. Use may or could when it is a consequence rather than a stated fact>"], '
    '"what_next": ["<what happens next, only if the sources say so>"]}'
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
    ra = {"title": str(kb.get("title", "")).strip().strip('"'), "thumb_words": "" if "," in str(kb.get("thumb_words", "")) else " ".join(str(kb.get("thumb_words", "")).split()[:5]),      # liệt kê từ khoá thì bỏ, dùng tiêu đề
          "key_number": str(kb.get("key_number", "") or "").strip()}
    for m in MUC:
        v = kb.get(m) or []
        if isinstance(v, str):
            v = re.split(r"(?<=[.!?])\s+", v)
        v = [re.sub(r"\s+", " ", x).strip() for c in v for x in re.split(r"(?<=[.!?])(?<![A-Z]\.)\s+(?=[A-Z])", str(c)) if x.strip()]   # mỗi phần tử đúng một câu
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
        "dai": "one chapter of a longer tech news roundup of about {n} words in total",
    }[loai].format(n=so_tu)
    p = [f"Write {cau_truc}, on this one story. Structure, in this order: "
         "hook (one sentence) -> what_happened -> context -> why_it_matters (talk to the viewer as 'you') -> what_next. "
         f"{mo_dau} ",
         "Length plan (sentences per section, each sentence about 13 words): " +
         ", ".join(f"{k} {v}" for k, v in ke_hoach_cau(so_tu).items()) + f". Total about {so_tu} words.",
         "Do NOT end with a goodbye or a call to action; the channel adds that itself.",
         f"Today's story headline: {tin['tieu_de']}",
         "IMPORTANT: this story is an allegation, a proposal or an investigation. Nobody has been fined or found guilty. Always say who alleges it or asks for it."
         if chua_phan_xu(tin, van_ban) else "Keep the order of events exactly as in the sources.",
         "SOURCES (the only allowed facts):\n\"\"\"\n" + van_ban[:3800 if loai == "short" else 5200] + "\n\"\"\"",
         "Return JSON exactly in this shape: " + SCHEMA]
    if loi:
        p.append("YOUR PREVIOUS ATTEMPT WAS REJECTED by a fact check. " + loi +
                 " Rewrite the whole script and remove or replace every flagged item with facts that are in the source article.")
        if cu:
            p.append("Previous attempt (for reference): " + " ".join(cau_cua(cu))[:1500])
    return "\n\n".join(p)


def ghep_nguon(cac_bai: list[dict]) -> str:
    """Nguồn đưa cho mô hình: bài chính dài hơn, các bài sau ngắn hơn. Tên báo chỉ để phân biệt, kịch bản không nhắc tới."""
    han = [5200, 2000, 1300] if len(cac_bai) > 1 else [8000]
    return "\n\n".join(f"[Source {i}]\n{b['chu'][:h]}" for i, (b, h) in enumerate(zip(cac_bai, han), 1))


def cau_chep(kb: dict, van_ban: str, n: int = 11) -> str:
    """Cụm >= `n` từ liền nhau chép nguyên từ bài nguồn ("" nếu không có)."""
    def tu(s):
        return re.findall(r"[a-z0-9']+", s.lower().replace("’", "'"))
    v = tu(van_ban)
    co = {tuple(v[i:i + n]) for i in range(len(v) - n + 1)}
    for c in cau_cua(kb):
        t = tu(c)
        for i in range(len(t) - n + 1):
            if tuple(t[i:i + n]) in co:
                return " ".join(t[i:i + n])
    return ""


_TIEN_TAT = {"K": "thousand", "M": "million", "B": "billion", "T": "trillion"}


def _viet_ro_so(s: str) -> str:
    """$200M -> $200 million, để bộ dò và giọng đọc đều hiểu."""
    return re.sub(r"(?<=\d)\s?([KMBT])\b(?!\w)", lambda m: " " + _TIEN_TAT[m[1]], s) if "$" in s or "€" in s else s


def _do_du_kien(x, van_ban: str, cho_phep: tuple = ()):
    """kiem_dinh.kiem_tra_du_kien, bỏ qua các ký hiệu kiểu 3D, 5G, 4K, GPT-5 vốn có sẵn trong nguồn."""
    ky_hieu = sorted(set(re.findall(r"\b(?:\d+[A-Z]{1,2}|[A-Za-z]+-?\d[\w.]*)\b", van_ban)), key=len, reverse=True)[:200]
    mau = re.compile(r"\b(" + "|".join(map(re.escape, ky_hieu)) + r")\b") if ky_hieu else None

    def bo(v):
        if isinstance(v, dict):
            return {k: bo(y) for k, y in v.items()}
        if isinstance(v, (list, tuple)):
            return [bo(y) for y in v]
        v = _viet_ro_so(str(v))
        return mau.sub("", v) if mau else v
    loi = list(kiem_dinh.kiem_tra_du_kien(bo(x), _viet_ro_so(van_ban), cho_phep))
    chu = " ".join(map(str, x.values())) if isinstance(x, dict) else " ".join(map(str, x))
    co = {m.lower() for m in loc_tin._LON.findall(van_ban)}      # tên hãng đứng đầu câu, bộ dò chung không thấy
    return loi + [{"loai": "ten", "gia_tri": m, "cau": chu[:120]} for m in dict.fromkeys(loc_tin._LON.findall(chu)) if m.lower() not in co]


def don_tieu_de(kb: dict, van_ban: str, cho_phep: tuple = ()) -> dict:
    """Tiêu đề, chữ thumbnail và con số: sai thì sửa riêng chỗ đó, không bỏ cả kịch bản đúng."""
    kb = {**kb, "title": _viet_ro_so(kb["title"]), **{m: [_viet_ro_so(c) for c in kb[m]] for m in MUC}}
    thuong = set(re.findall(r"\b[a-z]{2,}\b", van_ban)) | set("a an the and or of in on at to for from with by as is are be get gets got hit hits new over under after may could its it dept just".split())
    tu = kb["title"].split()                       # Viết Hoa Mỗi Chữ -> viết hoa kiểu câu, giữ tên riêng
    kb["title"] = " ".join([tu[0]] + [w.lower() if re.sub(r"\W", "", w).lower() in thuong and w[:1].isupper() and not w.isupper() else w for w in tu[1:]])
    if _do_du_kien([kb["title"]], van_ban, cho_phep):
        c = next((c for c in kb["what_happened"] + kb["hook"] if not _do_du_kien([c], van_ban, cho_phep)), "")
        if c:
            kb["title"] = (c if len(c) <= 80 else c[:80].rsplit(" ", 1)[0]).rstrip(".,;:")
    if kb["thumb_words"] and _do_du_kien([kb["thumb_words"].lower()], van_ban, cho_phep):
        kb["thumb_words"] = ""
    if kb["key_number"] and _do_du_kien([kb["key_number"]], van_ban, cho_phep):
        kb["key_number"] = ""
    return kb


_DANG_CAO_BUOC = re.compile(r"\b(seek(s|ing)?|alleg\w+|accus\w+|proposed|complaint|lawsuit|su(es|ed|ing)|charges that|investigat\w+|suspected)\b", re.I)
_DA_XONG = re.compile(r"\b(fined|convicted|guilty|ruled|rules|settles|settled|agrees|agreed|sentenced)\b", re.I)
_KET_TOI = re.compile(r"\b(fines?|fined|penalt\w+|punish\w+|violat\w+|br(oke|eaks?|eaking|oken)|ignor\w+|illegal\w*|unlawful\w*|guilty|abus\w+|stole|lied|misled|cheat\w*|fail(s|ed)|"
                      r"expos(ed|ing)|harm(s|ed|ing)?|smuggl\w+|secretly|without (telling|asking|notifying|consent|parents))\b", re.I)
_GAN_NGUOI_NOI = re.compile(r"\b(reportedly|alleg\w+|accus\w+|claims?|claimed|says|said|propos\w+|would|could|may|might|if|lawsuit|complaint|according|ask(s|ed|ing)?|seek(s|ing)?|wants?|demand\w*|suspect\w*)\b", re.I)


def chua_phan_xu(tin: dict, van_ban: str) -> bool:
    """Chuyện còn là cáo buộc, đề nghị hoặc điều tra, chưa có kết luận."""
    return bool(_DANG_CAO_BUOC.search(tin["tieu_de"] + " " + van_ban[:700])) and not _DA_XONG.search(tin["tieu_de"])


def cau_ket_toi(c: str) -> bool:
    """Câu nói như thể đã có kết luận (bị phạt, vi phạm...) mà không nêu ai cáo buộc."""
    return bool(_KET_TOI.search(c)) and not _GAN_NGUOI_NOI.search(c)


def sua_tung_cau(cfg: dict, kb: dict, van_ban: str, cho_phep: tuple = (), ket_toi: bool = False) -> dict:
    """Câu nào chép nguyên cụm dài từ bài nguồn, hoặc kết tội khi mới là cáo buộc (`ket_toi`), thì chỉ viết lại câu đó (nhanh hơn viết lại cả bài nhiều lần).
    Viết lại vẫn chép hoặc sai dữ kiện thì bỏ câu, miễn là mục đó còn câu khác."""
    kb = {**kb, **{m: list(kb[m]) for m in MUC}}
    for m in MUC:                         # câu có số hoặc tên không có trong nguồn: bỏ riêng câu đó
        for c in list(kb[m]):
            if len(kb[m]) > 1 and _do_du_kien([c], van_ban, cho_phep):
                kb[m].remove(c)
    xau = [(m, c) for m in MUC for c in kb[m] if cau_chep({m: [c]}, van_ban) or ket_toi and cau_ket_toi(c)]
    if not xau:
        return kb
    try:
        r = ollama.sinh_json(cfg, "Rewrite each numbered sentence for a spoken tech news video. Keep every fact, number, name and the same level of certainty, "
                             "but change the sentence structure and wording completely, so that no run of 6 words stays the same. At most 22 words each.\n" +
                             "\n".join(f"{i}. {c}" + (" [This is only an allegation or a proposal, nothing is decided. Say who alleges or asks for it.]" if ket_toi and cau_ket_toi(c) else "")
                                       for i, (_, c) in enumerate(xau, 1)) +
                             '\nReturn JSON: {"sentences": ["<one rewritten sentence per input, same order>"]}', HE_THONG, toi_da_token=60 * len(xau) + 60)
        moi = [str(x).strip() for x in (r.get("sentences") or [])]
    except (ValueError, AttributeError):
        moi = []
    moi += [""] * (len(xau) - len(moi))
    ra = {**kb, **{m: list(kb[m]) for m in MUC}}
    for (m, c), n in zip(xau, moi):
        n = re.sub(r"^\d+[.)]\s*", "", n)
        i = ra[m].index(c)
        if len(n.split()) >= 4 and not cau_chep({m: [n]}, van_ban) and not (ket_toi and cau_ket_toi(n)) and not _do_du_kien([n], van_ban, cho_phep):
            ra[m][i] = n
        elif len(ra[m]) > 1:
            ra[m].pop(i)
    return ra


_CHUA_CHAC = re.compile(r"\b(reportedly|alleged(ly)?|accus(ed|es|ing)|rumou?rs?|sources? (say|said)|according to people|is said to|proposed|plans? to|lawsuit|claims?)\b", re.I)
_RAO = re.compile(r"\b(reportedly|reports?|alleg\w+|accus\w+|rumou?r\w*|claims?|claimed|says?|said|propos\w+|plans?|planned|could|may|might|would|if|lawsuit|according)\b", re.I)
_THOI_PHONG = re.compile(r"\b(revolutionary|game.?chang\w+|groundbreaking|unprecedented|mind.?blowing|stunning|insane)\b", re.I)
_NHAC_NGUON = re.compile(r"\b(the article|the sources?|source \d|techcrunch|the verge|ars technica|engadget|wired|the register|bleepingcomputer|securityweek|hacker news|zdnet)\b", re.I)


def loi_van(kb: dict, tin: dict, van_ban: str) -> str:
    """Lỗi về cách viết mà bộ dò số và tên không thấy; "" nếu đạt."""
    chu = " ".join(cau_cua(kb)) + " " + kb["title"]
    if c := cau_chep(kb, van_ban):
        return f'The script copied this phrase word for word: "{c}". Say it in your own words.'
    if _CHUA_CHAC.search(tin["tieu_de"]) and not _RAO.search(" ".join(kb["hook"] + kb["what_happened"]) + " " + kb["title"]):
        return "The sources present this as a claim or a plan, but the script states it as a settled fact. Keep words such as reportedly, alleges, plans or says."
    if chua_phan_xu(tin, van_ban):
        for c in cau_cua(kb) + [kb["title"]]:
            if cau_ket_toi(c):
                return f'Nothing has been decided in this story. The sentence "{c}" states an allegation or a proposed penalty as a fact. Say who alleges it or asks for it.'
    if m := _THOI_PHONG.search(chu):
        return f"Remove the hype word '{m[0]}'."
    if m := _NHAC_NGUON.search(chu):
        return f"Do not mention '{m[0]}'."
    if not re.search(r"\byou('re|r|rs|'ll)?\b", " ".join(kb["why_it_matters"]), re.I):
        return "why_it_matters must speak to the viewer directly with the word you and say what changes for them."
    return ""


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
        for _ in range(2):                # lượt hai cho câu duy nhất của một mục mà lượt đầu viết lại chưa đạt
            kb = sua_tung_cau(cfg, kb, van_ban, cho_phep, chua_phan_xu(tin, van_ban))
        kb = don_tieu_de(kb, van_ban, cho_phep)
        n = dem_tu(kb)
        lo, hi = (cfg["short"]["tu_toi_thieu"], cfg["short"]["tu_toi_da"]) if loai == "short" else (int(so_tu * 0.18), int(so_tu * 1.5))   # mô hình 7B hay viết ngắn; ngắn mà đúng tốt hơn viết lại nhiều lần
        loi = _do_du_kien({"tieu_de": kb["title"], "thumb": kb["thumb_words"].lower(), "kb": cau_cua(kb),
                                          "so": kb["key_number"]}, van_ban, cho_phep)
        if loi:
            log.warning("Kịch bản '%s' lần %d sai dữ kiện: %s", tin["tieu_de"][:50], lan + 1, kiem_dinh.tom_tat_loi(loi))
            loi_txt, cu = kiem_dinh.tom_tat_loi(loi), kb
            continue
        if lv := loi_van(kb, tin, van_ban):
            log.warning("Kịch bản '%s' lần %d: %s", tin["tieu_de"][:50], lan + 1, lv)
            loi_txt, cu = lv, kb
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
    p = (f"Write the opening and closing narration for today's AI and tech news roundup ({ngay_chu}) on the channel "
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
        loi = _do_du_kien(md + ket, van_ban, cho_phep)
        if not loi:
            return {"mo_dau": md[:3], "ket": ket[:2]}
        loi_txt = "Rejected by fact check. " + kiem_dinh.tom_tat_loi(loi)
    return None


def khung_du_phong(cfg: dict, ngay_chu: str, so_tin: int) -> dict:
    """Mở đầu và kết viết sẵn, dùng khi mô hình viết hỏng: video không bị bỏ chỉ vì hai câu chào."""
    chu = {2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six"}.get(so_tin, "The top")
    return {"mo_dau": [f"Here is the tech news worth your time on {ngay_chu}.", f"{chu} stories today, and what each one means for you."],
            "ket": ["That is the roundup for today.", "Subscribe, and I will see you tomorrow."]}
