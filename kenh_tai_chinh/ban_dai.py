"""Bản dài (~5 phút) cho mỗi Short: cùng chủ đề, diễn giải trọn vẹn theo từng phần.

Short ~1 phút là bản "mồi" hấp dẫn; bản dài là bài học đầy đủ của đúng chủ đề đó. Video dài mỗi ngày ghép
5 bản dài (~25 phút). qwen2.5:7b mỗi lượt chỉ viết được 60–110 từ, nên bản dài viết từng phần (mỗi phần một lượt,
10 câu), mỗi phần kiểm số liệu như Short; phần nào hỏng 3 lần thì bỏ phần đó, còn ít hơn `phan_toi_thieu` phần thì bỏ bản dài
(video dài sẽ dùng Short thay vào).
"""
from __future__ import annotations

import logging

from kenh_chung import ollama

from . import kich_ban as kb_

log = logging.getLogger("kenh_tai_chinh.ban_dai")

PHAN_MEO = [
    ("THE QUESTION", "Open the lesson. Restate the question and paint an everyday situation of an ordinary person facing it "
                     "(use a simple first name like Sam or Maria). Say why it matters and what the viewer will learn."),
    ("THE BIG IDEA", "Explain the main idea in plain words, with one everyday comparison that makes it easy to picture."),
    ("THE MATH", "Walk through the worked example step by step, one number at a time, and say what the numbers add up to."),
    ("THE OTHER PATH", "Show what happens if someone ignores this idea, using the same numbers, and contrast the two outcomes."),
    ("WHY IT WORKS", "Explain why the idea works: the habits and simple logic behind it. No statistics."),
    ("WATCH OUT", "CAUTION Then give two common mistakes people make with this, and what to do instead."),
    ("YOUR NEXT STEP", "Give three concrete steps the viewer can take this week, then recap the whole lesson in one sentence."),
]
PHAN_TIN = [
    ("WHAT HAPPENED", "Say clearly what happened, who announced it and when."),
    ("THE DETAILS", "Give the key numbers and details from the sources, and how they compare with before."),
    ("WHY IT HAPPENED", "Explain the reasons given in the sources, in plain words."),
    ("WHO IT AFFECTS", "Explain who is affected and how, using the word you for the viewer."),
    ("WHAT YOU CAN DO", "Give practical things to check or do, no advice to buy or sell investments, then what to watch next."),
]
SO = ["one", "two", "three", "four", "five", "six", "seven", "eight"]
KHUNG = """{
 "sentences": [
""" + ",\n".join(f'  {{"say": "<sentence {i}, 12 to 20 words>", "key": "<2 or 3 words for the screen>"}}' for i in range(1, 11)) + """
 ]
}"""
GIOI_HAN = (8, 15, 65, 380)          # gồm câu tên phần; 10 câu mô hình viết ~80–120 từ, 7 phần ~5 phút


def _phan(cfg, de: str, ten: str, viec: str, i: int, n: int, da_viet: list[str], loai: str, so_duoc_phep, nguon, chinh, lan: int = 3) -> dict | None:
    truoc = " ".join(da_viet)[-2200:]
    prompt = f"""You are writing part {i} of {n} of a 5-minute YouTube lesson for an American audience, in normal sentence case.
{de}
This part is called "{ten.title()}". In this part: {viec}
Talk to the viewer directly, warm and clear, like a good teacher. Do not greet, do not say goodbye, do not repeat earlier parts.
{('Already said in earlier parts: ' + truoc) if truoc else ''}

Fill in every field of this JSON, keep all 10 sentences. Add new details, examples or reasons in each sentence instead of repeating:
{KHUNG}"""
    loi = None
    for k in range(lan):
        try:
            r = kb_._hai_luot(cfg, prompt, loi)
        except (ValueError, AttributeError, TypeError, KeyError) as e:
            loi = f"invalid JSON ({e})"
            continue
        r["title"] = ten.lower()
        r["sentences"].insert(0, {"say": f"Part {SO[i - 1]}: {ten.lower()}.", "key": "", "show": {}})
        kb_.gan_hinh(r, chinh)
        loi = kb_.kiem(r, loai, so_duoc_phep, nguon, gioi_han=GIOI_HAN, can_you=(loai == "tin" and ten == "WHO IT AFFECTS"))
        if not loi:
            return r
        log.info("Phần %s lần %d chưa đạt: %s", ten, k + 1, loi[:160])
    log.warning("Bỏ phần %s sau %d lần viết: %s", ten, lan, loi)
    return None


def _ra_kb(r: dict, loai: str, i: int, n: int, ten: str, ten_sau: str | None) -> dict:
    cau = [c["say"] for c in r["sentences"]]
    if ten_sau:
        cau.append(f"Next: {ten_sau.lower()}.")
    else:
        cau.append("Follow Money in Order for a new money lesson every day.")
    return {"kieu": "chung", "loai": loai, "nhan_tren": f"PART {i} OF {n}",
            "tieu_de": [{"chu": d, "co": 110, "nhan": j == len(kb_._chia_tieu_de(ten)) - 1} for j, d in enumerate(kb_._chia_tieu_de(ten))],
            "cau": cau, "hinh": [{}] + [c["show"] for c in r["sentences"][1:]] + [{}],
            "ket_chu": f"NEXT: {ten_sau}" if ten_sau else "NEW MONEY LESSON EVERY DAY",
            "ket_nut": "Keep watching" if ten_sau else "Follow", "ten_phan": ten}


def _viet(cfg, de: str, cac_phan, loai: str, so_duoc_phep, nguon, chinh_o: str | None, chinh) -> list[dict] | None:
    xong, da_viet = [], []
    for i, (ten, viec) in enumerate(cac_phan, 1):
        r = _phan(cfg, de, ten, viec, i, len(cac_phan), da_viet, loai, so_duoc_phep, nguon, chinh if ten == chinh_o else None)
        if r:
            xong.append((ten, r)); da_viet.append(" ".join(c["say"] for c in r["sentences"][1:]))
    if len(xong) < cfg["tai_chinh"].get("phan_toi_thieu", 4):
        log.warning("Bản dài chỉ viết được %d/%d phần, bỏ", len(xong), len(cac_phan))
        return None
    n = len(xong)
    for i, (ten, r) in enumerate(xong):                 # đánh số lại nếu có phần bị bỏ
        r["sentences"][0]["say"] = f"Part {SO[i]}: {ten.lower()}."
    return [_ra_kb(r, loai, i + 1, n, ten, xong[i + 1][0] if i + 1 < n else None) for i, (ten, r) in enumerate(xong)]


def viet_dai_meo(cfg, cd: dict, short: dict | None = None) -> list[dict] | None:
    de = (f"Topic question: {cd['cau_hoi']}\nMain idea: {cd['y_chinh']}\n"
          f"Worked example (use ONLY these numbers, written with digits like $400 and 7%): {cd['vi_du']}\n"
          "Do not cite statistics, studies or surveys. Do not promise returns. Do not name products, brands or investments.")
    if short:
        de += f"\nThe one-minute Short on this topic said: {short.get('noi_dung', '')}"
    cac = [(t, v.replace("CAUTION", ("Explain this caution: " + cd["can_than"] + ".") if cd.get("can_than") else "")) for t, v in PHAN_MEO]
    nguon = " ".join([cd["cau_hoi"], cd["y_chinh"], cd["vi_du"]])
    return _viet(cfg, de, cac, "meo", set(kb_.cac_so(nguon)), None, "THE MATH", cd.get("hinh_chinh"))


def viet_dai_tin(cfg, tin: dict, van_ban: str, short: dict | None = None) -> list[dict] | None:
    de = (f"Today's money news: {tin['tieu_de']}\nUse ONLY facts from the sources below; every number, name and date must appear in them, "
          "written with digits. Keep the same certainty: a proposal or forecast is not a done deal.\n\nSOURCES:\n" + van_ban[:3500])
    return _viet(cfg, de, PHAN_TIN, "tin", None, van_ban, None, None)
