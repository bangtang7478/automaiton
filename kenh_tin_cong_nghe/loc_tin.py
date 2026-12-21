"""Lọc tin đúng ngách (AI, công nghệ, an ninh mạng), gom các bài cùng một chuyện, áp quy tắc nguồn và chấm điểm.

Quy tắc nguồn: thông báo gốc của hãng/cơ quan thì một nguồn là đủ; tin chỉ có trên báo phải có >= 2 báo khác nhau cùng đưa.
"""
from __future__ import annotations

import math
import re
from datetime import datetime, timezone

_AI = r"\b(a\.?i\.?|artificial intelligence|chat ?gpt|gpt-?\d\w*|openai|anthropic|claude|gemini|deepmind|copilot|llms?|chatbots?|language models?|machine learning|neural|" \
      r"deepfakes?|generative|robots?|robotics|humanoids?|robotaxis?|waymo|self-driving|autonomous|mistral|deepseek|perplexity|grok|xai|llama|agents?|hugging face)\b"
_CN = r"\b(apple|google|microsoft|meta|amazon|nvidia|amd|intel|tsmc|samsung|qualcomm|tesla|spacex|starlink|tiktok|bytedance|x corp|instagram|whatsapp|youtube|facebook|" \
      r"iphones?|ipads?|macbooks?|android|ios|pixel|windows|chrome|safari|apps?|software|chips?|semiconductors?|gpus?|data ?centers?|cloud|quantum|smart ?phones?|smart ?glasses|" \
      r"wearables?|vr|headsets?|browsers?|search engine|open.source|startups?|tech|social media|online|internet|broadband|satellites?|5g|6g|batter(y|ies)|evs?|electric vehicles?|drones?)\b"
_AN = r"\b(hack(s|ed|ers?|ing)?|breach(es|ed)?|ransomware|malware|phishing|spyware|botnets?|vulnerabilit(y|ies)|zero-days?|exploit(s|ed)?|cyber\w*|data leak|leaked data|" \
      r"stolen data|scams?|passwords?|passkeys?|encryption|privacy|surveillance|infostealers?|backdoors?|patch(es|ed)?)\b"
NGACH = [("AI", re.compile(_AI, re.I)), ("SECURITY", re.compile(_AN, re.I)), ("TECH", re.compile(_CN, re.I))]

# Không phải một chuyện mới: mua sắm, đánh giá, hướng dẫn, podcast, sự kiện của chính báo, bài nhà tài trợ, bài ý kiến...
_BO = re.compile(
    r"\b(deals?|discounts?|% off|\$\d+ off|save \$|on sale|coupon|promo codes?|black friday|cyber monday|gift (guide|ideas)|gifts? for|stocking stuffers?|best .{0,40}(20\d\d|for|to buy|you can)|"
    r"reviews?|review:|hands-on|how to|how i|here's how to|tips|guide to|quiz|wordle|connections hints?|crossword|podcast|newsletter|webinar|live ?blog|week in review|"
    r"this week in|the download:|weekly recap|roundup|round-up|sponsored|in partnership with|techcrunch disrupt|techcrunch all stage|opinion|op-ed|editorial|"
    r"trailer|episode|season \d|box office|video ?games?|nintendo|playstation|xbox|steam deck|horoscope|recipe|podcasts|what we know so far|"
    r"customer stor(y|ies)|success stor(y|ies)|case study|partner spotlight|year in review|best of 20\d\d|predictions for|geforce now|careers?|meet the)\b|"
    r"^(opinion|review|ask|video|watch|listen|the best|why i|i tried|i tested|we tested|\d+ (best|ways|things|tips|top))\b|/(deals|reviews?|shopping|gear|podcasts?|video|newsletters?|opinion|sponsor)/", re.I)
# Chuyện đau buồn, nhạy cảm, chính trị đảng phái: kênh này không làm
_NHAY_CAM = re.compile(
    r"\b(suicide|self-harm|sexual(ly)?|sex|porn\w*|nudif\w*|csam|child abuse|rape|murder(s|ed)?|kill(s|ed|ing)?|dead|deaths?|dies|died|shooting|massacre|war crimes?|airstrikes?|"
    r"gaza|israel\w*|hamas|genocide|abortion|election|republicans?|democrats?|maga|transgender|nazi|antisemit\w*|terror\w*|bombing|affairs?|scandal|mistress|divorce)\b", re.I)

_DUNG = set("""the a an of in on at to for from with by and or as is are was were be been has have had will would can could may might its it this that these those their his her our your you we they
he she into over under new now how why what when where who which than more most after before about just out up down off not no says say said report reports reportedly gets get got amid
via here there all some first last next year years day days week weeks month months today like make makes made using use uses user users could still back also one two three
company companies tech technology ai a.i app apps feature features launch launches launched announces announced announcing introducing introduces""".split())


def _goc(w: str) -> str:
    for d in ("'s", "ings", "ing", "ers", "ies", "ed", "es", "s"):
        if w.endswith(d) and len(w) - len(d) >= 4:
            return w[:-len(d)]
    return w


def tu_khoa(van: str) -> set[str]:
    van = van.replace("’", "'").lower()
    van = re.sub(r"[$€£]?\s?(\d+(?:\.\d+)?)\s?(billion|bn|b|million|mn|m|trillion|tn)\b", lambda m: f" {m[1]}{m[2][0]} ", van)     # $1 billion = $1B = $1bn
    return {_goc(w) for w in re.findall(r"[a-z0-9][a-z0-9.\-]*[a-z0-9](?:'s)?|[a-z0-9]", van) if w not in _DUNG and len(w) > 1}


def ngach(tin: dict) -> str | None:
    """"AI" | "SECURITY" | "TECH" theo tiêu đề (rồi tóm tắt); None nếu không thuộc ngách."""
    for van in (tin["tieu_de"], (tin.get("tom_tat") or "")[:260]):
        diem = [(len(m.findall(van)), -i, ten) for i, (ten, m) in enumerate(NGACH)]
        n, _, ten = max(diem)
        if n:
            return ten
    return None


def ly_do_bo(tin: dict) -> str | None:
    td = tin["tieu_de"]
    if _BO.search(td) or _BO.search(tin["url"]):
        return "không phải tin"
    if _NHAY_CAM.search(td + " " + (tin.get("tom_tat") or "")[:200]):
        return "nhạy cảm"
    if len(td) < 18 or td.rstrip().endswith("?") and tin.get("nhom") != "hang":
        return "tiêu đề mở hoặc quá ngắn"
    if not ngach(tin):
        return "ngoài ngách"
    return None


# ---------------------------------------------------------------- gom cụm
def _idf(ds: list[dict]) -> dict[str, float]:
    dem: dict[str, int] = {}
    for t in ds:
        for w in tu_khoa(t["tieu_de"] + " " + (t.get("tom_tat") or "")[:300]):
            dem[w] = dem.get(w, 0) + 1
    n = max(len(ds), 30)
    return {w: math.log(1 + n / c) for w, c in dem.items()}


def _hang(van: str) -> set[str]:
    return {m.lower() for m in _LON.findall(van)}


def giong(a: dict, b: dict, idf: dict[str, float]) -> float:
    """0..1: hai bài cùng một chuyện. Trung bình của (trùng từ hiếm trong tiêu đề) và (tiêu đề này có mặt trong tiêu đề + tóm tắt bài kia)."""
    ta, tb = tu_khoa(a["tieu_de"]), tu_khoa(b["tieu_de"])
    na, nb = ta | tu_khoa((a.get("tom_tat") or "")[:300]), tb | tu_khoa((b.get("tom_tat") or "")[:300])

    def nang(s):
        return sum(idf.get(w, 4.0) for w in s)
    chung = ta & tb
    # cùng một hãng và cùng một số tiền lớn trong ngày: gần như chắc chắn một chuyện dù đặt tiêu đề khác hẳn nhau
    if any(re.fullmatch(r"\d+(\.\d+)?[bt]", w) for w in chung) and _hang(a["tieu_de"]) & _hang(b["tieu_de"]):
        return 0.75
    if len(chung) < 2 and len(ta & nb) + len(tb & na) < 5:
        return 0.0
    td = nang(chung) / max(min(nang(ta), nang(tb)), 1e-6)
    nd = (nang(ta & nb) / max(nang(ta), 1e-6) + nang(tb & na) / max(nang(tb), 1e-6)) / 2
    return 0.5 * td + 0.5 * nd


NGUONG = 0.4


def gom_cum(ds: list[dict], nguong: float = NGUONG) -> list[list[dict]]:
    """Mỗi cụm là một chuyện. Bài mới phải giống bài GẦN NHẤT trong cụm và không quá khác bài đầu cụm, tránh nối chuỗi."""
    idf = _idf(ds)
    cum: list[list[dict]] = []
    for t in sorted(ds, key=lambda x: x["ngay"]):
        tot, dat = nguong, None
        for c in cum:
            g = max(giong(t, x, idf) for x in c)
            if g >= tot and giong(t, c[0], idf) >= nguong * 0.6:
                tot, dat = g, c
        if dat is None:
            cum.append([t])
        else:
            dat.append(t)
    # lượt gộp cuối: hai cụm của cùng một chuyện lớn lên song song
    i = 0
    while i < len(cum):
        j = i + 1
        while j < len(cum):
            g = [giong(x, y, idf) for x in cum[i] for y in cum[j]]
            if max(g) >= nguong + 0.1 and sum(g) / len(g) >= nguong * 0.6:
                cum[i] += cum.pop(j)
            else:
                j += 1
        i += 1
    return cum


def dat_quy_tac_nguon(cum: list[dict], cho_mot_bao: bool = False) -> bool:
    """Đạt khi có thông báo gốc của hãng hoặc từ 2 báo trở lên; `cho_mot_bao` nhận cả tin chỉ một báo uy tín trong danh sách đưa."""
    if any(t.get("nhom") == "hang" for t in cum) or len({t["nguon"] for t in cum}) >= 2:
        return True
    return cho_mot_bao and any(t.get("nhom") == "bao" for t in cum)


# ---------------------------------------------------------------- chấm điểm
_LON = re.compile(r"\b(openai|chatgpt|google|apple|microsoft|meta|amazon|nvidia|tesla|anthropic|claude|gemini|samsung|tiktok|iphone|android|windows|whatsapp|instagram|youtube|intel|spacex|waymo)\b", re.I)
_NONG = [
    ("ra mắt/cập nhật lớn", r"\b(launch(es|ed)?|releas(es|ed)|unveil(s|ed)|introduc(es|ing)|debuts?|rolls? out|rolling out|now available|announc(es|ed|ing))\b", 2),
    ("cấm, kiện, phạt", r"\b(bans?|banned|sues?|sued|lawsuit|fined?|fines|antitrust|court|judge|ruling|ftc|doj|eu|regulators?|settle(s|ment)?)\b", 2),
    ("tiền lớn", r"\$\s?\d+(\.\d+)?\s?(billion|bn|b\b|trillion)|\b(acquires?|acquisition|buys|merger|ipo)\b", 2),
    ("mất an toàn", r"\b(breach|hacked|zero-day|actively exploited|ransomware|stolen|leak(s|ed)?|outage|goes down|emergency|warns?|millions of)\b", 3),
    ("ảnh hưởng việc làm", r"\b(layoffs?|lays? off|job cuts|cutting jobs|replac(e|es|ing) workers)\b", 3),
    ("lần đầu/kỷ lục", r"\b(first[- ]ever|the first|record|biggest|largest|most powerful)\b", 1),
]


_DAI_CHUNG = re.compile(r"\b(android|iphone|ios|windows|chrome|whatsapp|wechat|gmail|instagram|wi-?fi|routers?|smart ?phones?|users'? data|customers?|passwords?|millions?)\b", re.I)


def bai_chinh(cum: list[dict]) -> dict:
    """Bài dùng làm nguồn chính: thông báo gốc trước, rồi bài báo mới nhất (đủ chi tiết nhất)."""
    return sorted(cum, key=lambda t: (t.get("nhom") != "hang", t["ngay"]), reverse=False)[0] if any(t.get("nhom") == "hang" for t in cum) \
        else max(cum, key=lambda t: t["ngay"])


def cham_diem(cum: list[dict], bay_gio: datetime | None = None) -> tuple[float, list[str]]:
    """Điểm = số báo cùng đưa + tầm ảnh hưởng + loại sự kiện + độ mới. Trả về (điểm, lý do)."""
    bay_gio = bay_gio or datetime.now(timezone.utc)
    c = bai_chinh(cum)
    so_nguon = len({t["nguon"] for t in cum})
    diem, ly = 2.5 * (so_nguon - 1), [f"{so_nguon} nguồn"]
    van = " ".join(t["tieu_de"] for t in cum)
    if _LON.search(van):
        diem += 2
        ly.append("hãng/sản phẩm nhiều người dùng")
    for ten, mau, d in _NONG:
        if re.search(mau, van, re.I):
            diem += d
            ly.append(ten)
    if c.get("nhom") == "hang" and so_nguon == 1:
        diem -= 1.5                     # chỉ hãng tự nói, chưa báo nào thấy đáng đưa
    if re.search(r"\b(flaw|cve-\S+|vulnerabilit(y|ies)|rce|exploit(s|ed|ation)?|malware|botnet|backdoors?|npm|pypi)\b", van, re.I) and not _DAI_CHUNG.search(van):
        diem -= 4                       # lỗ hổng phần mềm máy chủ: đúng nhưng người xem phổ thông không dùng tới
        ly.append("chuyên môn hẹp")
    ngay = datetime.strptime(max(t["ngay"] for t in cum), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    diem += max(0.0, 1.5 - (bay_gio - ngay).total_seconds() / 3600 / 10)
    return round(diem, 2), ly


def chon_da_dang(ung: list[dict], n: int) -> list[dict]:
    """Chọn `n` tin điểm cao nhất nhưng không quá 2 tin về cùng một hãng và không quá 3 tin cùng mảng (an ninh mạng tối đa 2)."""
    ra, hang, mang = [], {}, {}
    for t in ung:
        ten = {m.lower() for m in re.findall(_LON, t["tieu_de"])}
        if any(hang.get(x, 0) >= 2 for x in ten) or mang.get(t.get("mang"), 0) >= (2 if t.get("mang") == "SECURITY" else max(3, n - 2)):
            continue
        ra.append(t)
        mang[t.get("mang")] = mang.get(t.get("mang"), 0) + 1
        for x in ten:
            hang[x] = hang.get(x, 0) + 1
        if len(ra) >= n:
            return ra
    for t in ung:                        # thiếu thì lấy thêm theo điểm
        if len(ra) >= n:
            break
        if t not in ra:
            ra.append(t)
    return ra
