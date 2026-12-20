"""Dựng video dài (ngang, có chương) và Short (dọc) của một tập: mỗi câu một cảnh khớp nội dung."""
from __future__ import annotations

import logging
import re
from pathlib import Path

from kenh_chung import bien_tap, dung_video, giong_doc, thumbnail

from . import ban_do, hinh

log = logging.getLogger("kenh_lich_su.dung")
NEN = "dong_muc"

_NAM = [
    (re.compile(r"\b(\d+(?:\.\d+)?)\s+million\s+years\s+ago\b", re.I), lambda m: (f"{m[1]} million years ago", 2000 - float(m[1]) * 1e6)),
    (re.compile(r"\b(\d{1,3}(?:,\d{3})+|\d{3,6})\s+years\s+ago\b", re.I), lambda m: (f"{m[1]} years ago", 2000 - float(m[1].replace(",", "")))),
    (re.compile(r"\b(\d{1,2},\d{3}|\d{1,5})\s*(BCE|BC)\b"), lambda m: (f"{m[1]} {m[2]}", -float(m[1].replace(",", "")))),
    (re.compile(r"\b(\d{1,2}(?:st|nd|rd|th))[ -]century\s*(BCE|BC)\b", re.I), lambda m: (f"{m[1]} century {m[2].upper()}", -(int(re.sub(r"\D", "", m[1])) - .5) * 100)),
    (re.compile(r"\b(?:AD|CE)\s*(\d{1,4})\b|\b(\d{1,4})\s*(?:AD|CE)\b"), lambda m: (f"AD {m[1] or m[2]}", float(m[1] or m[2]))),
    (re.compile(r"\b(\d{1,2}(?:st|nd|rd|th))[ -]century\b", re.I), lambda m: (f"{m[1]} century", (int(re.sub(r"\D", "", m[1])) - .5) * 100)),
    (re.compile(r"\b(?:in|by|around|of|from|until|since|early|late|after|before|year|between|during)\s+((?:1\d|20)\d\d|[2-9]\d\d)\b(?!\s*(?:,\d|%|[a-z]*\s?(?:men|people|"
                r"soldiers|ships|kilomet|miles|met|feet|tons|years|chariots|troops|horse)|\s+[a-z]{3,}s\b))", re.I), lambda m: (m[1], float(m[1]))),
]


def tim_nam(cau: str) -> tuple[str, float] | None:
    """Mốc thời gian đầu tiên của câu: (chữ hiển thị, giá trị để xếp thứ tự; trước Công nguyên là số âm)."""
    for mau, doc in _NAM:
        m = mau.search(cau)
        if m:
            return doc(m)
    return None


def _bo_nam(cau: str) -> str:
    """Xoá các mốc thời gian để số năm không bị dựng thành thẻ số liệu."""
    for mau, _ in _NAM:
        cau = mau.sub(" ", cau)
    return re.sub(r"\b(1\d|20)\d\d\b|\b\d{1,2}(st|nd|rd|th)\b", " ", cau)


def ke_hoach(chuong: list[dict], anh: list[dict], dia_danh: dict, khung: str, thu_muc: Path, cfg: dict, *, short: bool = False) -> list[dict]:
    """Cảnh cho từng câu. Ưu tiên: biển chương -> bản đồ (địa danh mới) -> mốc năm mới -> số liệu -> ảnh tư liệu -> câu lớn.
    Bản đồ/năm/số không dày quá: giữa hai cảnh đồ hoạ cùng loại phải có cảnh khác."""
    k = dung_video.KHO[khung]
    cac_nam = []
    for ch in chuong:
        for c in ch["cau"]:
            n = tim_nam(c)
            if n and n[0] not in [x[0] for x in cac_nam]:
                cac_nam.append(n)
    thu_tu = [x[0] for x in sorted(cac_nam, key=lambda x: x[1])]
    canh, dung, truoc_anh, da_dia, da_nam, da_so, da_hinh = [], {}, None, set(), set(), set(), []
    tong_cau = sum(len(c["cau"]) for c in chuong)
    lap = max(2, min(5, -(-int(tong_cau * 0.7) // max(len(anh), 1))))
    loai_gan: list[str] = []

    def vua_co(loai, n):
        return loai in loai_gan[-n:]
    for ci, ch in enumerate(chuong):
        for i, c in enumerate(ch["cau"]):
            d = None
            if i == 0 and not (short and anh):
                nhan = cfg["kenh"]["ten"].upper() if ci == 0 else "EPILOGUE" if ci == len(chuong) - 1 else f"CHAPTER {ci}"
                d = {"loai": "mo_dau", "nhan": nhan, "chu": ch["ten"], "noi_bat": bien_tap.tu_noi_bat(ch["ten"], 2), "hinh": bien_tap.chon_hinh(ch["ten"])}
            if d is None and not vua_co("ban_do", 1 if short else 3) and len(c.split()) >= 7:
                t = ban_do.tim_dia_danh(c, dia_danh)
                if t and t not in da_dia:
                    da_dia.add(t)
                    f, diem = ban_do.ve(*dia_danh[t], k["W"], k["H"], {"nen": cfg["mau"]["the_nen"], "nhan": cfg["mau"]["nhan"]},
                                        thu_muc / f"bd_{khung}_{len(da_dia)}.png")
                    d = {"loai": "ban_do", "anh": str(f), "diem": diem, "ten": t, "zoom": 2.0}
            if d is None and not vua_co("moc_nam", 2):
                n = tim_nam(c)
                if n and n[0] not in da_nam:
                    da_nam.add(n[0])
                    vt = thu_tu.index(n[0])
                    a = max(0, min(vt - 3, len(thu_tu) - 7))         # thước chỉ hiện 7 mốc quanh mốc này
                    d = {"loai": "moc_nam", "nam": n[0], "cac": thu_tu[a:a + 7], "vi_tri": vt - a}
            if d is None and not vua_co("so_lieu", 4) and not re.search(r"\bminus\b", c):      # số âm lên hình sẽ mất dấu
                s = bien_tap.tim_so_en(_bo_nam(c))
                if s and s[0] not in da_so:
                    da_so.add(s[0])
                    d = {"loai": "so_lieu", "so": s[0], "nhan": s[1]}
            if d is None:
                j, diem = hinh.chon_anh(c, anh, dung, truoc_anh, lap)
                # không có ảnh khớp và vừa chiếu hai ảnh liền: dùng câu lớn cho đỡ lạc đề
                if j is not None and not (diem < 0.15 and loai_gan[-2:] == ["anh", "anh"]):
                    dung[j] = dung.get(j, 0) + 1
                    truoc_anh = j
                    canh.append({"media": str(anh[j]["file"]), "cau": [c]})
                    loai_gan.append("anh")
                    continue
                h = bien_tap.chon_hinh(c, da_hinh)
                da_hinh.append(h)
                d = {"loai": "cau_lon", "hinh": h}
            d["nen"] = NEN
            canh.append({"dong": d, "cau": [c]})
            loai_gan.append(d["loai"])
    return canh


def _doc(cfg: dict, cau: list[str], wav: Path, toc_do: float | None = None) -> list[dict]:
    g = cfg["giong"]
    return giong_doc.doc(cau, g["lang"], g.get("voice") or None, wav, toc_do=toc_do or float(g.get("toc_do", 1.0)),
                         khoang_lang=g.get("khoang_lang_giay", 0.3), phat_am=g.get("phat_am") or None)


def dung_dai(cfg: dict, tap: dict, kb: dict, anh: list[dict], dia_danh: dict, thu_muc: Path, nhuong=None, tien_do=None) -> dict:
    """Video ngang có chương. Trả về {"video","thoi_luong","moc": [(giây, tên chương)]}."""
    canh = ke_hoach(kb["chuong"], anh, dia_danh, "dai", thu_muc / "hinh", cfg)
    tg = _doc(cfg, dung_video.gom_cau(canh), thu_muc / "dai.wav")
    moc, i = [], 0
    for ch in kb["chuong"]:
        moc.append((tg[i]["start"] if i else 0.0, ch["ten"]))
        i += len(ch["cau"])
    out = thu_muc / "dai.mp4"
    dung_video.dung(canh, thu_muc / "dai.wav", tg, out, khung="dai", cfg=cfg, tieu_de=None, nhuong=nhuong, tien_do=tien_do)
    return {"video": out, "thoi_luong": tg[-1]["end"], "moc": moc}


def dung_short(cfg: dict, tap: dict, kb: dict, anh: list[dict], dia_danh: dict, thu_muc: Path, nhuong=None) -> dict:
    """Short dọc 30-45 giây: dài quá thì bỏ câu sát câu mời, ngắn quá thì đọc thong thả hơn."""
    k = cfg["kich_ban"]
    cau, goc = list(kb["short"]), float(cfg["giong"].get("toc_do", 1.0))
    wav = thu_muc / "short.wav"
    for _ in range(8):
        tg = _doc(cfg, cau, wav)
        if tg[-1]["end"] <= k["giay_short_toi_da"] - 0.5 or len(cau) <= 4:
            break
        cau.pop(-2)
    if tg[-1]["end"] < k["giay_short_toi_thieu"]:
        tg = _doc(cfg, cau, wav, max(0.88 * goc, goc * tg[-1]["end"] / (k["giay_short_toi_thieu"] + 0.5)))
    canh = ke_hoach([{"ten": tap["tieu_de"], "cau": cau}], anh, dia_danh, "short", thu_muc / "hinh", cfg, short=True)
    out = thu_muc / "short.mp4"
    dung_video.dung(canh, wav, tg, out, khung="short", cfg=cfg, tieu_de=tap["tieu_de"], nhuong=nhuong)
    return {"video": out, "thoi_luong": tg[-1]["end"], "cau": cau}


def tao_thumbnail(cfg: dict, tap: dict, anh: list[dict], out: Path) -> Path:
    """Ảnh tư liệu khớp tiêu đề nhất (ưu tiên ảnh ngang) + 2-5 từ khoá của tiêu đề; không có ảnh thì thumbnail đồ hoạ."""
    chu = chu_thumbnail(tap["tieu_de"])
    if not anh:
        return thumbnail.tao_do_hoa(chu, bien_tap.chon_hinh(tap["tieu_de"]), out, cfg)
    from PIL import Image

    def diem(i):
        with Image.open(anh[i]["file"]) as im:
            ngang = im.width >= im.height * 1.2
        return len(hinh.tu_khoa(tap["tieu_de"]) & anh[i]["tu"]) + (0.8 if ngang else 0) - i * 0.1          # cụm tìm đầu tiên là hình tiêu biểu nhất của tập
    i = max(range(len(anh)), key=diem)
    return thumbnail.tao(anh[i]["file"], chu, out, cfg, so_tu_nhan=2 if len(chu.split()) > 2 else 1)


def chu_thumbnail(tieu_de: str) -> str:
    """Rút tiêu đề còn 2-5 từ trọn nghĩa."""
    t = re.sub(r"\s*\(.*?\)", "", tieu_de)
    for tach in (": ", " and the ", " and "):
        a, _, b = t.partition(tach)
        if b and 1 <= len(a.split()) <= 5 and len(t.split()) > 5:
            t = a
            break
    t = re.sub(r"^(The|A|An|How the|How) ", "", t)
    tu = t.split()[:6]
    while len(tu) > 2 and tu[-1].lower() in ("of", "the", "and", "in", "to", "a", "than", "was", "from", "into", "its", "first", "moves", "invade", "conquers", "unites"):
        tu.pop()
    return " ".join(tu)
