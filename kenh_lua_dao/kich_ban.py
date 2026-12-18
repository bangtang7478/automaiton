"""Viết kịch bản bằng Ollama (kenh_chung.ollama) rồi tự kiểm (kenh_chung.kiem_dinh) với văn bản trang nguồn chính thống.

Bản dài (6-8 phút) có các mục: hook -> tin nhắn lừa minh hoạ + dấu hiệu (red flags) -> câu chuyện diễn ra thế nào (+ sơ đồ dòng tiền)
-> vì sao người ta mắc -> cách tự bảo vệ từng bước -> lỡ bị thì làm gì -> kết. Khối "báo cáo ở đâu" là văn bản cố định trong code
(reportfraud.ftc.gov, ic3.gov...), không để mô hình tự viết địa chỉ.

kb dài: {"title","thumb_words","kenh","nguoi_gui","tieu_email","tin_mau":[đoạn],"co_do":[{"cum","nhan","say":[câu]}],"dong_tien":[nhãn],
"hook":[câu],"story":[câu],"why":[{"nhan","say":[câu]}],"protect":[{"nhan","say":[câu]}],"if_hit":[{"nhan","say":[câu]}],"recap":[câu]}
kb short: {"title","thumb_words","hook":[câu],"how":[câu],"co_do":[{"cum","nhan","say":[câu]}],"tip":[câu]} (dùng tin_mau của kb dài)
Không nêu tên công ty thật là kẻ lừa: tin giả lập chỉ dùng tên chung ("Your Bank", "Package Delivery").
"""
from __future__ import annotations

import logging
import re

from kenh_chung import kiem_dinh, ollama

log = logging.getLogger("kenh_lua_dao.kich_ban")

KENH_TIN = ("sms", "email", "call", "web", "social", "mail")        # "mail" = thư giấy/bưu thiếp; khi dựng hiển thị như email

BAO_CAO = [
    {"noi": "reportfraud.ftc.gov", "nhan": "Report it to the FTC",
     "say": ["Report it to the Federal Trade Commission at report fraud dot F T C dot gov.",
             "Reports help investigators spot patterns and warn other people."]},
    {"noi": "ic3.gov", "nhan": "Online crime: FBI IC3",
     "say": ["If money was sent online, also file a complaint with the F B I's Internet Crime Complaint Center at I C 3 dot gov."]},
    {"noi": "Your bank or card company", "nhan": "Call the number on your card",
     "say": ["If you paid by card, bank transfer or app, call your bank or card company right away, using the number on the back of your card, and ask whether the payment can be stopped."]},
    {"noi": "identitytheft.gov", "nhan": "If your identity was used",
     "say": ["If you shared personal details, visit identity theft dot gov to get a recovery plan, and consider a free credit freeze."]},
    {"noi": "Forward spam texts to 7726", "nhan": "Texts: forward, then delete",
     "say": ["If it came as a text, forward it to 7 7 2 6, which spells spam on a keypad, and then delete it."]},
]
MO_BAO_CAO = ["Here is where to report it."]
KET_DAI = ["That is the walkthrough. If it helped, share it with one person who might get this message.",
           "Stay calm, stay skeptical, and take a moment before you click, call or pay."]

# Tên công ty thật không được đóng vai kẻ lừa (tin giả lập dùng tên chung). Tên cơ quan nhà nước được phép (kẻ lừa giả danh họ).
CAM_THUONG_HIEU = re.compile(
    r"\b(amazon|usps|fedex|ups|dhl|paypal|venmo|zelle|cash ?app|apple|google|microsoft|walmart|target|costco|netflix|facebook|instagram|whatsapp|telegram|tiktok|"
    r"chase|wells fargo|bank of america|citi(bank)?|capital one|discover|american express|visa|mastercard|e-?zpass|sunpass|geico|state farm|"
    r"coinbase|binance|robinhood|norton|mcafee|geek squad|best buy|home depot|lowe'?s|ebay|etsy|craigslist|uber|lyft|airbnb|booking\.com|expedia|"
    r"verizon|at&t|t-mobile|comcast|xfinity|spectrum|openai|chatgpt|whatsapp|snapchat|tinder|match\.com|zoom|dropbox|icloud|onedrive)\b", re.I)
CAM_GIAT_GAN = re.compile(r"\b(shocking|unbelievable|you won'?t believe|terrifying|horrifying|devastating|nightmare|panic|you are doomed|everyone is being)\b", re.I)
CHO_PHEP = ("Your Bank", "Package Delivery", "Federal Trade Commission", "FTC", "FBI", "Internet Crime Complaint Center", "IC3", "CISA", "CFPB",
            "Scam Check", "Red", "Flag", "Text", "Email", "Subject", "Stay", "Report", "Call", "Don", "Here", "The", "That", "This", "Never",
            "Social Security Administration", "Internal Revenue Service", "IRS", "Medicare", "SSA")

HE_THONG = (
    "You write narration for a calm, helpful YouTube channel that teaches ordinary Americans how to recognize and avoid scams. "
    "Tone: steady, practical, respectful, never scary or sensational. Speak to the viewer as 'you'. "
    "STRICT RULES: (1) Use ONLY facts, numbers, dates, names and advice that appear in the SOURCE text. Do not add statistics, dollar amounts, laws or agency names that are not in it. "
    "(2) Write in your own words; never copy a sentence from the source. "
    "(3) Spoken English for the ear: short sentences of at most 22 words, everyday words, no lists inside sentences, no emojis, no stage directions. "
    "(4) NEVER name a real company or brand as the sender or the scammer. Fake messages use generic names only, such as 'Your Bank', 'Package Delivery', 'Toll Service', 'Account Support'. "
    "Government agencies may be named only when the source says scammers pretend to be them. "
    "(5) Do not mention that you are an AI, and do not say 'the article' or 'the source'. No hype or fear words. Reply with JSON only."
)

SCHEMA_KHUNG = (
    '{"title": "<specific, calm headline in sentence case, max 70 characters, names the scam and what to do, e.g. \\"The unpaid toll text: how to spot it and what to do\\">", '
    '"thumb_words": "<3 or 4 punchy words for the thumbnail, such as \\"DON\'T PAY THAT TEXT\\">", '
    '"channel": "<one of: sms, email, call, web, social, the channel where this scam usually reaches people>", '
    '"sender": "<generic sender name, max 22 characters, for example Toll Service or Your Bank>", '
    '"subject": "<email subject line or empty string>", '
    '"message": ["<the made-up scam message in 2 to 4 short paragraphs or lines. For a call, write what the caller says in 2 to 3 short lines. Generic names only. No digits unless the source has them. Use a placeholder like [link] instead of a real address.>"], '
    '"red_flags": [{"quote": "<EXACT words copied from the message, 2 to 8 words>", "label": "<2 to 4 word label>", "say": ["<one or two sentences that explain why this is a warning sign, based on the source>"]}], '
    '"hook": ["<1 or 2 calm opening sentences that describe the scam situation the viewer might be in right now>"]}'
)

SCHEMA_CORPO = (
    '{"story": ["<10 to 12 sentences telling how this scam usually unfolds, step by step, from the first contact to the loss of money or data>"], '
    '"money_flow": ["<3 or 4 very short labels, max 4 words each, for the stages, for example: Text arrives, Fake page opens, Card details typed, Money gone>"], '
    '"why": [{"label": "<1 or 2 words, for example Urgency, Fear, Trust>", "say": ["<2 or 3 sentences on the human reason this works>"]}], '
    '"protect": [{"label": "<2 to 5 word action, imperative>", "say": ["<2 sentences: what to do and why it helps>"]}], '
    '"if_hit": [{"label": "<2 to 5 word action, imperative>", "say": ["<1 or 2 sentences>"]}], '
    '"recap": ["<1 sentence that sums up the single most useful habit>"]}'
)

SCHEMA_SHORT = (
    '{"title": "<calm headline max 70 characters>", "thumb_words": "<3 or 4 punchy words>", '
    '"hook": ["<1 sentence that makes a viewer recognize the situation>"], '
    '"how": ["<2 sentences: how the scam works>"], '
    '"tip": ["<2 sentences: the most useful thing to do, and what NOT to do>"], '
    '"tip_labels": ["<2 short imperative labels, max 5 words each, one per tip sentence>"]}'
)


def dem_tu(x) -> int:
    if isinstance(x, (list, tuple)):
        x = " ".join(map(str, x))
    return len(re.findall(r"[\w'’.-]+", str(x or "")))


def _cau(v) -> list[str]:
    """Danh sách câu từ chuỗi hoặc list (mỗi phần tử một câu)."""
    if isinstance(v, str):
        v = [v]
    ra = []
    for c in v or []:
        for x in re.split(r"(?<=[.!?])(?<![A-Z]\.)\s+(?=[A-Z\"'])", re.sub(r"\s+", " ", str(c)).strip()):
            x = x.strip()
            if x:
                ra.append(x)
    return ra


def _chuoi(x, toi_da: int = 80) -> str:
    return re.sub(r"[<>*_#`{}\\]+", "", re.sub(r"\s+", " ", str(x or ""))).strip(" \"'")[:toi_da]


def _muc(ds, kc_nhan: str = "label") -> list[dict]:
    ra = []
    for m in ds or []:
        if isinstance(m, dict):
            say = _cau(m.get("say"))
            if say:
                ra.append({"nhan": _chuoi(m.get(kc_nhan) or m.get("nhan"), 40), "say": say})
    return ra


def chuan_khung(r: dict) -> dict:
    """Chuẩn hoá phần khung; ném ValueError nếu thiếu."""
    if not isinstance(r, dict):
        raise ValueError("không phải dict")
    msg = [re.sub(r"\s+", " ", str(p)).strip() for p in (r.get("message") or []) if str(p).strip()]
    cd = []
    for f in r.get("red_flags") or []:
        if isinstance(f, dict) and f.get("quote"):
            cd.append({"cum": _chuoi(f["quote"], 90), "nhan": _chuoi(f.get("label"), 40), "say": _cau(f.get("say"))})
    kenh = _chuoi(r.get("channel"), 10).lower()
    out = {"title": _chuoi(r.get("title"), 90), "thumb_words": " ".join(_chuoi(r.get("thumb_words"), 60).split()[:4]),
           "kenh": ("email" if kenh == "mail" else kenh) if kenh in KENH_TIN else "sms", "nguoi_gui": _chuoi(r.get("sender"), 24) or "Unknown sender",
           "tieu_email": _chuoi(r.get("subject"), 70), "tin_mau": msg, "co_do": cd, "hook": _cau(r.get("hook"))[:2]}
    if not out["title"] or not msg or not cd or not out["hook"]:
        raise ValueError("thiếu title/message/red_flags/hook")
    return out


def chuan_corpo(r: dict) -> dict:
    if not isinstance(r, dict):
        raise ValueError("không phải dict")
    out = {"story": _cau(r.get("story")), "dong_tien": [_chuoi(x, 28) for x in (r.get("money_flow") or []) if str(x).strip()][:4],
           "why": _muc(r.get("why"))[:4], "protect": _muc(r.get("protect"))[:7], "if_hit": _muc(r.get("if_hit"))[:4], "recap": _cau(r.get("recap"))[:2]}
    if not out["story"] or not out["why"] or not out["protect"]:
        raise ValueError("thiếu story/why/protect")
    return out


def chuan_short(r: dict) -> dict:
    if not isinstance(r, dict):
        raise ValueError("không phải dict")
    out = {"title": _chuoi(r.get("title"), 90), "thumb_words": " ".join(_chuoi(r.get("thumb_words"), 60).split()[:4]),
           "hook": _cau(r.get("hook"))[:2], "how": _cau(r.get("how"))[:3], "tip": _cau(r.get("tip"))[:3],
           "tip_nhan": [_chuoi(x, 36) for x in (r.get("tip_labels") or []) if str(x).strip()][:3]}
    if not out["hook"] or not out["how"] or not out["tip"]:
        raise ValueError("thiếu hook/how/tip")
    return out


def moi_cau(kb: dict) -> list[str]:
    """Mọi câu lời đọc theo thứ tự (không gồm khối báo cáo cố định)."""
    ra = list(kb.get("hook", []))
    for f in kb.get("co_do", []):
        ra += f["say"]
    ra += kb.get("story", [])
    for m in ("why", "protect", "if_hit"):
        for x in kb.get(m, []):
            ra += x["say"]
    ra += kb.get("recap", []) + kb.get("how", []) + kb.get("tip", [])
    return ra


def moi_chu(kb: dict) -> list[str]:
    """Mọi chuỗi cần kiểm định dữ kiện: lời đọc, tin giả lập, nhãn."""
    ra = moi_cau(kb) + list(kb.get("tin_mau", [])) + [kb.get("title", ""), kb.get("tieu_email", ""), kb.get("nguoi_gui", "")]
    ra += [f["nhan"] for f in kb.get("co_do", [])] + [x["nhan"] for m in ("why", "protect", "if_hit") for x in kb.get(m, [])] + list(kb.get("dong_tien", []))
    return [x for x in ra if x]


def kiem(kb: dict, nguon: str, loai: str, cho_phep=()) -> str | None:
    """Lỗi đầu tiên (câu tiếng Anh gửi lại cho mô hình) hoặc None nếu đạt."""
    chu = " ".join(moi_chu(kb))
    if m := CAM_THUONG_HIEU.search(chu):
        return f'do not name the real brand "{m[0]}". Use a generic name such as "Your Bank" or "Package Delivery"'
    if m := CAM_GIAT_GAN.search(chu):
        return f'remove the sensational word "{m[0]}". Keep a calm, practical tone'
    for c in moi_cau(kb):
        if dem_tu(c) > 30:
            return f'this sentence is too long, split it: "{c[:80]}..."'
        if re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", c):
            return "no emojis"
    for f in kb.get("co_do", []):
        if f["cum"].lower() not in " ".join(kb.get("tin_mau", [])).lower():
            return f'the red flag quote "{f["cum"]}" must be copied exactly from the message'
        if not f["say"]:
            return "every red flag needs an explanation"
    if loai in ("khung", "dai"):
        if not 3 <= len(kb["co_do"]) <= 5:
            return "write 3 to 5 red flags"
    if loai == "dai":
        if len(kb["dong_tien"]) < 3:
            return "money_flow needs 3 or 4 short stage labels"
        if len(kb["story"]) < 7:
            return "the story needs at least 8 sentences"
        if len(kb["why"]) < 3 or len(kb["protect"]) < 4:
            return "write at least 3 reasons in why and at least 5 steps in protect"
        if len(kb["if_hit"]) < 2:
            return "if_hit needs at least 2 steps for someone who already responded"
    else:
        if not 1 <= len(kb["co_do"]) <= 3:
            return "keep 1 to 3 red flags for the Short"
    tu_tin = re.findall(r"[A-Za-z][\w'’-]*", " ".join([*kb.get("tin_mau", []), kb.get("tieu_email", ""), kb.get("nguoi_gui", "")]))    # tin giả lập là hư cấu: tên chung trong đó được miễn
    loi = kiem_dinh.kiem_tra_du_kien(moi_chu(kb), nguon, tuple(cho_phep) + CHO_PHEP + tuple(tu_tin))
    if loi:
        return "these facts are not in the source text, remove or replace them with facts from the source: " + kiem_dinh.tom_tat_loi(loi)[:300]
    return None


def _prompt_khung(cd: dict, nguon: str, loi: str = "") -> str:
    p = [f"Topic of today's video: {cd['ten']}. Usual channel: {cd.get('kenh', 'sms')}.",
         "Task: invent ONE realistic but fictional example of this scam message (generic sender name, no real brands, no real web address), mark the 3 to 4 words or phrases in it "
         "that are warning signs according to the SOURCE, and explain each one. Then write a calm hook for the opening.",
         "SOURCE (the only allowed facts):\n\"\"\"\n" + nguon[:6500] + "\n\"\"\"",
         "Return JSON exactly in this shape: " + SCHEMA_KHUNG]
    if loi:
        p.append("YOUR PREVIOUS ATTEMPT WAS REJECTED: " + loi + ". Fix it and answer again with the whole JSON.")
    return "\n\n".join(p)


def _prompt_corpo(cd: dict, khung: dict, nguon: str, so_tu: int, loi: str = "") -> str:
    p = [f"Topic of today's video: {cd['ten']}. Title: {khung['title']}.",
         "The viewer has already seen this made-up example message:\n" + "\n".join(khung["tin_mau"]),
         "Now write the rest of a 6 to 8 minute narration. Sections: story (how the scam unfolds), money_flow (stage labels), why (3 reasons people fall for it, e.g. urgency, fear, trust), "
         "protect (5 or 6 practical steps to protect yourself, each with a short imperative label), if_hit (2 or 3 steps for someone who already clicked, paid or shared details), recap (one sentence). "
         "Labels must not contain digits. Do NOT say where to report it (the channel adds that part) and do NOT write a goodbye. "
         f"Length: about {so_tu} words in total across all sections, so be thorough and concrete, but only with facts from the source.",
         "SOURCE (the only allowed facts):\n\"\"\"\n" + nguon[:6500] + "\n\"\"\"",
         "Return JSON exactly in this shape: " + SCHEMA_CORPO]
    if loi:
        p.append("YOUR PREVIOUS ATTEMPT WAS REJECTED: " + loi + ". Fix it and answer again with the whole JSON.")
    return "\n\n".join(p)


def _prompt_short(cd: dict, khung: dict, nguon: str, loi: str = "") -> str:
    p = [f"Topic: {cd['ten']}. Write a vertical Short of about 80 words that teases the full video. "
         "Structure: hook (the viewer recognizes the situation) -> how (how the scam works) -> tip (the most useful action, and what not to do). "
         "Do not say where to report it and do not write a goodbye; the channel adds the invitation to the full video.",
         "SOURCE (the only allowed facts):\n\"\"\"\n" + nguon[:4500] + "\n\"\"\"",
         "Return JSON exactly in this shape: " + SCHEMA_SHORT]
    if loi:
        p.append("YOUR PREVIOUS ATTEMPT WAS REJECTED: " + loi + ". Fix it and answer again with the whole JSON.")
    return "\n\n".join(p)


def _goi(cfg: dict, tao_prompt, chuan, kiem_fn, lan: int, toi_da_token: int):
    loi = None
    for _ in range(max(1, lan)):
        try:
            r = chuan(ollama.sinh_json(cfg, tao_prompt(loi or ""), HE_THONG, toi_da_token=toi_da_token))
        except (ValueError, AttributeError, TypeError) as e:
            loi = f"invalid or incomplete JSON ({e})"
            continue
        loi = kiem_fn(r)
        if not loi:
            return r
        log.info("Kịch bản bị từ chối: %s", loi[:160])
    return None


def viet_dai(cfg: dict, cd: dict, nguon: str, cho_phep=()) -> dict | None:
    """Bản dài: khung (tin mẫu + dấu hiệu) rồi phần thân. None nếu kiểm định vẫn sai sau `[tin] so_lan_viet_lai` lần."""
    lan = int(cfg["tin"]["so_lan_viet_lai"]) + 1
    khung = _goi(cfg, lambda l: _prompt_khung(cd, nguon, l), chuan_khung, lambda r: kiem(r, nguon, "khung", cho_phep), lan, 1400)
    if not khung:
        return None
    so_tu = int((cfg["dai"]["tu_toi_thieu"] + cfg["dai"]["tu_toi_da"]) / 2)

    def kiem_than(r):
        gop = {**khung, **r}
        loi = kiem(gop, nguon, "dai", cho_phep)
        if loi:
            return loi
        tong = dem_tu(moi_cau(gop)) + sum(dem_tu(x["say"]) for x in BAO_CAO) + dem_tu(KET_DAI)
        if tong < cfg["dai"]["tu_toi_thieu"] * 0.85:
            return f"the narration has only about {tong} words; write more detail to reach about {so_tu} words, using only facts from the source"
        if tong > cfg["dai"]["tu_toi_da"] * 1.12:
            return f"the narration has about {tong} words; shorten it to about {so_tu} words"
        return None
    than = _goi(cfg, lambda l: _prompt_corpo(cd, khung, nguon, so_tu, l), chuan_corpo, kiem_than, lan, 3200)
    return {**khung, **than} if than else None


def viet_short(cfg: dict, cd: dict, kb_dai: dict, nguon: str, cho_phep=()) -> dict | None:
    """Short hé một phần: dùng tin mẫu và 1-2 dấu hiệu đầu của bản dài."""
    lan = int(cfg["tin"]["so_lan_viet_lai"]) + 1
    co_do = kb_dai["co_do"][:2]

    def kiem_s(r):
        gop = {**r, "co_do": co_do, "tin_mau": kb_dai["tin_mau"]}
        loi = kiem(gop, nguon, "short", cho_phep)
        if loi:
            return loi
        tong = dem_tu(moi_cau(gop)) + dem_tu(cfg["short"]["cau_moi"])
        if tong > cfg["short"]["tu_toi_da"] + dem_tu(co_do and [x for f in co_do for x in f["say"]]):
            return f"the Short has about {tong} words; shorten it"
        return None
    r = _goi(cfg, lambda l: _prompt_short(cd, kb_dai, nguon, l), chuan_short, kiem_s, lan, 700)
    if not r:
        return None
    return {**r, "kenh": kb_dai["kenh"], "nguoi_gui": kb_dai["nguoi_gui"], "tieu_email": kb_dai["tieu_email"], "tin_mau": kb_dai["tin_mau"], "co_do": co_do}
