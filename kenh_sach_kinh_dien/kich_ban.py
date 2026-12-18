"""Viết kịch bản một tập bằng Ollama: hook -> tác giả và thời đại -> 3 hồi cốt truyện -> 3 chủ đề -> vì sao còn đáng đọc -> câu hỏi kết,
cộng 2-3 câu trích nguyên văn ngắn từ sách (chọn bằng code từ văn bản gốc, không phải do mô hình bịa).

Mô hình nhỏ hay chen dữ kiện lạ, nên kiểm TỪNG CÂU với toàn văn nguồn: câu sai bị bỏ, phần còn lại quá ngắn thì viết lại.
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from kenh_chung import kiem_dinh, ollama
from kenh_chung.trang_thai import do_giong

log = logging.getLogger("kenh_sach_kinh_dien.kich_ban")

HE_THONG = (
    "You write narration for a YouTube channel called Classic Books Explained, where a warm, intelligent narrator explains and analyses classic books. "
    "STRICT RULES: (1) Use ONLY facts stated in the SOURCE. Never add dates, years, numbers, names of people, places, characters or events that are "
    "not written there. (2) If the SOURCE says something is uncertain, debated or interpreted, say so; present interpretations as what readers or critics "
    "have argued, never as plain fact. (3) Spoken English for the ear: clear sentences of 8 to 24 words, no lists, no headings inside the text, no "
    "stage directions, no quotation marks (never quote the book yourself). (4) Write in your own words, do not copy sentences from the SOURCE. "
    "(5) Every sentence must tell something new and concrete: who, what, where, when, how or why. Never write vague comments about importance, legacy, "
    "complexity or what we can learn. (6) Never mention the source, the article, Wikipedia, any website, or that you are an AI. Reply with JSON only.")
_CAM = re.compile(r"\b(wikipedia|gutenberg|this article|the article|the source|according to the text|in this video|in this episode|as an ai|subscribe|"
                  r"stay tuned|welcome back|like and comment|hit the bell|click)\b|[\"“”]", re.I)
# kiểu mở đầu xoay vòng theo số tập để các video không cùng một khuôn
MO_DAU = ["Open with one gripping question that the book raises, then give the most surprising fact from the SOURCE.",
          "Open inside one vivid moment of the story, in the present tense, as if the viewer is standing there.",
          "Open with how readers or the world reacted when the book first appeared, then say why that reaction is surprising.",
          "Open with one small concrete detail about how or why the author came to write it, then widen out to the whole book.",
          "Open with a bold claim about the book, then promise to show why that claim holds up."]
DAN_TRICH = ["Here is how the book puts it.", "Listen to this line from the book.", "In the author's own words.", "One sentence from the book says it well.",
             "The book itself puts it like this."]
CAU_KET = ["Which part of this story would you have seen differently?", "If you had to describe this book in a single word, what would it be?",
           "What would you have done in the main character's place?", "Is this book telling us something about our own time?",
           "Who in this story do you think was truly right?"]
CHUONG = {"mo": ("hook", ""), "boi_canh": ("boi_canh", "The Author and the Age"), "hom_nay": ("hom_nay", "Why Read It Today"), "ket": ("ket", "The Last Question")}

_SAO = re.compile(r"\b(understanding (this|these|them|those|such|the)|helps? us (to )?(appreciate|grasp|recogni[sz]e|understand)|"
                  r"(highlight|illustrate|demonstrate|underscore|emphasi[sz]e|showcase)(s|d|ing)? (the|early|their|its|humanity|how) ?(\w+ )?(importance|complexity|resilience|"
                  r"interconnectedness|ability|adaptability|significance|challenges|ingenuity)|continues? to (fascinate|inspire|captivate)|shared (journey|heritage|history)|"
                  r"enduring (spirit|legacy)|(set|setting) the stage for|(laid|laying|lay) the (foundation|groundwork)|testament to|rich tapestry|timeless (classic|tale|story)|"
                  r"deepens? our|remind(s|ing)? us|stands? as a|played? (a )?(crucial|vital|key|significant|pivotal) roles?|delves? into|in conclusion|"
                  r"in today's (world|society|age))\b", re.I)
_LOI_THOI = re.compile(r"\b(mongoloids?|negroids?|caucasoids?|australoids?|savages?|primitive (people|race|tribe)s?)\b", re.I)
_NAM_KY = re.compile(r"\b(\d{1,3}(?:,\d{3})+|\d{1,5})\s*(BCE|BC)\b")
_PLOT = re.compile(r"plot|synopsis|summary|story|narrative|structure|argument|overview|content|outline|chapters?|book|part|act|volume|characters|premise|setting|"
                   r"description|poem|play|canto|tales?", re.I)
_CHU_DE = re.compile(r"theme|analysis|interpretation|style|genre|motif|symbol|critic|reading|meaning|ideas?|philosoph|religio|ethic|gender|class|moral|"
                     r"politic|society|social|allegor|influences?|sources?|literary", re.I)
_DU_AM = re.compile(r"reception|legacy|influence|impact|critical|reviews?|cultural|significance|aftermath|afterlife|reputation|sales|popularity|"
                    r"scholarship|modern|today|response|censorship|ban", re.I)
_BOI_CANH = re.compile(r"background|composition|writing|inspiration|origin|genesis|context|publication|development|history|conception|authorship|creation|"
                       r"early|life|childhood|education|career|biography|personal|travels|family", re.I)


class KhongViet(Exception):
    """Không viết được tập đạt yêu cầu."""


# ---------------------------------------------------------------- chọn nguồn cho từng phần
def _chu(muc: list[dict], toi_da: int = 9000) -> str:
    return "\n\n".join(f"[{m['ten'] or 'Overview'}]\n{m['chu'][:toi_da]}" for m in muc)


def chia_nguon(tl: dict) -> dict:
    """Chia văn bản Wikipedia của bài sách (trang đầu) và bài tác giả (trang sau) thành nguồn riêng cho từng phần của kịch bản.
    Trả về {"mo","boi_canh","cot_truyen": [muc...],"chu_de","hom_nay"} (mỗi giá trị là danh sách mục hoặc chuỗi)."""
    sach = tl["trang"][0]["muc"]
    tg = tl["trang"][1]["muc"] if len(tl["trang"]) > 1 else []
    dau_sach = [m for m in sach if not m["ten"]]
    la = lambda m, mau: bool(m["ten"]) and bool(mau.search(m["ten"]))  # noqa: E731
    cot = [m for m in sach if la(m, _PLOT) and not la(m, _DU_AM) and not la(m, _CHU_DE)]
    if sum(len(m["chu"]) for m in cot) < 1500:
        cot = [m for m in sach if m["ten"] and not la(m, _DU_AM) and not la(m, _CHU_DE) and not la(m, _BOI_CANH)] or [m for m in sach if m["ten"]]
    if sum(len(m["chu"]) for m in cot) < 1500:
        cot = sach
    de = [m for m in sach if la(m, _CHU_DE) or la(m, _DU_AM)]
    am = [m for m in sach if la(m, _DU_AM)] + [m for m in tg if la(m, _DU_AM)]
    boi = [m for m in tg if not m["ten"] or la(m, _BOI_CANH)][:3] + [m for m in sach if la(m, _BOI_CANH) and not la(m, _PLOT)][:3]
    return {"mo": dau_sach + cot[:1], "boi_canh": boi or tg[:3] or dau_sach, "cot_truyen": cot,
            "chu_de": de + dau_sach + cot[:2], "hom_nay": am + dau_sach}


def chia_nhom(muc: list[dict], n: int, toi_da: int = 6000) -> list[dict]:
    """Gộp các mục liên tiếp thành tối đa `n` nhóm dài gần bằng nhau, mỗi nhóm <= `toi_da` ký tự (cắt đều từ đầu từng mục).
    Trả về [{"ten": [tên mục], "chu": str}]."""
    than = [m for m in muc if m["chu"] and len(m["chu"]) >= 120] or [m for m in muc if m["chu"]]
    if not than:
        return []
    n = max(1, min(n, len(than)))
    cong = [0]
    for m in than:
        cong.append(cong[-1] + min(len(m["chu"]), 9000))
    tot = {(0, 0): (0.0, [])}
    for k in range(1, n + 1):
        for i in range(k, len(than) + 1):
            tot[k, i] = min(((tot[k - 1, t][0] + (cong[i] - cong[t]) ** 2, tot[k - 1, t][1] + [i]) for t in range(k - 1, i) if (k - 1, t) in tot),
                            key=lambda x: x[0])
    moc = [0, *tot[n, len(than)][1]]
    kq = []
    for g in (than[a:b] for a, b in zip(moc, moc[1:])):
        ty = min(1.0, toi_da / max(1, sum(len(m["chu"]) for m in g)))
        chu = []
        for m in g:
            t = m["chu"][:max(350, int(len(m["chu"]) * ty))]
            if len(t) < len(m["chu"]):
                t = t[:max(t.rfind(". ") + 1, 200)]
            chu.append(f"[{m['ten'] or 'Overview'}]\n{t}")
        kq.append({"ten": [m["ten"] for m in g if m["ten"]], "chu": "\n\n".join(chu)[:toi_da + 600]})
    return kq


def chia_deu(muc: list[dict], n: int, toi_da: int = 6000) -> list[dict]:
    """Chia toàn bộ chữ của các mục thành đúng `n` phần liên tiếp dài gần bằng nhau, cắt ở ranh giới câu. Dùng khi bài chỉ có một mục cốt truyện dài."""
    chu = " ".join(m["chu"].replace("\n", " ") for m in muc if m["chu"])
    cau = re.split(r"(?<=[.!?])\s+", chu)
    if len(cau) < n * 3:
        return []
    kq = []
    for k in range(n):
        phan = " ".join(cau[len(cau) * k // n:len(cau) * (k + 1) // n])
        kq.append({"ten": [], "chu": phan[:toi_da]})
    return kq


# ---------------------------------------------------------------- kiểm từng câu
def _nam_ky(v: str) -> set[str]:
    return {m.group(1).replace(",", "") for m in _NAM_KY.finditer(v)}


def loi_cau(cau: str, nguon: str, cho_phep: tuple = ()) -> str:
    """"" nếu câu dùng được; ngược lại là lý do."""
    if _CAM.search(cau):
        return "nhắc tới nguồn/kênh hoặc có dấu ngoặc kép"
    if _LOI_THOI.search(cau):
        return "từ ngữ lỗi thời"
    if not 3 <= len(cau.split()) <= 38:
        return "câu quá ngắn hoặc quá dài"
    loi = kiem_dinh.kiem_tra_du_kien([cau], nguon, cho_phep)
    if loi:
        return ", ".join(f"{x['loai']}: {x['gia_tri']}" for x in loi)[:120]
    la = _nam_ky(cau) - _nam_ky(nguon)
    return f"năm trước Công nguyên không có trong nguồn: {', '.join(sorted(la))}" if la else ""


def _tach_cau(v) -> list[str]:
    if isinstance(v, list):
        v = " ".join(str(x).strip() for x in v)
    v = re.sub(r"\s+", " ", str(v or "")).replace("*", "").strip()
    v = re.sub(r"\b(c|ca|St|Dr|Mr|Mrs|vs)\.\s", lambda m: {"c": "around ", "ca": "around "}.get(m[1], m[1] + " "), v)
    return [c.strip() for c in re.split(r"(?<=[.!?])[\"”']?\s+(?=[A-Z\"“À-Ỹ])", v) if c.strip()]


def _y(cau: str) -> set[str]:
    """Từ mang nghĩa của câu, rút về 5 chữ cái đầu để bắt cả biến thể (migrate, migration, migrations)."""
    return {w[:5] for w in re.findall(r"[^\W\d_]{4,}|\d[\d,]*", cau.lower())
            if w not in {"this", "that", "these", "those", "with", "from", "into", "they", "their", "them", "were", "have", "been", "which", "when", "also", "around",
                         "some", "more", "than", "later", "early", "eventually", "across", "over", "years"}}


def trung_y(a: str, b: str) -> bool:
    """Hai câu cùng một ý: trùng phần lớn từ mang nghĩa của câu ngắn hơn."""
    x, y = _y(a), _y(b)
    return min(len(x), len(y)) >= 4 and len(x & y) / min(len(x), len(y)) >= 0.75


def loc_cau(cau: list[str], nguon: str, da_co: list[str], cho_phep: tuple = ()) -> tuple[list[str], list[str]]:
    """(câu giữ lại, lý do các câu bị bỏ). Bỏ câu sai dữ kiện và câu lặp ý đã kể."""
    giu, bo = [], []
    for c in cau:
        ly = loi_cau(c, nguon, cho_phep)
        if not ly and _SAO.search(c):
            ly = "câu sáo rỗng"
        if not ly and any(do_giong(c, x) > 0.82 or trung_y(c, x) for x in da_co + giu):
            ly = "lặp câu đã kể"
        (bo.append(f"{ly} | {c[:70]}") if ly else giu.append(c))
    return giu, bo


def dem_tu(cau: list[str]) -> int:
    return sum(len(c.split()) for c in cau)


# ---------------------------------------------------------------- viết
def viet_phan(cfg: dict, yeu_cau: str, nguon_phan: str, nguon_ca: str, so_tu: int, da_co: list[str], *, he_thong: str = HE_THONG,
              cho_phep: tuple = (), co_ten: bool = False, ty_le: float = 0.6) -> tuple[str, list[str]]:
    """Viết một phần ~`so_tu` từ. Trả về (tên chương, câu). Lần sau viết tiếp phần còn thiếu của lần trước; ném KhongViet nếu mọi lần đều quá ngắn."""
    ten, gom, ghi = "", [], ""
    lan = 0
    for lan in range(int(cfg["kich_ban"]["so_lan_viet"])):
        thieu = so_tu - dem_tu(gom)
        so_cau = max(4, round(thieu / 15))
        # nguồn đứng đầu và không đổi giữa các lần gọi để Ollama dùng lại phần đã đọc (đọc nguồn là phần chậm nhất trên CPU)
        p = (f'SOURCE (the only allowed facts):\n"""\n{nguon_phan}\n"""\n\nTASK: {yeu_cau}\n'
             + (f"Already told earlier in this episode (do not repeat): {' '.join(da_co[-6:])[:900]}\n" if da_co else "")
             + (f"You have already written: {' '.join(gom)}\nContinue from there with NEW details from the SOURCE. Do not repeat yourself.\n" if gom else "")
             + (f"Problems in your last attempt: {ghi}. Avoid them.\n" if ghi else "")
             + f"Write {so_cau} full sentences, about {thieu} words in total, 12 to 22 words each. Return JSON: {{"
             + ('"chapter_title": "<3 to 6 words naming what this part is about>", ' if co_ten else "") + '"sentences": ["...", "..."]}')
        ld = {"type": "object", "properties": {**({"chapter_title": {"type": "string"}} if co_ten else {}),
              "sentences": {"type": "array", "items": {"type": "string"}, "minItems": so_cau, "maxItems": so_cau + 4}},
              "required": [*(["chapter_title"] if co_ten else []), "sentences"]}
        try:
            d = ollama.sinh_json(cfg, p, he_thong, so_lan_thu=1, toi_da_token=int(thieu * 2.6) + 400, luoc_do=ld)
        except ValueError as e:
            ghi = "the JSON was malformed"
            log.warning("JSON hỏng (lần %d): %s", lan + 1, e)
            continue
        cau, bo = loc_cau(_tach_cau(d.get("sentences")), nguon_ca, da_co + gom, cho_phep)
        ten = ten or re.sub(r'["*]', "", str(d.get("chapter_title") or "")).strip()
        gom += cau
        for b in bo:
            log.info("Bỏ câu: %s", b)
        if dem_tu(gom) >= so_tu * 0.85:
            break
        la = [b.split(" | ")[0] for b in bo if not b.startswith(("lặp", "câu", "từ ngữ", "nhắc"))]
        ghi = "; ".join(x for x in ["not in the SOURCE: " + ", ".join(la[:4]) if la else "", "empty general comments" if any(b.startswith("câu sáo") for b in bo) else "",
                                    "repeating facts already told" if any(b.startswith("lặp") for b in bo) else ""] if x)
    log.info("Viết được %d/%d từ sau %d lần%s", dem_tu(gom), so_tu, lan + 1, f": {ten}" if ten else "")
    if dem_tu(gom) < so_tu * ty_le * 0.75:
        raise KhongViet(f"chỉ được {dem_tu(gom)}/{so_tu} từ")
    return ten, gom


def cat_bot(chuong: list[dict], toi_da: int) -> None:
    """Bỏ dần câu cuối của chương dài nhất (trừ mở đầu và kết) cho tới khi cả tập không quá `toi_da` từ, để video không vượt 12 phút."""
    while sum(dem_tu(c["cau"]) for c in chuong) > toi_da:
        dai = max(chuong[1:-1], key=lambda c: dem_tu(c["cau"]))
        if len(dai["cau"]) <= 6:
            return
        dai["cau"].pop()


def chen_trich_dan(chuong: list[dict], trich: list[str], so_tap: int) -> list[str]:
    """Gắn mỗi câu trích vào cuối một chương (hồi 2 -> chủ đề 2 -> hôm nay ...) sau một câu dẫn ngắn. Trả về các câu trích đã dùng."""
    cho = [("cot_truyen", 1), ("chu_de", 1), ("hom_nay", 0), ("cot_truyen", 0), ("chu_de", 0)]
    dung = []
    for q in trich:
        for loai, k in cho:
            ds = [c for c in chuong if c["loai"] == loai]
            ch = ds[min(k, len(ds) - 1)] if ds else None
            if ch is not None and "trich" not in ch:
                ch["cau"] += [DAN_TRICH[(so_tap + len(dung)) % len(DAN_TRICH)], f"“{q}”"]
                ch["trich"] = [len(ch["cau"]) - 1]
                dung.append(q)
                break
    return dung


def chu_hook_thumbnail(cfg: dict, tap: dict, chuong: list[dict]) -> str:
    """3-4 chữ hook cho thumbnail (cạnh tên sách). Mô hình viết hỏng thì dùng mẫu có sẵn."""
    mau = ["WHY IT STILL MATTERS", "THE REAL MEANING", "THE STORY EXPLAINED", "WHAT IT REALLY SAYS", "READ THIS FIRST", "THE HIDDEN MEANING"]
    tu_sach = {w.lower() for w in re.findall(r"[A-Za-z]+", tap["tieu_de"])}
    try:
        d = ollama.sinh_json(cfg, f'Book: "{tap["tieu_de"]}" by {tap["tac_gia"]}.\nOpening of the episode: {" ".join(chuong[0]["cau"])[:500]}\n\n'
                                  "Write a punchy thumbnail caption of exactly 3 or 4 words in capital letters that makes people curious about this book. "
                                  'No numbers, no punctuation, do not repeat the book title. Return JSON: {"caption": "..."}', so_lan_thu=1, toi_da_token=40)
        t = re.sub(r"[^A-Za-z' ]", "", str(d.get("caption", ""))).upper().split()
        if 3 <= len(t) <= 4 and all(len(w) <= 12 for w in t) and not ({w.lower() for w in t} & (tu_sach - {"the", "of", "and", "a"})):
            return " ".join(t)
    except Exception as e:  # noqa: BLE001
        log.warning("Không viết được chữ thumbnail: %s", e)
    return mau[tap["so"] % len(mau)]


def viet_tap(cfg: dict, tap: dict, tu_lieu: dict, nhuong=None, file_tam: Path | None = None) -> dict:
    """Kịch bản một tập: {"chuong": [{"ten","loai","cau","trich"?}], "trich_dan": [câu], "hook_thumb": str, "so_tu"}. Chương đầu là hook, chương cuối là câu hỏi kết.
    `file_tam`: ghi lại từng phần vừa viết xong, lần chạy sau viết tiếp từ phần dang dở."""
    k = cfg["kich_ban"]
    trich_ung = list(tu_lieu.get("trich_ung_vien") or [])
    ca = tap["tieu_de"] + "\n" + tap["tac_gia"] + "\n" + "\n".join(t["ten"] for t in tu_lieu["trang"]) + "\n" + tu_lieu["chu"]
    kenh = tuple(re.findall(r"\w+", cfg["kenh"]["ten"]))
    ns = chia_nguon(tu_lieu)
    sach = f'"{tap["tieu_de"]}" by {tap["tac_gia"]}'
    da: list[str] = []
    chuong: list[dict] = []
    xong = json.loads(file_tam.read_text("utf-8")) if file_tam and file_tam.exists() else {}

    def nghi():
        if nhuong:
            nhuong()

    def phan(khoa: str, *a, **kw) -> tuple[str, list[str]]:
        if khoa not in xong:
            nghi()
            xong[khoa] = viet_phan(cfg, *a, cho_phep=kenh, **kw)
            if file_tam:
                file_tam.write_text(json.dumps(xong, ensure_ascii=False), "utf-8")
        return xong[khoa][0], list(xong[khoa][1])

    def them(loai: str, ten: str, cau: list[str]) -> None:
        chuong.append({"ten": ten, "loai": loai, "cau": cau})
        da.extend(cau)

    _, cau = phan("mo", f"Write the opening of an episode about the book {sach}. {MO_DAU[tap['so'] % len(MO_DAU)]} "
                        "Then say in one sentence what the episode will cover. Do not greet the viewer.", _chu(ns["mo"], 3800), ca, int(k["tu_mo_dau"]), da)
    them("mo", tap["tieu_de"], cau)
    _, cau = phan("boi", f"Explain who {tap['tac_gia']} was and the age in which {sach} was written: what was happening in the author's life and in the world, "
                         "and how that shaped the book. Concrete details only.", _chu(ns["boi_canh"], 4500), ca, int(k["tu_boi_canh"]), da)
    them("boi_canh", CHUONG["boi_canh"][1], cau)
    nhom = chia_nhom(ns["cot_truyen"], 3)
    if len(nhom) < 3:                                     # bài chỉ có một mục cốt truyện: chia theo câu thành 3 hồi
        nhom = chia_deu(ns["cot_truyen"], 3) or nhom
    for i, g in enumerate(nhom, 1):
        try:
            ten, cau = phan(f"cot{i}", f"Retell part {i} of 3 of {sach} in the order it happens, naming the main characters and what they do and why. "
                                       "If the book is non-fiction or a poem, explain its argument or content in order instead. Spoilers are fine. Be concrete.",
                            g["chu"], ca, min(int(k["tu_cot_truyen"]), max(110, len(g["chu"]) // 12)), da, co_ten=True)
        except KhongViet as e:
            log.warning("Tập %d: bỏ hồi %d (%s)", tap["so"], i, e)
            continue
        them("cot_truyen", _ten_chuong(ten, ca, f"Part {i}"), cau)
    nguon_de = _chu(ns["chu_de"], 5000)                  # cả ba chủ đề dùng chung một nguồn (Ollama dùng lại phần đã đọc)
    for j in range(1, 4):
        da_noi = "; ".join(c["ten"] for c in chuong if c["loai"] == "chu_de")
        try:
            ten, cau = phan(f"de{j}", f"Explain one major theme or central idea of {sach} (theme {j} of 3). It must be something the SOURCE discusses or that the events "
                                      f"clearly show. {('Themes already covered, choose a different one: ' + da_noi + '. ') if da_noi else ''}Show how the book "
                                      "makes this theme visible with one concrete example, and say what readers or critics made of it where the SOURCE says so.",
                            nguon_de, ca, int(k["tu_chu_de"]), da, co_ten=True)
        except KhongViet as e:
            log.warning("Tập %d: bỏ chủ đề %d (%s)", tap["so"], j, e)
            continue
        them("chu_de", _ten_chuong(ten, ca, f"Theme {j}"), cau)
    if sum(c["loai"] == "cot_truyen" for c in chuong) < 2 or sum(c["loai"] == "chu_de" for c in chuong) < 2:
        raise KhongViet(f"chỉ còn {len(chuong) - 2} chương thân đạt kiểm định")
    _, cau = phan("nay", f"Explain why {sach} is still worth reading today: how it was received, how it influenced later writers and culture, and what questions it "
                         "still raises for readers. Facts only from the SOURCE; do not invent modern examples.", _chu(ns["hom_nay"], 5000), ca, int(k["tu_hom_nay"]), da,
                  ty_le=0.5)
    them("hom_nay", CHUONG["hom_nay"][1], cau)
    _, cau = phan("ket", f"Close the episode about {sach}: first one sentence about what the book is really about, then end with ONE open question for the viewer to "
                         "think about, tied to the book. Do not say goodbye and do not ask anyone to subscribe or comment.",
                  _chu(ns["mo"], 3000) + "\n\n" + _chu(ns["hom_nay"], 2500), ca, int(k["tu_ket"]), da, ty_le=0.45)
    if not cau or not cau[-1].rstrip().endswith("?"):
        cau = cau + [CAU_KET[tap["so"] % len(CAU_KET)]]
    them("ket", CHUONG["ket"][1], cau)
    nghi()
    trich = []
    if trich_ung:
        from . import nguon
        trich = nguon.chon_trich_dan(cfg, tap["tieu_de"], tap["tac_gia"], trich_ung, int(k["so_trich_dan"]), int(k["tu_trich_toi_da"]))
    cat_bot(chuong, int(k["tu_toi_da"]) - sum(len(q.split()) + 8 for q in trich))
    dung = chen_trich_dan(chuong, trich, tap["so"])
    return {"chuong": chuong, "trich_dan": dung, "hook_thumb": chu_hook_thumbnail(cfg, tap, chuong), "so_tu": sum(dem_tu(c["cau"]) for c in chuong)}


def _ten_chuong(ten: str, nguon: str, mac_dinh: str) -> str:
    """Tên chương do mô hình đặt phải ngắn và không chứa tên riêng lạ."""
    ten = re.sub(r'["*]', "", ten or "").strip()
    if not ten or len(ten.split()) > 8 or kiem_dinh.kiem_tra_du_kien([ten.capitalize()], nguon):
        return mac_dinh
    return ten
