"""Dựng video dài "Earth Today", Short, video chủ đề dự phòng; thumbnail và mô tả YouTube.

Cảnh của một sự kiện: hook -> bản đồ (vòng tròn đúng toạ độ, bán kính theo độ lớn) -> thẻ số liệu (độ lớn, độ sâu)
-> giải thích khoa học (cảnh câu lớn kèm hình vẽ nét) -> bối cảnh. Không bao giờ vẽ chữ ghi nguồn lên hình.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from kenh_chung import bien_tap, dung_video, giong_doc
from kenh_chung import cau_hinh as _ch

from . import ban_do, su_kien

log = logging.getLogger("kenh_trai_dat.dung_ban")
NEN = "dong_muc"

_HINH = [("chan_dong", r"earthquake|quake|seismic|fault|shak|slip|stress|aftershock|tremor|rupture"),
         ("nui", r"volcan|magma|eruption|erupt|lava|ash|crater|caldera|vent|ridge"),
         ("bao", r"storm|cyclone|hurricane|typhoon|wind|tropical"),
         ("mua", r"rain|flood|rainfall|water vapor"),
         ("lua", r"wildfire|fire|burn|flame|smoke"),
         ("song", r"wave|tsunami|sea|ocean|water|tide"),
         ("kinh_lup", r"scientist|measure|monitor|watch|data|satellite|record|instrument|seismograph|study"),
         ("dia_cau", r"plate|continent|world|earth|planet|pacific|collid|crust|mantle|subduct|region|trench|boundary")]
_HINH_RE = [(h, re.compile(p, re.I)) for h, p in _HINH]
HINH_LOAI = {"quake": "chan_dong", "volcano": "nui", "storm": "bao", "wildfire": "lua", "flood": "mua", "landslide": "nui"}


def chon_hinh(cau: str, loai: str, da_dung: list[str]) -> str:
    """Hình vẽ nét hợp ngữ nghĩa Trái Đất; tránh lặp hình của hai cảnh gần nhất."""
    gan = da_dung[-2:]
    tot = [(len(p.findall(cau)), -i, h) for i, (h, p) in enumerate(_HINH_RE) if p.search(cau)]
    for _, _, h in sorted(tot, reverse=True):
        if h not in gan:
            return h
    for h in (HINH_LOAI.get(loai, "dia_cau"), "dia_cau", "kinh_lup"):
        if h not in gan:
            return h
    return "dia_cau"


# ---------------------------------------------------------------- cảnh
def ten_ngan(e: dict) -> str:
    """Tên trên chip bản đồ: thị trấn gần nhất (động đất) hoặc tên sự kiện."""
    if e["loai"] == "quake":
        m = re.match(r"^\d+ km [NSEW]{1,3} of (.+)$", (e.get("vi_tri") or "").strip())
        return (m[1] if m else (e.get("vi_tri") or e["ten"])).strip()[:40]
    return e["ten"][:40]


def canh_ban_do(e: dict, cau: list[str], khung: str, cfg: dict, thu_muc: Path, zoom: float = 2.4) -> dict:
    b = {"short": (1080, 1920), "dai": (1920, 1080)}[khung]
    png, diem, _ = ban_do.ve_su_kien(e, b[0], b[1], cfg, thu_muc / f"bando_{re.sub(r'\W', '_', e['id'])}_{khung}.png", k=2.0)
    return {"dong": {"loai": "ban_do", "anh": str(png), "diem": diem, "ten": ten_ngan(e), "zoom": zoom, "nen": NEN}, "cau": list(cau)}


def canh_the(t: dict) -> dict:
    return {"dong": {"loai": "so_lieu", "so": t["so"], "nhan": t["nhan"], "nen": NEN}, "cau": [t["cau"]]}


def canh_cau_lon(cau: list[str], loai: str, da_hinh: list[str]) -> list[dict]:
    ra = []
    for c in cau:
        h = chon_hinh(c, loai, da_hinh)
        da_hinh.append(h)
        ra.append({"dong": {"loai": "cau_lon", "hinh": h, "nen": NEN}, "cau": [c]})
    return ra


def hoan_chinh(e: dict, kb: dict) -> dict:
    """Ghép phần mô hình viết (hook/why/context) với phần số liệu sinh từ dữ liệu (where/cards)."""
    return {**kb, "where": su_kien.cau_vi_tri(e), "cards": su_kien.so_the(e)}


def canh_su_kien(cfg: dict, e: dict, kb: dict, thu_muc: Path, khung: str, stt: int | None = None, anh_them: list[Path] | None = None) -> list[dict]:
    """Các cảnh của một sự kiện (kb đã qua `hoan_chinh`)."""
    da_hinh: list[str] = []
    canh = canh_cau_lon(kb["hook"], e["loai"], da_hinh)
    canh.append(canh_ban_do(e, kb["where"], khung, cfg, thu_muc))
    canh += [canh_the(t) for t in kb["cards"]]
    canh += canh_cau_lon(kb["why"], e["loai"], da_hinh)
    if kb.get("context"):
        ctx = kb["context"]
        if anh_them and khung == "dai":
            canh.append({"media": str(anh_them[0]), "cau": [ctx[0]]})
            ctx = ctx[1:]
        canh += canh_cau_lon(ctx, e["loai"], da_hinh)
    if stt:
        canh[0]["tieu_de_chuong"] = f"{stt}. {su_kien.ten_chuong(e)}"
    return canh


# ---------------------------------------------------------------- mô tả, tiêu đề
def _hms(giay: float) -> str:
    giay = int(giay)
    h, m, s = giay // 3600, giay % 3600 // 60, giay % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def tieu_de_ngan(t: str, toi_da: int = 70) -> str:
    t = re.sub(r"\s+", " ", t).strip()
    return t if len(t) <= toi_da else t[:toi_da].rsplit(" ", 1)[0].rstrip(",:;-") + "..."


def ngay_chu(d: datetime, day_dai: bool = True) -> str:
    return f"{su_kien.THANG[d.month - 1] if day_dai else su_kien.THANG[d.month - 1][:3]} {d.day}"


def the_tu(cfg: dict, ds: list[dict]) -> list[str]:
    ra, thay = [], set()
    them = ["earthquake", "volcano", "hurricane", "wildfire"] if not ds else []
    for e in ds:
        them += {"quake": ["earthquake", "seismology", "plate tectonics"], "volcano": ["volcano", "eruption", "volcanology"],
                 "storm": ["tropical cyclone", "hurricane", "typhoon"], "wildfire": ["wildfire", "fire"]}.get(e["loai"], [])
    for t in list(cfg["youtube"].get("the_mac_dinh", [])) + them:
        if t.lower() not in thay:
            thay.add(t.lower())
            ra.append(t)
    return ra[:15]


def tieu_de_ban_tin(ds: list[dict], ngay: datetime) -> str:
    duoi = f" | Earth Today, {ngay_chu(ngay, False)}"
    dau = su_kien.ten_chuong(ds[0]) if ds else "Natural events"
    loai = {"quake": "Earthquake", "volcano": "Volcano", "storm": "Storm", "wildfire": "Wildfire"}.get(ds[0]["loai"], "Event") if ds else ""
    them = f" + {len(ds) - 1} more events" if len(ds) > 1 else ""
    return tieu_de_ngan(f"{loai}: {dau}" if loai else dau, 100 - len(duoi) - len(them)) + them + duoi


def mo_ta_ban_tin(cfg: dict, ds: list[dict], moc: list[tuple[float, str]], ngay: datetime, giai_thich: str = "") -> str:
    dong = [f"Earth Today for {ngay_chu(ngay)}, {ngay.year}: the natural events of the past two days, mapped and explained. " +
            "; ".join(su_kien.ten_chuong(e) for e in ds[:4]) + ".", "", "CHAPTERS"]
    dong += [f"{_hms(t)} {nhan}" for t, nhan in moc]
    dong += ["", "Data: U.S. Geological Survey, NASA EONET and NOAA National Hurricane Center (public domain). Maps drawn from Natural Earth public-domain data.",
             "Magnitudes and depths are the agencies' preliminary values and can be revised.", "",
             "#earthquake #volcano #earthscience #plateTectonics #naturalevents"]
    return "\n".join(dong)


# ---------------------------------------------------------------- thumbnail
def tao_thumbnail(cfg: dict, e: dict | None, chu: str, out: str | Path) -> Path:
    """1280x720: bản đồ nhỏ (vòng tròn ở đúng toạ độ sự kiện) bên phải + 3-4 chữ hook bên trái."""
    R, C = 1280, 720
    m = ban_do.mau_ban_do(cfg)
    nen = tuple(cfg["mau"]["the_nen"])
    im = Image.new("RGB", (R, C), tuple(int(c * 0.55) for c in nen))
    d = ImageDraw.Draw(im)
    for y in range(C):
        k = y / C
        d.line((0, y, R, y), fill=tuple(int(c * (0.5 + 0.9 * k)) for c in nen))
    if e is not None:
        tmp = Path(out).with_suffix(".map.png")
        png, _, _ = ban_do.ve_su_kien(e, 640, 640, cfg, tmp, k=1.0, do_rong=46.0)
        mini = Image.open(png).convert("RGB")
        mask = Image.new("L", mini.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, mini.width - 1, mini.height - 1), radius=44, fill=255)
        im.paste(mini, (R - 640 - 40, (C - 640) // 2), mask)
        d.rounded_rectangle((R - 640 - 40, (C - 640) // 2, R - 40, (C + 640) // 2), radius=44, outline=m["nhan"], width=6)
        tmp.unlink(missing_ok=True)
    tu = chu.upper().split()[:4]
    font = _ch.duong_font(cfg)
    rong_chu = 520 if e is not None else R - 120
    for pt in range(190, 60, -6):
        f = ImageFont.truetype(font, pt)
        dong, cur = [], ""
        for w in tu:
            t = (cur + " " + w).strip()
            if d.textlength(t, font=f) <= rong_chu or not cur:
                cur = t
            else:
                dong.append(cur)
                cur = w
        dong.append(cur)
        if len(dong) * pt * 1.12 <= C - 160 and max(d.textlength(x, font=f) for x in dong) <= rong_chu:
            break
    y = (C - len(dong) * int(pt * 1.12)) // 2
    n_nhan = max(1, len(tu) // 2)
    dem = 0
    for ln in dong:
        x = 54
        for w in ln.split():
            dem += 1
            mau = m["nhan"] if dem > len(tu) - n_nhan else m["chu"]
            d.text((x, y), w, font=f, fill=mau, stroke_width=max(3, pt // 28), stroke_fill=(0, 0, 0))
            x += d.textlength(w + " ", font=f)
        y += int(pt * 1.12)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out, "JPEG", quality=90)
    return out


# ---------------------------------------------------------------- video
def _doc(cfg: dict, cau: list[str], wav: Path, toc_do: float | None = None) -> list[dict]:
    g = cfg["giong"]
    return giong_doc.doc(cau, g["lang"], g.get("voice") or None, wav, toc_do=toc_do or g.get("toc_do", 1.0),
                         khoang_lang=g.get("khoang_lang_giay", 0.25), phat_am=g.get("phat_am") or None)


def lam_short(cfg: dict, e: dict, kb: dict, thu_muc: Path, nhuong=None, doc=None) -> dict:
    """Short 1080x1920, 30-50 giây, về một sự kiện. kb đã qua `hoan_chinh`. `doc`: thay giọng đọc (kiểm thử)."""
    thu_muc.mkdir(parents=True, exist_ok=True)
    cau_moi = cfg["short"]["cau_moi"]
    kb = {**kb, "why": list(kb["why"]), "context": list(kb.get("context") or [])}
    wav = thu_muc / "short.wav"
    toc_do = float(cfg["giong"].get("toc_do", 1.0))
    for _ in range(4):
        thuc = kb["hook"] + kb["where"] + [t["cau"] for t in kb["cards"]] + kb["why"][:3] + [cau_moi]
        tg = doc(thuc) if doc else _doc(cfg, thuc, wav, toc_do)
        if tg[-1]["end"] <= cfg["short"]["giay_toi_da"]:
            break
        if len(kb["why"]) > 2:
            kb["why"].pop()
        elif toc_do < 1.12:
            toc_do = min(1.12, toc_do * tg[-1]["end"] / (cfg["short"]["giay_toi_da"] - 1.5))
        else:
            break
        if nhuong:
            nhuong()
    da_hinh: list[str] = []
    canh = canh_cau_lon(kb["hook"], e["loai"], da_hinh)
    canh.append(canh_ban_do(e, kb["where"], "short", cfg, thu_muc))
    canh += [canh_the(t) for t in kb["cards"]]
    canh += canh_cau_lon(kb["why"][:3], e["loai"], da_hinh)
    canh.append({"dong": {"loai": "cau_lon", "hinh": "dia_cau", "nen": NEN}, "cau": [cau_moi]})
    out = thu_muc / "short.mp4"
    tieu = tieu_ngan_man_hinh(kb["title"])
    dung_video.dung(canh, None if doc else wav, tg, out, khung="short", cfg=cfg, tieu_de=tieu, nhuong=nhuong)
    thumb = tao_thumbnail(cfg, e, kb.get("thumb_words") or su_kien.ten_chuong(e), thu_muc / "thumbnail.jpg")
    mo_ta = (" ".join(kb["where"][:1] + [t["cau"] for t in kb["cards"]] + kb["why"][:1]) +
             "\n\nWatch the daily Earth Today video for every natural event of the past two days, mapped and explained.\n\n"
             "Data: U.S. Geological Survey, NASA, NOAA (public domain).\n\n#Shorts #earthquake #earthscience #volcano")
    return {"video": out, "thumbnail": thumb, "tieu_de": kb["title"][:100], "mo_ta": mo_ta, "the": the_tu(cfg, [e]), "thoi_luong": tg[-1]["end"]}


def tieu_ngan_man_hinh(t: str, toi_da: int = 64) -> str:
    t = re.sub(r"\s+", " ", t).strip()
    return t if len(t) <= toi_da else t[:toi_da].rsplit(" ", 1)[0].rstrip(",:;-")


def khung_mo_dau(ngay: datetime, n: int, bien: int = 0) -> tuple[list[str], list[str]]:
    """Câu mở đầu và kết (mẫu, không do mô hình viết); xoay vòng theo `bien` để không lặp khuôn."""
    nd = ngay_chu(ngay)
    mo = [[f"This is Earth Today for {nd}.", f"In the past two days, {n} natural events made the record.", "Here is where they happened, and why."],
          [f"Welcome to Earth Today, {nd}.", f"{n} events from the past two days, each on the map and explained by the science."],
          [f"Earth never stops moving, and here is the proof for {nd}.", f"We have {n} events to map today, and the science behind each one."],
          [f"It is {nd}, and this is Earth Today.", f"{n} natural events, on the map, with the science of why they happened where they did."]][bien % 4]
    ket = [["That was Earth Today.", "Subscribe, and see you tomorrow."], ["That is the planet for today.", "Subscribe, and come back tomorrow for more."]][bien % 2]
    return mo, ket


def lam_ban_tin(cfg: dict, cac_muc: list[dict], giai_thich: dict | None, thu_muc: Path, ngay: datetime, nhuong=None, tien_do=None,
                bien: int = 0, doc=None, anh: dict | None = None) -> dict:
    """Video dài 1920x1080. cac_muc: [{"e": sự kiện, "kb": kịch bản đã `hoan_chinh`}] theo thứ tự phát.
    giai_thich: {"tieu_de": str, "cau": [str]} cho mục "Earth explained" (hoặc None). `doc`: thay giọng đọc (kiểm thử)."""
    thu_muc.mkdir(parents=True, exist_ok=True)
    ds = [m["e"] for m in cac_muc]
    mo, ket = khung_mo_dau(ngay, len(cac_muc), bien)
    canh, dau_chuong = [], []
    tong_quan = ban_do.ve_tong_quan(ds, cfg, thu_muc / "tong_quan.png")
    canh.append({"dong": {"loai": "mo_dau", "nhan": "EARTH TODAY", "chu": f"{ngay_chu(ngay)}: {len(ds)} events on the map",
                          "noi_bat": [str(len(ds)), "events"], "hinh": "dia_cau", "nen": NEN}, "cau": mo[:1]})
    canh.append({"media": str(tong_quan), "cau": mo[1:]})
    so_cau = len(mo)
    for i, m in enumerate(cac_muc, 1):
        cs = canh_su_kien(cfg, m["e"], m["kb"], thu_muc, "dai", i, (anh or {}).get(m["e"]["id"]))
        dau_chuong.append(so_cau)
        so_cau += sum(len(c["cau"]) for c in cs)
        canh += cs
    if giai_thich:
        da_hinh: list[str] = []
        cs = canh_cau_lon(giai_thich["cau"], "quake", da_hinh)
        cs[0]["tieu_de_chuong"] = "Earth explained"
        dau_chuong.append(so_cau)
        so_cau += len(giai_thich["cau"])
        canh += cs
    canh.append({"dong": {"loai": "cau_lon", "hinh": "dia_cau", "nen": NEN}, "cau": ket})
    cau_tat_ca = dung_video.gom_cau(canh)
    wav = thu_muc / "ban_tin.wav"
    if nhuong:
        nhuong()
    tg = (doc(cau_tat_ca) if doc else _doc(cfg, cau_tat_ca, wav))
    moc = [(0.0, "Intro and map")] + [(tg[dau_chuong[i]]["start"], su_kien.ten_chuong(m["e"])) for i, m in enumerate(cac_muc)]
    if giai_thich:
        moc.append((tg[dau_chuong[-1]]["start"], "Earth explained: " + tieu_de_ngan(giai_thich["tieu_de"], 60)))
    tieu = tieu_de_ban_tin(ds, ngay)
    out = thu_muc / "ban_tin.mp4"
    dung_video.dung(canh, None if doc else wav, tg, out, khung="dai", cfg=cfg, tieu_de=tieu, nhuong=nhuong, tien_do=tien_do)
    top = max(cac_muc, key=lambda m: m["e"].get("diem", 0))
    chu = (top["kb"].get("thumb_words") or su_kien.ten_chuong(top["e"]))
    thumb = tao_thumbnail(cfg, top["e"], chu, thu_muc / "thumbnail.jpg")
    return {"video": out, "thumbnail": thumb, "tieu_de": tieu, "mo_ta": mo_ta_ban_tin(cfg, ds, moc, ngay), "the": the_tu(cfg, ds),
            "thoi_luong": tg[-1]["end"], "moc": moc, "cau": cau_tat_ca}


def lam_chu_de(cfg: dict, cd: dict, kb: dict, thu_muc: Path, ngay: datetime, nhuong=None, tien_do=None, doc=None) -> dict:
    """Video dài giải thích một chủ đề khoa học Trái Đất (khi ít hơn 3 sự kiện đáng kể)."""
    thu_muc.mkdir(parents=True, exist_ok=True)
    cau = kb["hook"] + kb["body"] + kb["recap"]
    canh = bien_tap.ke_hoach(cau, kb["title"], "EARTH EXPLAINED", tim_so=bien_tap.tim_so_en, nen=NEN, mo_dau=True)
    for c in canh:                                   # hình vẽ nét hợp ngữ nghĩa Trái Đất thay cho bảng hình chung
        if c["dong"]["loai"] == "cau_lon":
            c["dong"]["hinh"] = chon_hinh(c["cau"][0], "quake", [x["dong"].get("hinh", "") for x in canh[:canh.index(c)] if x["dong"]["loai"] == "cau_lon"])
    n_dau = len(kb["hook"]) + max(0, len(kb["body"]) // 2)
    canh[n_dau]["tieu_de_chuong"] = "How it works"
    cau_tat_ca = dung_video.gom_cau(canh)
    wav = thu_muc / "chu_de.wav"
    tg = doc(cau_tat_ca) if doc else _doc(cfg, cau_tat_ca, wav)
    out = thu_muc / "chu_de.mp4"
    dung_video.dung(canh, None if doc else wav, tg, out, khung="dai", cfg=cfg, tieu_de=kb["title"], nhuong=nhuong, tien_do=tien_do)
    thumb = tao_thumbnail(cfg, None, kb.get("thumb_words") or tieu_ngan_man_hinh(cd["tieu_de"], 30), thu_muc / "thumbnail.jpg")
    mo_ta = (f"{kb['hook'][0]}\n\n{cd['tieu_de']}: explained in plain words, from official science sources.\n\nSources: " +
             ", ".join([cd["url"]] + cd.get("them", [])[:2]) + "\n\n#earthscience #geology #explained")
    return {"video": out, "thumbnail": thumb, "tieu_de": kb["title"][:100], "mo_ta": mo_ta, "the": the_tu(cfg, []) + ["earth science explained"],
            "thoi_luong": tg[-1]["end"], "cau": cau_tat_ca}
