"""Dựng video dài (ngang, có chương) của một tập: mỗi câu một cảnh khớp nội dung; thẻ chữ do code vẽ (tên chương, trích dẫn, sơ đồ tên riêng, mốc năm)."""
from __future__ import annotations

import logging
import re
from pathlib import Path

from kenh_chung import bien_tap, cau_hinh, dung_video, giong_doc, thumbnail

from . import hinh

log = logging.getLogger("kenh_sach_kinh_dien.dung")
NEN = "dong_muc"
NHAN = {"mo": None, "boi_canh": "THE AUTHOR", "cot_truyen": "THE STORY", "chu_de": "THEME", "hom_nay": "TODAY", "ket": "ONE LAST QUESTION"}

_NAM = [
    (re.compile(r"\b(\d{1,3}(?:,\d{3})+|\d{3,6})\s+years\s+ago\b", re.I), lambda m: (f"{m[1]} years ago", 2000 - float(m[1].replace(",", "")))),
    (re.compile(r"\b(\d{1,2},\d{3}|\d{1,5})\s*(BCE|BC)\b"), lambda m: (f"{m[1]} {m[2]}", -float(m[1].replace(",", "")))),
    (re.compile(r"\b(\d{1,2}(?:st|nd|rd|th))[ -]century\s*(BCE|BC)\b", re.I), lambda m: (f"{m[1]} century {m[2].upper()}", -(int(re.sub(r"\D", "", m[1])) - .5) * 100)),
    (re.compile(r"\b(?:AD|CE)\s*(\d{1,4})\b|\b(\d{1,4})\s*(?:AD|CE)\b"), lambda m: (f"AD {m[1] or m[2]}", float(m[1] or m[2]))),
    (re.compile(r"\b(\d{1,2}(?:st|nd|rd|th))[ -]century\b", re.I), lambda m: (f"{m[1]} century", (int(re.sub(r"\D", "", m[1])) - .5) * 100)),
    (re.compile(r"\b(?:in|by|around|of|from|until|since|early|late|after|before|year|between|during)\s+((?:1\d|20)\d\d|[2-9]\d\d)\b(?!\s*(?:,\d|%|[a-z]*\s?(?:men|people|"
                r"soldiers|ships|kilomet|miles|met|feet|tons|years|copies|pages|troops|horse)|\s+[a-z]{3,}s\b))", re.I), lambda m: (m[1], float(m[1]))),
]
_KHONG_TEN = set("""The And But For With From When While After Before Then They Their There This That These Those What Which Who Whom Whose Where Why How Chapter Part
Book Volume Act Monday Tuesday Wednesday Thursday Friday Saturday Sunday January February March April May June July August September October November December
English French German Italian Spanish Russian American British European London Paris God Lord Mister Sir Lady Mrs Miss Dear Yes Not Its His Her She Him Our
Some Many Most Each Every After Although Because Since Though Once Soon Still Even Only Both Either Neither Another Such""".split())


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


def tim_ten_rieng(chuong: list[dict], tap: dict, toi_da: int = 6) -> list[str]:
    """Tên riêng (nhân vật, địa danh) được nhắc từ 2 lần trở lên trong các hồi cốt truyện, trừ chữ trong tên sách và tên tác giả."""
    bo = {w.lower() for w in re.findall(r"[\w']+", tap["tieu_de"] + " " + tap["tac_gia"])}
    dem: dict[str, int] = {}
    giua: set[str] = set()                    # từ viết hoa ở giữa câu ít nhất một lần mới tính là tên riêng (từ đầu câu như "Then", "Later" thì không)
    for ch in chuong:
        if ch.get("loai") != "cot_truyen":
            continue
        for c in ch["cau"]:
            for m in re.finditer(r"\b([A-ZÀ-Ỹ][a-zà-ỹ'’-]{2,})", c):
                t = re.sub(r"['’]s$", "", m.group(1))
                if t in _KHONG_TEN or t.lower() in bo:
                    continue
                dem[t] = dem.get(t, 0) + 1
                if re.search(r"[a-zà-ỹ,;:]\s*$", c[:m.start()]):
                    giua.add(t)
    dem = {t: n for t, n in dem.items() if t in giua}
    return [t for t, n in sorted(dem.items(), key=lambda kv: (-kv[1], kv[0])) if n >= 2][:toi_da]


def ve_so_do(cfg: dict, ten_sach: str, ten: list[str], out: Path, rong: int = 1920, cao: int = 1080) -> Path:
    """Sơ đồ đơn giản: tên sách ở giữa, các tên riêng quanh nó nối bằng đường nét. Vẽ bằng Pillow, không dùng hình của ai."""
    import math

    from PIL import Image, ImageDraw, ImageFont
    m = cfg["mau"]
    nen, vien, chu = tuple(m["the_nen"]), tuple(m["the_vien"]), tuple(m["the_chu"])
    im = Image.new("RGB", (rong, cao), nen)
    d = ImageDraw.Draw(im)
    font = cau_hinh.duong_font(cfg)
    cx, cy = rong // 2, cao // 2 + 20
    pos = []
    for i, t in enumerate(ten):
        a = -math.pi / 2 + 2 * math.pi * i / len(ten) + 0.35
        pos.append((cx + int(math.cos(a) * 640), cy + int(math.sin(a) * 340), t))
    for x, y, _ in pos:
        d.line((cx, cy, x, y), fill=vien, width=5)
    ft = ImageFont.truetype(font, 56)
    gia = ImageFont.truetype(font, 62)
    ds, cur = [], ""
    for w in ten_sach.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=ft) <= 440 or not cur:
            cur = t
        else:
            ds.append(cur)
            cur = w
    ds.append(cur)
    h = len(ds) * 70 + 70
    d.rounded_rectangle((cx - 280, cy - h // 2, cx + 280, cy + h // 2), 40, fill=vien)
    for i, ln in enumerate(ds):
        d.text((cx, cy - h // 2 + 35 + i * 70 + 35), ln, font=ft, fill=nen, anchor="mm")
    for x, y, t in pos:
        w = int(d.textlength(t, font=gia)) + 80
        d.rounded_rectangle((x - w // 2, y - 52, x + w // 2, y + 52), 30, fill=nen, outline=vien, width=6)
        d.text((x, y), t, font=gia, fill=chu, anchor="mm")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    return out


def ke_hoach(chuong: list[dict], anh: list[dict], tap: dict, thu_muc: Path, cfg: dict) -> list[dict]:
    """Cảnh cho từng câu. Ưu tiên: biển chương -> thẻ trích dẫn -> sơ đồ tên riêng -> mốc năm mới -> số liệu -> ảnh tư liệu -> câu lớn.
    Mốc năm/số không dày quá: giữa hai cảnh đồ hoạ cùng loại phải có cảnh khác."""
    cac_nam = []
    for ch in chuong:
        for c in ch["cau"]:
            n = tim_nam(c)
            if n and n[0] not in [x[0] for x in cac_nam]:
                cac_nam.append(n)
    thu_tu = [x[0] for x in sorted(cac_nam, key=lambda x: x[1])]
    canh, dung, truoc_anh, da_nam, da_so, da_hinh = [], {}, None, set(), set(), []
    tong_cau = sum(len(c["cau"]) for c in chuong)
    lap = max(2, min(5, -(-int(tong_cau * 0.7) // max(len(anh), 1))))
    loai_gan: list[str] = []
    ten_rieng = tim_ten_rieng(chuong, tap)
    ten_rieng = ten_rieng if len(ten_rieng) >= 4 else []
    da_so_do = False

    def vua_co(loai, n):
        return loai in loai_gan[-n:]
    dem_chuong = {}
    for ci, ch in enumerate(chuong):
        loai_ch = ch.get("loai", "")
        dem_chuong[loai_ch] = dem_chuong.get(loai_ch, 0) + 1
        for i, c in enumerate(ch["cau"]):
            d = None
            if i == 0:
                if loai_ch == "mo":
                    nhan = cfg["kenh"]["ten"].upper()
                elif loai_ch == "cot_truyen":
                    nhan = f"THE STORY · PART {dem_chuong[loai_ch]}"
                elif loai_ch == "chu_de":
                    nhan = f"THEME {dem_chuong[loai_ch]}"
                else:
                    nhan = NHAN.get(loai_ch) or f"CHAPTER {ci}"
                d = {"loai": "mo_dau", "nhan": nhan, "chu": ch["ten"], "noi_bat": bien_tap.tu_noi_bat(ch["ten"], 2), "hinh": bien_tap.chon_hinh(ch["ten"])}
            elif i in ch.get("trich", []):
                d = {"loai": "cau_lon", "hinh": "loi_noi"}
            if d is None and ten_rieng and not da_so_do and loai_ch == "cot_truyen" and i == 1 and len(c.split()) >= 8:
                da_so_do = True
                f = ve_so_do(cfg, tap["tieu_de"], ten_rieng, thu_muc / "so_do.png")
                canh.append({"media": str(f), "cau": [c]})
                loai_gan.append("so_do")
                continue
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


def dung_dai(cfg: dict, tap: dict, kb: dict, anh: list[dict], thu_muc: Path, nhuong=None, tien_do=None) -> dict:
    """Video ngang có chương. Trả về {"video","thoi_luong","moc": [(giây, tên chương)]}."""
    canh = ke_hoach(kb["chuong"], anh, tap, thu_muc / "hinh", cfg)
    tg = _doc(cfg, dung_video.gom_cau(canh), thu_muc / "dai.wav")
    moc, i = [], 0
    for ch in kb["chuong"]:
        moc.append((tg[i]["start"] if i else 0.0, ch["ten"]))
        i += len(ch["cau"])
    out = thu_muc / "dai.mp4"
    dung_video.dung(canh, thu_muc / "dai.wav", tg, out, khung="dai", cfg=cfg, tieu_de=None, nhuong=nhuong, tien_do=tien_do)
    return {"video": out, "thoi_luong": tg[-1]["end"], "moc": moc}


_NGAN = {"Strange Case of Dr Jekyll and Mr Hyde": "Jekyll and Hyde", "Twenty Thousand Leagues Under the Seas": "20,000 Leagues",
         "A Portrait of the Artist as a Young Man": "Portrait of the Artist", "Narrative of the Life of Frederick Douglass": "Frederick Douglass",
         "The Autobiography of Benjamin Franklin": "Franklin's Autobiography", "The Varieties of Religious Experience": "Religious Experience",
         "The Wonderful Wizard of Oz": "Wizard of Oz", "Around the World in Eighty Days": "Around the World",
         "Relativity: The Special and General Theory": "Relativity", "Adventures of Huckleberry Finn": "Huckleberry Finn", "The Adventures of Tom Sawyer": "Tom Sawyer",
         "The Adventures of Sherlock Holmes": "Sherlock Holmes", "The Memoirs of Sherlock Holmes": "Sherlock Holmes Memoirs", "The Adventures of Pinocchio": "Pinocchio",
         "The House of the Seven Gables": "Seven Gables", "The Hound of the Baskervilles": "Hound of Baskervilles", "The Rubaiyat of Omar Khayyam": "Rubaiyat",
         "The Hunchback of Notre-Dame": "Hunchback of Notre-Dame", "The Sorrows of Young Werther": "Young Werther", "The Souls of Black Folk": "Souls of Black Folk",
         "The Importance of Being Earnest": "Being Earnest", "The Man Who Was Thursday": "Man Who Was Thursday", "The Federalist Papers": "Federalist Papers",
         "The Phantom of the Opera": "Phantom of the Opera", "Alice's Adventures in Wonderland": "Alice in Wonderland", "The Communist Manifesto": "Communist Manifesto",
         "The Mayor of Casterbridge": "Mayor of Casterbridge", "Far from the Madding Crowd": "Madding Crowd", "The Prisoner of Zenda": "Prisoner of Zenda",
         "The Picture of Dorian Gray": "Dorian Gray", "The Voyage of the Beagle": "Voyage of the Beagle", "The Last of the Mohicans": "Last of the Mohicans"}
_NOI = {"of", "the", "and", "in", "to", "a", "an", "as", "from", "with", "for", "on", "at", "by"}


def chu_tieu_de(tieu_de: str) -> str:
    """Tên sách rút gọn còn 1-4 từ trọn nghĩa cho thumbnail."""
    t = re.sub(r"\s*\(.*?\)", "", tieu_de).strip()
    if t in _NGAN:
        return _NGAN[t]
    t = t.split(":")[0]
    t = re.sub(r"^(The|A|An) ", "", t)
    tu = t.split()[:4]
    while len(tu) > 1 and tu[-1].lower() in _NOI:
        tu.pop()
    return " ".join(tu)


def tao_thumbnail(cfg: dict, tap: dict, kb: dict, anh: list[dict], out: Path) -> Path:
    """Ảnh tư liệu khớp tên sách nhất (ưu tiên ảnh ngang) + tên sách to + 3-4 chữ hook (tô màu nhấn); không có ảnh thì nền màu kênh."""
    tieu = chu_tieu_de(tap["tieu_de"])
    hook = (kb.get("hook_thumb") or "THE STORY EXPLAINED").split()[:4]
    chu = f"{tieu} {' '.join(hook)}"
    nen = None
    if anh:
        from PIL import Image

        def diem(i):
            with Image.open(anh[i]["file"]) as im:
                ngang = im.width >= im.height * 1.2
            return len(hinh.tu_khoa(tap["tieu_de"] + " " + tap["tac_gia"]) & anh[i]["tu"]) + (0.8 if ngang else 0) - i * 0.1
        nen = anh[max(range(len(anh)), key=diem)]["file"]
    return thumbnail.tao(nen, chu, out, cfg, so_tu_nhan=len(hook))
