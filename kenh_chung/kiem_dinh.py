"""Tự kiểm kịch bản: mọi con số, năm, ngày, tên riêng viết hoa (EN và VI) trong kịch bản phải có trong nguồn.

    loi = kiem_dinh.kiem_tra_du_kien(kich_ban, van_ban_nguon)   # [] = đạt
Chuẩn hoá số: 1,000 = 1000 = 1.000 = "one thousand"; "2 million" = 2.000.000; ngày "10 tháng 12" = "10/12" = "December 10".
"""
from __future__ import annotations

import re
import unicodedata
from typing import Iterable

THANG_EN = {"january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8,
            "september": 9, "october": 10, "november": 11, "december": 12,
            "jan": 1, "feb": 2, "mar": 3, "apr": 4, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "sept": 9,
            "oct": 10, "nov": 11, "dec": 12}
_THANG_TEN = "|".join(sorted((k for k in THANG_EN if k != "may"), key=len, reverse=True)) + "|may"
_SO_TU = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
          "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
          "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30,
          "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
_BAC = {"hundred": 100, "thousand": 1_000, "million": 1_000_000, "billion": 1_000_000_000,
        "trillion": 1_000_000_000_000}
_BAC_SO = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12, "k": 1e3,
           "nghin": 1e3, "ngan": 1e3, "trieu": 1e6, "ty": 1e9}
_STOP_HOA = {"i", "i'm", "i'll", "i've", "i'd", "mr", "mrs", "ms", "dr", "st", "vs", "ok", "tv", "ai", "us", "uk",
             "eu", "un", "ceo", "the", "a", "an", "and", "of"}


def _bo_dau(s: str) -> str:
    s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower()


def _chuan_so(tok: str) -> float | None:
    """'1,000' -> 1000; '1.000' -> 1000; '3,5' -> 3.5; '3.14' -> 3.14; '1,234.5' -> 1234.5."""
    t = tok.strip(".,")
    if not t:
        return None
    if "." in t and "," in t:
        if t.rfind(".") > t.rfind(","):
            t = t.replace(",", "")
        else:
            t = t.replace(".", "").replace(",", ".")
    elif "," in t:
        phan = t.split(",")
        t = t.replace(",", "") if all(len(p) == 3 for p in phan[1:]) else t.replace(",", ".")
    elif t.count(".") >= 1:
        phan = t.split(".")
        if len(phan) >= 2 and all(len(p) == 3 for p in phan[1:]) and len(phan[0]) <= 3:
            t = t.replace(".", "")  # kiểu Việt: 1.000 = 1000
    try:
        return float(t)
    except ValueError:
        return None


def _khoa_so(v: float) -> str:
    return str(int(v)) if abs(v - round(v)) < 1e-9 else f"{v:.6g}"


_RE_SO = re.compile(r"(?<![\w])(\d[\d.,]*\d|\d)(?:\s*(thousand|million|billion|trillion|nghìn|ngàn|triệu|tỷ|tỉ|k)\b)?",
                    re.I)
_RE_NGAY_VI = re.compile(r"(?:ngày\s+)?(\d{1,2})\s+tháng\s+(\d{1,2})(?:\s+(?:năm\s+)?(\d{4}))?", re.I)
_RE_NGAY_EN1 = re.compile(rf"\b({_THANG_TEN})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s+(\d{{4}}))?\b", re.I)
_RE_NGAY_EN2 = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_THANG_TEN})\b\.?(?:,?\s+(\d{{4}}))?", re.I)
_RE_NGAY_SO = re.compile(r"(?<![\d/])(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?(?![\d/])")
_RE_THANG_VI = re.compile(r"tháng\s+(\d{1,2})\b", re.I)


def _tach_ngay(text: str) -> tuple[str, set[frozenset], set[int]]:
    """Rút các ngày ra khỏi văn bản. Trả về (văn bản còn lại, tập {ngày,tháng}, tập tháng riêng lẻ)."""
    ngay: set[frozenset] = set()
    thang: set[int] = set()

    def them(a: int, b: int):
        if 1 <= a <= 31 and 1 <= b <= 31:
            ngay.add(frozenset((a, b)))
            ngay.add(frozenset((a, b, "x")))  # dấu hiệu "là ngày"

    def vi(m):
        them(int(m.group(1)), int(m.group(2)))
        if m.group(3):
            ngay.add(frozenset((int(m.group(3)), "nam")))
        return " "

    def en1(m):
        them(THANG_EN[m.group(1).lower().rstrip(".")], int(m.group(2)))
        return " "

    def en2(m):
        them(int(m.group(1)), THANG_EN[m.group(2).lower().rstrip(".")])
        return " "

    def so(m):
        them(int(m.group(1)), int(m.group(2)))
        return " "

    text = _RE_NGAY_VI.sub(vi, text)
    text = _RE_NGAY_EN1.sub(en1, text)
    text = _RE_NGAY_EN2.sub(en2, text)
    text = _RE_NGAY_SO.sub(so, text)
    for m in _RE_THANG_VI.finditer(text):
        thang.add(int(m.group(1)))
    for m in re.finditer(rf"\b({_THANG_TEN})\b", text, re.I):
        w = m.group(1)
        if w.lower() == "may" and w != "May":
            continue
        thang.add(THANG_EN[w.lower()])
    return text, ngay, thang


def _so_tu_chu(text: str) -> list[tuple[float, bool]]:
    """Số viết bằng chữ tiếng Anh: [(giá trị, có_cụm_lớn)] ; 'twenty five' = 25, 'one thousand' = 1000."""
    tu = re.findall(r"[a-z]+", _RE_SO.sub(" ", text).lower())  # bỏ số dạng chữ số (kể cả "2.5 million")
    kq, i = [], 0
    while i < len(tu):
        if tu[i] in _SO_TU or tu[i] in _BAC:
            tong, cur, lon, j, co_so = 0, 0, False, i, False
            while j < len(tu) and (tu[j] in _SO_TU or tu[j] in _BAC or (tu[j] == "and" and j + 1 < len(tu)
                                                                      and (tu[j + 1] in _SO_TU))):
                w = tu[j]
                if w == "and":
                    j += 1
                    continue
                if w in _SO_TU:
                    co_so = True
                    cur += _SO_TU[w]
                elif w == "hundred":
                    cur = (cur or 1) * 100
                    lon = True
                else:
                    tong += (cur or 1) * _BAC[w]
                    cur = 0
                    lon = True
                j += 1
            if co_so:  # cụm chỉ có "million" trơ trọi (không có số đi kèm) không tính
                kq.append((float(tong + cur), lon or tong + cur >= 20))
            i = j
        else:
            i += 1
    return kq


def _lay_so(text: str) -> tuple[dict[str, str], set[str]]:
    """Số bằng chữ số: {khoá: chuỗi gốc}; cộng thêm tập khoá số bằng chữ (cho nguồn: tất cả; cho kịch bản: chỉ số lớn)."""
    kq: dict[str, str] = {}
    for m in _RE_SO.finditer(text):
        v = _chuan_so(m.group(1))
        if v is None:
            continue
        bac = m.group(2)
        if bac:
            b = _BAC_SO.get(_bo_dau(bac)) or {"tỷ": 1e9, "tỉ": 1e9}.get(bac.lower())
            if b:
                v *= b
        kq.setdefault(_khoa_so(v), m.group(0).strip())
    return kq, set()


def _tu_viet_hoa(text: str) -> list[tuple[str, str]]:
    """Tên riêng: [(từ đã bỏ dấu & thường, ngữ cảnh)]; bỏ từ đầu câu thường (trừ viết tắt toàn hoa)."""
    kq = []
    for cau in re.split(r"(?<=[.!?…])\s+|\n+", text):
        toks = list(re.finditer(r"[^\W\d_][\w'’-]*", cau, re.U))
        dau = True
        for idx, m in enumerate(toks):
            w = m.group(0)
            la_hoa = w[0].isupper()
            viet_tat = len(w) >= 2 and w.isupper() and w.isalpha()
            bo_so_huu = re.sub(r"['’]s?$", "", w)
            if la_hoa and (not dau or viet_tat):
                if bo_so_huu.lower() not in _STOP_HOA:
                    kq.append((_bo_dau(bo_so_huu), cau.strip()[:90]))
            dau = False
    return kq


def _tu_nguon(text: str) -> set[str]:
    return set(re.findall(r"[^\W_][\w'’-]*", _bo_dau(text), re.U)) | \
        {re.sub(r"['’]s?$", "", t) for t in re.findall(r"[^\W_][\w'’-]*", _bo_dau(text), re.U)}


def _ten_co_trong_nguon(w: str, tu_nguon: set[str]) -> bool:
    if w in tu_nguon or w.rstrip("s") in tu_nguon or w + "s" in tu_nguon:
        return True
    if len(w) >= 5:  # quốc tịch, biến thể: Chinese~China, American~America
        for s in tu_nguon:
            if len(s) >= 4 and s[0] == w[0]:
                n = 0
                for a, b in zip(w, s):
                    if a != b:
                        break
                    n += 1
                if n >= max(4, min(len(w), len(s)) - 3):
                    return True
    return False


def _nguon_so(text: str) -> tuple[set[str], set[frozenset], set[int]]:
    con, ngay, thang = _tach_ngay(text)
    khoa = set(_lay_so(text)[0])  # nguồn: tính cả số nằm trong ngày
    for v, _lon in _so_tu_chu(text):
        khoa.add(_khoa_so(v))
    for f in ngay:
        for x in f:
            if isinstance(x, int):
                khoa.add(str(x))
                thang.add(x)
    return khoa, ngay, thang


def _phang(kich_ban) -> str:
    if isinstance(kich_ban, str):
        return kich_ban
    if isinstance(kich_ban, dict):
        return "\n".join(_phang(v) for v in kich_ban.values())
    if isinstance(kich_ban, Iterable):
        return "\n".join(_phang(v) for v in kich_ban)
    return str(kich_ban)


def kiem_tra_du_kien(kich_ban, van_ban_nguon: str, cho_phep: Iterable[str] = ()) -> list[dict]:
    """Trả về danh sách lỗi `{"loai": "so"|"ngay"|"ten", "gia_tri": ..., "cau": ...}`; rỗng = đạt.

    - `kich_ban`: chuỗi, hoặc list/dict chứa chuỗi (tự duỗi phẳng).
    - `cho_phep`: chuỗi được miễn kiểm (ví dụ tên kênh, năm hiện tại).
    """
    kb = _phang(kich_ban)
    ngoai_le = {_bo_dau(x) for x in cho_phep}
    nguon_so, nguon_ngay, nguon_thang = _nguon_so(van_ban_nguon)
    tu_nguon = _tu_nguon(van_ban_nguon)
    loi: list[dict] = []

    def cau_chua(gia_tri: str) -> str:
        i = kb.find(gia_tri)
        return kb[max(0, i - 40): i + len(gia_tri) + 40].replace("\n", " ") if i >= 0 else ""

    kb_con, ngay_kb, thang_kb = _tach_ngay(kb)
    for f in sorted(ngay_kb, key=lambda x: sorted(map(str, x))):
        if "x" in f or "nam" in f:
            continue
        so_ = sorted(x for x in f if isinstance(x, int))
        if f in nguon_ngay:
            continue
        loi.append({"loai": "ngay", "gia_tri": "/".join(map(str, so_)), "cau": cau_chua(str(so_[0]))})
    for t in sorted(thang_kb):
        if t not in nguon_thang and str(t) not in nguon_so:
            loi.append({"loai": "ngay", "gia_tri": f"tháng {t}", "cau": ""})

    so_kb, _ = _lay_so(kb_con)
    for k, goc in so_kb.items():
        if k in nguon_so or goc in ngoai_le or k in ngoai_le:
            continue
        loi.append({"loai": "so", "gia_tri": goc, "cau": cau_chua(goc.split()[0])})
    for v, lon in _so_tu_chu(kb_con):
        k = _khoa_so(v)
        if lon and k not in nguon_so and k not in ngoai_le:
            loi.append({"loai": "so", "gia_tri": k, "cau": ""})

    da = set()
    for w, ctx in _tu_viet_hoa(kb):
        if w in da or w in ngoai_le or w in _STOP_HOA or w.isdigit():
            continue
        if w in {_bo_dau(k) for k in THANG_EN}:
            continue  # tháng đã kiểm ở trên
        if not _ten_co_trong_nguon(w, tu_nguon):
            da.add(w)
            loi.append({"loai": "ten", "gia_tri": w, "cau": ctx})
    return loi


def tom_tat_loi(loi: list[dict]) -> str:
    """Chuỗi ngắn mô tả lỗi, dùng làm gợi ý khi yêu cầu LLM viết lại."""
    return "; ".join(f"{x['loai']}: {x['gia_tri']}" for x in loi)
