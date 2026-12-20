"""Viết kịch bản một tập bằng Ollama: mở đầu -> các chương theo mục của bài Wikipedia -> kết nối sang tập sau; kèm Short.

Mô hình nhỏ hay chen dữ kiện lạ, nên kiểm TỪNG CÂU với toàn văn nguồn: câu sai bị bỏ, phần còn lại quá ngắn thì viết lại.
"""
from __future__ import annotations

import json
import logging
import re
from pathlib import Path

from kenh_chung import kiem_dinh, ollama
from kenh_chung.trang_thai import do_giong

log = logging.getLogger("kenh_lich_su.kich_ban")

HE_THONG = (
    "You write narration for a history documentary channel called World History in Order. You are a warm, vivid storyteller. "
    "STRICT RULES: (1) Use ONLY facts stated in the SOURCE. Never add dates, years, numbers, names of people, places, peoples or events that are "
    "not written there. (2) If the SOURCE says something is uncertain, debated or legendary, say so. (3) Spoken English for the ear: clear sentences "
    "of 8 to 24 words, no lists, no headings inside the text, no stage directions. (4) Write in your own words, do not copy sentences from the SOURCE. "
    "(5) Every sentence must tell something new and concrete: who, where, when, how or why. Never write general comments about importance, legacy, "
    "complexity or what we can learn. (6) Never mention the source, the article, Wikipedia, scholars' surnames in brackets, or that you are an AI. Reply with JSON only.")
TRUNG_LAP = (" This episode covers modern history: stay strictly neutral, report only widely documented events, do not judge or praise any side, "
             "and do not describe violence in detail.")
_CAM = re.compile(r"\b(wikipedia|this article|the article|the source|according to the text|in this video|as an ai|subscribe|stay tuned|welcome back)\b", re.I)
_NAM_KY = re.compile(r"\b(\d{1,3}(?:,\d{3})+|\d{1,5})\s*(BCE|BC)\b")
# kiểu mở đầu xoay vòng theo số tập để các video không cùng một khuôn
MO_DAU = ["Open inside the single most dramatic moment, in the present tense, as if the viewer is standing there.",
          "Open with a short question that this episode will answer, then the most surprising fact.",
          "Open with one small concrete object, place or person from the SOURCE, then widen out to the big story.",
          "Open with how the story ended, then say we need to go back to see how it got there."]


# câu sáo rỗng mô hình hay chèn cho đủ chữ: không kể thêm điều gì
_SAO = re.compile(r"\b(understanding (this|these|them|those|such|the)|helps? us (to )?(appreciate|grasp|recogni[sz]e|understand)|"
                  r"(highlight|illustrate|demonstrate|underscore|emphasi[sz]e|showcase)(s|d|ing)? (the|early|their|its|humanity|how) ?(\w+ )?(importance|complexity|resilience|"
                  r"interconnectedness|ability|adaptability|significance|challenges|ingenuity)|continues? to (fascinate|inspire|captivate)|shared (journey|heritage|history)|"
                  r"enduring (spirit|legacy)|(set|setting) the stage for|(laid|laying|lay) the (foundation|groundwork)|testament to|rich tapestry|marked? (a )?significant steps?|"
                  r"deepens? our|remind(s|ing)? us|stands? as a|played? (a )?(crucial|vital|key|significant|pivotal) roles?)\b", re.I)
# cách gọi chủng người đã lỗi thời, bài nguồn đôi khi còn nhắc khi trích tài liệu cũ
_LOI_THOI = re.compile(r"\b(mongoloids?|negroids?|caucasoids?|australoids?|savages?|primitive (people|race|tribe)s?)\b", re.I)


class KhongViet(Exception):
    """Không viết được tập đạt yêu cầu."""


# ---------------------------------------------------------------- chia bài nguồn thành chương
def chia_nhom(muc: list[dict], n: int, toi_da: int = 6000) -> list[dict]:
    """Gộp các mục liên tiếp thành tối đa `n` nhóm dài gần bằng nhau, mỗi nhóm <= `toi_da` ký tự (cắt đều từ đầu từng mục).
    Trả về [{"ten": [tên mục], "chu": str}]."""
    than = [m for m in muc if m["ten"] and len(m["chu"]) >= 200] or [m for m in muc if m["chu"]]
    n = max(1, min(n, len(than)))
    # chia sao cho các nhóm dài gần bằng nhau nhất (tổng bình phương nhỏ nhất), giữ nguyên thứ tự mục
    cong = [0]
    for m in than:
        cong.append(cong[-1] + min(len(m["chu"]), 9000))
    tot = {(0, 0): (0.0, [])}
    for k in range(1, n + 1):
        for i in range(k, len(than) + 1):
            tot[k, i] = min(((tot[k - 1, t][0] + (cong[i] - cong[t]) ** 2, tot[k - 1, t][1] + [i]) for t in range(k - 1, i) if (k - 1, t) in tot),
                            key=lambda x: x[0])
    moc = [0, *tot[n, len(than)][1]]
    nhom = [than[a:b] for a, b in zip(moc, moc[1:])]
    kq = []
    for g in nhom:
        ty = min(1.0, toi_da / max(1, sum(len(m["chu"]) for m in g)))
        chu = []
        for m in g:
            t = m["chu"][:max(350, int(len(m["chu"]) * ty))]
            if len(t) < len(m["chu"]):
                t = t[:max(t.rfind(". ") + 1, 200)]
            chu.append(f"[{m['ten'] or 'Overview'}]\n{t}")
        kq.append({"ten": [m["ten"] for m in g if m["ten"]], "chu": "\n\n".join(chu)[:toi_da + 600]})
    return kq


# ---------------------------------------------------------------- kiểm từng câu
def _nam_ky(v: str) -> set[str]:
    return {m.group(1).replace(",", "") for m in _NAM_KY.finditer(v)}


def loi_cau(cau: str, nguon: str, cho_phep: tuple = ()) -> str:
    """"" nếu câu dùng được; ngược lại là lý do."""
    if _CAM.search(cau):
        return "nhắc tới nguồn/kênh"
    if _LOI_THOI.search(cau):
        return "từ ngữ lỗi thời"
    if not 3 <= len(cau.split()) <= 38:
        return "câu quá ngắn hoặc quá dài"
    loi = kiem_dinh.kiem_tra_du_kien([cau], nguon, cho_phep)
    if loi:
        return ", ".join(f"{x['loai']}: {x['gia_tri']}" for x in loi)[:120]
    la = _nam_ky(cau) - _nam_ky(nguon)
    # khoảng năm "1279-1213 BC": số đầu không đứng sát chữ BC trong nguồn
    la = {n for n in la if not re.search(r"\b" + n + r"\s*(?:[-–—/]|to|and|or)\s*(?:c\.\s*)?[\d,]+\s*(?:BCE|BC)\b", nguon.replace(",", ""))}
    return f"năm trước Công nguyên không có trong nguồn: {', '.join(sorted(la))}" if la else ""


def _tach_cau(v) -> list[str]:
    if isinstance(v, list):
        v = " ".join(str(x).strip() for x in v)
    v = re.sub(r"\s+", " ", str(v or "")).replace("*", "").strip()
    # viết tắt, ký hiệu -> chữ đọc được
    v = re.sub(r"(\d)\s*(?:Ma|Mya|mya)\b", r"\1 million years ago", v)
    v = re.sub(r"(\d)\s*(?:ka|kya|kyr BP)\b", r"\1 thousand years ago", v)
    v = re.sub(r"(?<![\w.])[-−–](\d+)(?=\s*(?:°|to\b|degrees))", r"minus \1", v)
    v = re.sub(r"\s*°\s*C\b", " degrees Celsius", v)
    v = re.sub(r"\s*°\s*F\b", " degrees Fahrenheit", v)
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
    for lan in range(int(cfg["kich_ban"]["so_lan_viet"])):
        thieu = so_tu - dem_tu(gom)
        so_cau = max(4, round(thieu / 15))
        # nguồn đứng đầu và không đổi giữa các lần gọi để Ollama dùng lại phần đã đọc (đọc nguồn là phần chậm nhất trên CPU)
        p = (f'SOURCE (the only allowed facts):\n"""\n{nguon_phan}\n"""\n\nTASK: {yeu_cau}\n'
             + (f"Already told earlier in this episode (do not repeat): {' '.join(da_co[-6:])[:900]}\n" if da_co else "")
             + (f"You have already written: {' '.join(gom)}\nContinue the story from there with NEW details from the SOURCE. Do not repeat yourself.\n" if gom else "")
             + (f"Problems in your last attempt: {ghi}. Avoid them.\n" if ghi else "")
             + f"Write {so_cau} full sentences, about {thieu} words in total, 12 to 22 words each. Return JSON: {{"
             + ('"chapter_title": "<3 to 6 words naming what happens in this chapter>", ' if co_ten else "") + '"sentences": ["...", "..."]}')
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
    tot = (ten, gom)
    log.info("Viết được %d/%d từ sau %d lần%s", dem_tu(tot[1]), so_tu, lan + 1, f": {tot[0]}" if tot[0] else "")
    if dem_tu(tot[1]) < so_tu * ty_le * 0.75:
        raise KhongViet(f"chỉ được {dem_tu(tot[1])}/{so_tu} từ")
    return tot


def cat_bot(chuong: list[dict], toi_da: int) -> None:
    """Bỏ dần câu cuối của chương dài nhất (trừ mở đầu và kết) cho tới khi cả tập không quá `toi_da` từ, để video không vượt 12 phút."""
    while sum(dem_tu(c["cau"]) for c in chuong) > toi_da:
        dai = max(chuong[1:-1], key=lambda c: dem_tu(c["cau"]))
        if len(dai["cau"]) <= 6:
            return
        dai["cau"].pop()


def viet_tap(cfg: dict, tap: dict, tu_lieu: dict, nhuong=None, file_tam: Path | None = None) -> dict:
    """Kịch bản một tập: {"chuong": [{"ten","cau"}], "short": [câu], "so_tu"}. Chương đầu là mở đầu, chương cuối là kết.
    `file_tam`: ghi lại từng phần vừa viết xong, lần chạy sau viết tiếp từ phần dang dở."""
    k = cfg["kich_ban"]
    ca = tap["tieu_de"] + "\n" + "\n".join(t["ten"] for t in tu_lieu["trang"]) + "\n" + tu_lieu["chu"]
    he = HE_THONG + (TRUNG_LAP if tap.get("hien_dai") else "")
    kenh = tuple(re.findall(r"\w+", cfg["kenh"]["ten"]))
    dau = tu_lieu["muc"][0]["chu"][:3800] if tu_lieu["muc"] else ""
    nhom = chia_nhom(tu_lieu["muc"], int(k["so_chuong"]))
    da: list[str] = []
    chuong = []
    xong = json.loads(file_tam.read_text("utf-8")) if file_tam and file_tam.exists() else {}

    def phan(khoa: str, *a, **kw) -> tuple[str, list[str]]:
        if khoa not in xong:
            nghi()
            xong[khoa] = viet_phan(cfg, *a, he_thong=he, cho_phep=kenh, **kw)
            if file_tam:
                file_tam.write_text(json.dumps(xong, ensure_ascii=False), "utf-8")
        return xong[khoa][0], list(xong[khoa][1])

    def nghi():
        if nhuong:
            nhuong()
    kich = max(nhom, key=lambda g: len(re.findall(r"\b(battle|army|king|queen|fire|fell|died|discovered|first|siege|ship|war)\b", g["chu"], re.I)))
    _, cau = phan("mo", f"Write the opening of a documentary episode titled \"{tap['tieu_de']}\". {MO_DAU[tap['so'] % len(MO_DAU)]} "
                            "Then tell the viewer in one sentence why this story matters. Do not greet the viewer.",
                       dau + "\n\n" + kich["chu"][:2200], ca, int(k["tu_mo_dau"]), da)
    chuong.append({"ten": tap["tieu_de"], "cau": cau})
    da += cau
    for i, g in enumerate(nhom, 1):
        try:
            ten, cau = phan(f"c{i}", f"Write chapter {i} of {len(nhom)} of the episode \"{tap['tieu_de']}\". Cover the sections below in order: "
                                      f"{'; '.join(g['ten'])[:300]}. Explain causes and consequences, not only events. Give concrete details.",
                                 g["chu"], ca, min(int(k["tu_moi_chuong"]), max(110, len(g["chu"]) // 12)), da, co_ten=True)
        except KhongViet as e:
            log.warning("Tập %d: bỏ chương %d (%s)", tap["so"], i, e)
            continue
        if not ten or len(ten.split()) > 8 or kiem_dinh.kiem_tra_du_kien([ten.capitalize()], ca):
            ten = g["ten"][0] if g["ten"] else f"Part {i}"
        chuong.append({"ten": ten, "cau": cau})
        da += cau
    if len(chuong) < 4:
        raise KhongViet(f"chỉ còn {len(chuong) - 1} chương đạt kiểm định")
    cuoi = (nhom[-1]["chu"][-2200:] + "\n\n" + dau[:2200])
    _, cau = phan("ket", f"Write the closing of the episode \"{tap['tieu_de']}\". Say what concretely changed afterwards and which traces of it can "
                            "still be seen today, using only what the SOURCE supports. Do not say goodbye.",
                       cuoi, ca, int(k["tu_ket"]), da, ty_le=0.45)
    if tap.get("ke_tiep"):
        cau = cau + [f"Next time, in {cfg['kenh']['ten']}: {tap['ke_tiep']}."]
    chuong.append({"ten": "Why It Still Matters", "cau": cau})
    cat_bot(chuong, int(k.get("tu_toi_da", 1230)))
    nghi()
    return {"chuong": chuong, "short": viet_short(cfg, tap, chuong, ca, he, kenh) if cfg["tap"].get("co_short") else [], "so_tu": sum(dem_tu(c["cau"]) for c in chuong)}


def viet_short(cfg: dict, tap: dict, chuong: list[dict], ca: str, he: str = HE_THONG, cho_phep: tuple = ()) -> list[str]:
    """Short cùng nội dung video dài nhưng chỉ hé lộ một phần. Mô hình viết hỏng thì ghép từ chính các câu mở đầu đã kiểm."""
    than = " ".join(c for ch in chuong[:-1] for c in ch["cau"])[:5200]
    moi = cfg["kich_ban"]["cau_moi_short"]
    try:
        _, cau = viet_phan(cfg, f"Write a vertical Short that teases the episode \"{tap['tieu_de']}\". First sentence: a question or a surprising fact that stops the "
                                "viewer. Then 4 or 5 short sentences that build tension with concrete details. Stop right before the outcome is revealed. "
                                "Do not add a call to action.", than, ca, 85, [], he_thong=he, cho_phep=cho_phep)
    except KhongViet:
        cau = list(chuong[0]["cau"])
    ra = []
    for c in cau:
        if ra and dem_tu(ra) + len(c.split()) > 98:
            break
        ra.append(c)
    return ra + [moi]
