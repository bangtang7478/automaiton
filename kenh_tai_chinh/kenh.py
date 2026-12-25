"""Kênh tài chính (tiếng Anh): mỗi ngày 5 Short ~1 phút theo giờ New York (`[youtube] gio_short`); mỗi Short có một bản dài ~5 phút
cùng chủ đề (ban_dai.py), và 1 video dài ~25 phút ghép 5 bản dài đó.

Hợp đồng với kenh_chung: san_tin(cfg), dung_nen(cfg), lam_thu(cfg, thu_muc).
san_tin (mỗi 30 phút): làm trước cho các khung Short trong `[tai_chinh] lam_truoc_gio` giờ tới, mỗi lượt 1 video, tải lên và hẹn đúng khung.
  Khung `khung_tin` dành cho tin tài chính trong ngày (làm sát giờ, `tin_truoc_gio`); không có tin đạt thì thay bằng mẹo. Các khung khác là mẹo
  theo chu_de.json, xoay vòng không lặp.
  Cùng lượt viết luôn bản dài của chủ đề đó, dựng thành các phần dọc lưu ở kho_dai/<ngày>/<giờ>/.
dung_nen (01:00 New York): ghép các bản dài của hôm trước (thiếu bản dài thì dùng Short) thành video ngang, hẹn `[youtube] gio_dang` (09:00).
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import soundfile as sf

from kenh_chung import cau_hinh as _ch
from kenh_chung import giong_doc, khoa, kiem_hinh, ollama, trang_thai, youtube

from . import am, ban_dai, canh, dung, kich_ban, tin  # noqa: F401  (canh tự đăng ký kiểu "chung")

MAU = Path(__file__).with_name("kich_ban_mau.json")
CHU_DE = Path(__file__).with_name("chu_de.json")
log = logging.getLogger("kenh_tai_chinh")


def tach_cum(wav, tg) -> list[list[tuple[str, float, float]]]:
    """Mốc thật của từng cụm trong câu ("Rent." "Food." "Fun."): tách theo dấu câu rồi khớp với các quãng nghỉ dài nhất trong giọng đọc."""
    x, sr = sf.read(str(wav)); h = int(.01 * sr)
    im = np.array([np.sqrt(np.mean(x[i:i + h] ** 2)) for i in range(0, len(x) - h, h)]) < .012
    nghi, i = [], 0
    while i < len(im):
        j = i
        while j < len(im) and im[j]: j += 1
        if j - i >= 5: nghi.append((i * .01, j * .01))
        i = max(j, i + 1)
    ra = []
    for c in tg:
        cum = re.findall(r"(?:[^.,?!]|(?<=\d)[.,](?=\d))+[.,?!]*", c["text"]); cum = [q.strip() for q in cum if q.strip()]
        a = min([q[1] for q in nghi if c["start"] - .12 <= q[1] <= c["start"] + .25] or [c["start"] + .04])
        b = max([q[0] for q in nghi if c["end"] - .5 <= q[0] <= c["end"]] or [c["end"] - .15])
        giua = sorted(sorted([q for q in nghi if a + .1 < q[0] and q[1] < b - .05], key=lambda q: q[0] - q[1])[:len(cum) - 1])
        if len(giua) == len(cum) - 1:
            dau = [a] + [q[1] for q in giua]; cuoi = [q[0] for q in giua] + [b]
        else:
            n = np.cumsum([0] + [len(q) for q in cum]) / sum(map(len, cum)); dau = [a + (b - a) * v for v in n[:-1]]; cuoi = [a + (b - a) * v for v in n[1:]]
        ra.append(list(zip(cum, dau, cuoi)))
    return ra


def lam_short(cfg, kb: dict, thu_muc, ten: str = "short", toc_do: float | None = None) -> Path:
    """Giọng -> hình -> âm -> tự kiểm. Trả về đường dẫn <ten>.mp4 (kèm thumbnail.jpg cùng thư mục nếu là Short)."""
    d = Path(thu_muc); d.mkdir(parents=True, exist_ok=True); g = cfg["giong"]
    tg = giong_doc.doc(kb["cau"], g["lang"], g["voice"], d / "giong.wav", toc_do=toc_do or g["toc_do"], khoang_lang=g["khoang_lang_giay"])
    cum = tach_cum(d / "giong.wav", tg)
    canh_ = dung.KIEU[kb["kieu"]](kb, tg, cum)
    canh_.dat_phu_de([q for c in cum for q in c])
    ra = dung.dung(canh_, am.tron(d / "giong.wav", canh_.su_kien(), canh_.tong, d / "am.wav"), d / f"{ten}.mp4")
    kq = kiem_hinh.kiem_video(ra)
    if kq["loi"]:
        raise RuntimeError("Tự kiểm không đạt: " + "; ".join(map(str, kq["loi"])))
    if ten == "short":
        (d / "kiem.json").write_text(json.dumps(kq, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "1.2", "-i", str(ra), "-frames:v", "1", "-q:v", "3", str(d / "thumbnail.jpg")], check=True)
    for f in ("giong.wav", "am.wav"):
        (d / f).unlink(missing_ok=True)
    return ra


def lam_thu(cfg, thu_muc) -> Path:
    """Làm thử 1 Short mẹo (chủ đề kế tiếp), KHÔNG đăng và KHÔNG ghi là đã dùng. Không có Ollama thì dựng kịch bản mẫu."""
    tt = trang_thai.mo(cfg)
    cd = chon_chu_de(cfg, tt)
    with ollama.ollama(cfg):
        kb = kich_ban.viet_meo(cfg, cd)
        giai_phong_mo_hinh(cfg)
    return lam_short(cfg, kb or json.loads(MAU.read_text(encoding="utf-8")), thu_muc)


def giai_phong_mo_hinh(cfg) -> None:
    """Bỏ mô hình viết khỏi RAM trước khi dựng hình (VPS 8 GB không chứa nổi cả hai cùng lúc)."""
    try:
        import requests
        requests.post(cfg["ollama"]["url"].rstrip("/") + "/api/generate", json={"model": cfg["ollama"]["model"], "keep_alive": 0}, timeout=30)
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------- chủ đề mẹo
def ds_chu_de() -> list[dict]:
    """Chủ đề xếp xen kẽ các nhóm (budgeting, debt, investing...) để hai ngày liền không trùng nhóm."""
    ds = json.loads(CHU_DE.read_text(encoding="utf-8"))
    nhom: dict[str, list] = {}
    for x in ds:
        nhom.setdefault(x["nhom"], []).append(x)
    ra, k = [], list(nhom.values())
    while any(k):
        for q in k:
            if q:
                ra.append(q.pop(0))
    return ra


def chon_chu_de(cfg, tt) -> dict:
    ds = ds_chu_de()
    return ds[tt.lay_tien_do("chu_de")["tap"] % len(ds)]


def _qua_chu_de(tt) -> None:
    tt.dat_tien_do("chu_de", tt.lay_tien_do("chu_de")["tap"] + 1)


# ---------------------------------------------------------------- khung giờ
def _luc(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _tz(cfg) -> ZoneInfo:
    return ZoneInfo(cfg["youtube"]["mui_gio"])


def khung_can_lam(cfg, tt, bay_gio: datetime | None = None) -> tuple[datetime, bool] | None:
    """(giờ đăng, là khung tin) của khung Short sớm nhất còn trống và đã tới lúc làm; None nếu chưa có việc."""
    c = cfg["tai_chinh"]; bay_gio = bay_gio or datetime.now(timezone.utc)
    ban = {_luc(h["gio_dang"]) for h in tt.hang_doi() if h["loai"] == "short" and h["gio_dang"] and h["trang_thai"] != "loi"}
    gio_tin = cfg["youtube"]["gio_short"][c["khung_tin"]] if c.get("khung_tin") is not None else None
    for _ in range(12):
        g = youtube.gio_dang_ke_tiep(cfg, cfg["youtube"]["gio_short"], bay_gio, cach_toi_thieu_phut=40, bo_qua=ban)
        if g is None or g - bay_gio > timedelta(hours=c["lam_truoc_gio"]):
            return None
        la_tin = g.astimezone(_tz(cfg)).strftime("%H:%M") == gio_tin
        if not la_tin or g - bay_gio <= timedelta(hours=c["tin_truoc_gio"]):
            return g, la_tin
        ban.add(g)                                             # khung tin còn sớm: làm khung sau trước
    return None


def _du_o_dia(cfg) -> bool:
    gb = shutil.disk_usage(_ch.duong_du_lieu(cfg)).free / 2**30
    if gb < cfg["chung"]["dung_luong_toi_thieu_gb"]:
        log.warning("Ổ đĩa còn %.1f GB: không tạo video mới", gb)
        return False
    return True


# ---------------------------------------------------------------- mô tả
def mo_ta(cfg, kb: dict) -> tuple[str, list[str]]:
    y = kb.get("mo_ta_y", {})
    if kb["loai"] == "meo":
        dong = [y.get("y", ""), "", "Example: " + y.get("vi_du", "")] + (["", "Keep in mind: " + y["can_than"]] if y.get("can_than") else [])
        the = ["personal finance", "money tips", "budgeting", "saving money", "financial literacy"]
    else:
        dong = [y.get("tin", ""), "", "Reported by: " + ", ".join(y.get("nguon", []))]
        the = ["money news", "personal finance", "economy", "inflation", "interest rates"]
    dong += ["", cfg["tai_chinh"]["mien_tru"], "", "#money #personalfinance #shorts"]
    return "\n".join(dong).strip(), the


# ---------------------------------------------------------------- lượt làm Short
def _kho_dai(cfg) -> Path:
    return _ch.duong_du_lieu(cfg) / "kho_dai"


def _tim_tin(cfg, tt) -> tuple[dict, str] | None:
    for t in tin.ung_vien(tin.thu_thap(cfg))[:6]:
        if tt.da_dung_url(t["url"]) or tt.da_dung_gan_giong(t["tieu_de"], .6, 3):
            continue
        vb = tin.van_ban(cfg, t)
        if vb:
            return t, vb
        tt.ghi_tin(t["url"], t["tieu_de"], t["nguon"])          # không đọc được: đừng thử lại mãi
    return None


def san_tin(cfg) -> None:
    """Timer "san-tin": làm 1 Short cho khung trống sớm nhất (nếu đã tới lúc), tải lên hẹn giờ ở lượt "dang"."""
    tt = trang_thai.mo(cfg)
    k = khung_can_lam(cfg, tt)
    if not k or not _du_o_dia(cfg):
        return
    gio, la_tin = k
    ngay = gio.astimezone(_tz(cfg))
    thu_muc = _ch.duong_dau_ra(cfg) / "short" / ngay.strftime("%Y%m%d_%H%M")
    kb, cd, t, dai = None, None, None, None
    with ollama.ollama(cfg):
        if la_tin:
            r = _tim_tin(cfg, tt)
            if r:
                t, vb = r
                kb = kich_ban.viet_tin(cfg, t, vb)
                if kb:
                    dai = ban_dai.viet_dai_tin(cfg, t, vb, kb)
                else:
                    tt.ghi_tin(t["url"], t["tieu_de"], t["nguon"])
        for _ in range(3 if not kb else 0):
            cd = chon_chu_de(cfg, tt)
            kb = kich_ban.viet_meo(cfg, cd)
            _qua_chu_de(tt)                                    # chủ đề hỏng cũng bỏ qua, lần sau lấy chủ đề khác
            if kb:
                dai = ban_dai.viet_dai_meo(cfg, cd, kb)
                break
        giai_phong_mo_hinh(cfg)
    if not kb:
        log.warning("Không viết được kịch bản cho khung %s", ngay)
        return
    khoa.nhuong_uu_tien()
    try:
        video = lam_short(cfg, kb, thu_muc)
    except Exception:  # noqa: BLE001
        log.exception("Dựng Short lỗi")
        shutil.rmtree(thu_muc, ignore_errors=True)
        return
    if kb["loai"] == "tin":
        tt.ghi_tin(t["url"], t["tieu_de"], t["nguon"])
    md, the = mo_ta(cfg, kb)
    luu = _kho_dai(cfg) / ngay.strftime("%Y-%m-%d") / f"{ngay:%H%M}"; luu.mkdir(parents=True, exist_ok=True)
    try:
        os.link(video, luu / "short.mp4")                     # dự phòng cho video dài khi bản dài hỏng; còn lại khi Short đã xoá sau khi đăng
    except OSError:
        shutil.copy2(video, luu / "short.mp4")
    tt.them_hang_doi(video, gio, tieu_de=kb["tieu_de_yt"], mo_ta=md, the=the, thumbnail=thu_muc / "thumbnail.jpg", loai="short",
                     meta={"loai": kb["loai"], "ma": (cd or {}).get("ma"), "url_tin": t["url"] if kb["loai"] == "tin" else None})
    log.info("Đã xếp hàng Short %s (%s), hẹn %s", kb["tieu_de_yt"], kb["loai"], youtube.chu_gio(cfg, gio))
    phan = lam_ban_dai(cfg, dai or [], luu)
    (luu / "tin.json").write_text(json.dumps({"tieu_de": kb["tieu_de_yt"], "loai": kb["loai"], "phan": phan}, ensure_ascii=False), "utf-8")


def lam_ban_dai(cfg, dai: list[dict], luu: Path) -> list[str]:
    """Dựng các phần của bản dài thành p01.mp4, p02.mp4… trong `luu`. Trả về tên các phần đã dựng được (rỗng: dùng Short)."""
    xong = []
    for i, kb in enumerate(dai, 1):
        try:
            lam_short(cfg, kb, luu, ten=f"p{i:02d}", toc_do=cfg["giong"].get("toc_do_dai"))
            xong.append(kb["ten_phan"])
        except Exception:  # noqa: BLE001
            log.exception("Dựng phần %d của bản dài lỗi", i)
            for f in luu.glob("p*.mp4"):
                f.unlink()
            return []
    if xong:
        log.info("Đã dựng bản dài %d phần", len(xong))
    return xong


# ---------------------------------------------------------------- video dài
def _nen_ngang(tieu: str, so: int, tong: int, loai: str, ra: Path, phan: str = "") -> Path:
    """Khung 1920x1080: nền giấy, bảng chữ bên trái (nhãn, tiêu đề chủ đề, tên phần); video dọc đặt bên phải."""
    import cairocffi as cairo
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, 1920, 1080); c = cairo.Context(s)
    n = dung.nen(0)
    for x in (0, 1080):                                      # nền giấy khổ dọc 1080: lát 2 lần cho kín khung ngang
        c.set_source_surface(n, x, -300); c.paint()
    nhan = f"{'MONEY NEWS' if loai == 'tin' else 'MONEY LESSON'}  {so} OF {tong}"
    w = dung.rong(c, nhan, 40) + 56; dung.hop(c, 150, 260, w, 66, 33); c.set_source_rgb(*(dung.DO if loai == "tin" else dung.XANH)); c.fill()
    dung.chu(c, nhan, 150 + w / 2, 306, 40, dung.TRANG)
    co = 76; dong = canh.chia_dong(c, tieu, co, 900)
    while len(dong) > 5:
        co *= .9; dong = canh.chia_dong(c, tieu, co, 900)
    y = 430 + co
    for d in dong:
        dung.chu(c, d, 150, y, co, dung.MUC, giua=False); y += co * 1.22
    if phan:
        y += 30; w = dung.rong(c, phan, 46) + 48; dung.hop(c, 150, y, w, 72, 20); c.set_source_rgb(*dung.VANG); c.fill()
        dung.chu(c, phan, 150 + w / 2, y + 52, 46, dung.MUC)
    s.write_to_png(str(ra)); return ra


def _muc_trong_ngay(d: Path) -> list[tuple[dict, list[tuple[Path, str]]]]:
    """Các chủ đề của một ngày, theo giờ: (thông tin, [(clip, tên phần)…]). Có bản dài thì dùng các phần, không thì dùng Short.
    Đọc được cả kiểu lưu cũ (<giờ>.mp4 + <giờ>.json)."""
    ra = []
    for m in sorted(d.iterdir()) if d.exists() else []:
        if m.is_dir() and (m / "tin.json").exists():
            tin_ = json.loads((m / "tin.json").read_text("utf-8")); phan = sorted(m.glob("p*.mp4"))
            if phan and len(phan) == len(tin_.get("phan") or []):
                ra.append((tin_, list(zip(phan, tin_["phan"]))))
            elif (m / "short.mp4").exists():
                ra.append((tin_, [(m / "short.mp4", "")]))
        elif m.suffix == ".mp4" and m.with_suffix(".json").exists():
            ra.append((json.loads(m.with_suffix(".json").read_text("utf-8")), [(m, "")]))
    return ra


def ghep_video_dai(cfg, ngay: str, ra: Path) -> dict | None:
    """Ghép các bản dài đã lưu của ngày `ngay` (giờ New York) thành video ngang. None nếu dưới `dai_toi_thieu` chủ đề."""
    muc = _muc_trong_ngay(_kho_dai(cfg) / ngay)
    if len(muc) < cfg["tai_chinh"]["dai_toi_thieu"]:
        log.warning("Ngày %s chỉ có %d chủ đề, không ghép video dài", ngay, len(muc))
        return None
    ra.mkdir(parents=True, exist_ok=True); phan, chuong, t, k = [], [], 0.0, 0
    for i, (m, clip) in enumerate(muc, 1):
        chuong.append((t, m["tieu_de"]))
        for f, ten in clip:
            k += 1
            nen = _nen_ngang(m["tieu_de"], i, len(muc), m["loai"], ra / f"nen{k}.png", ten); o = ra / f"p{k:03d}.mp4"
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", str(nen), "-i", str(f), "-filter_complex",
                            "[1:v]scale=-2:1000[v];[0:v][v]overlay=1236:40:shortest=1,fps=30,format=yuv420p[o]", "-map", "[o]", "-map", "1:a",
                            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", str(o)], check=True)
            t += float(kiem_hinh.kiem_video(o)["thoi_luong"]); phan.append(o)
    ds = ra / "ds.txt"; ds.write_text("".join(f"file '{p.resolve()}'\n" for p in phan))
    video = ra / "dai.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(ds), "-c", "copy", "-movflags", "+faststart", str(video)], check=True)
    for p in (*phan, ds, *ra.glob("nen*.png")):
        p.unlink(missing_ok=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "1.2", "-i", str(video), "-frames:v", "1", "-q:v", "3", str(ra / "thumbnail.jpg")], check=True)
    return {"video": video, "chuong": chuong, "thoi_luong": t}


def dung_nen(cfg) -> None:
    """Timer "dung-nen" (01:00 New York): ghép Short của hôm qua, hẹn đăng 09:00."""
    khoa.ha_uu_tien_tien_trinh()
    tt = trang_thai.mo(cfg); bay = datetime.now(_tz(cfg)); hom_qua = (bay - timedelta(days=1)).strftime("%Y-%m-%d")
    kq = ghep_video_dai(cfg, hom_qua, _ch.duong_dau_ra(cfg) / "dai" / hom_qua)
    if not kq:
        return
    ngay_chu = datetime.strptime(hom_qua, "%Y-%m-%d").strftime("%B %-d")
    tieu = f"{kq['chuong'][0][1]} + {len(kq['chuong']) - 1} More Money Lessons, Explained ({ngay_chu})"
    tieu = tieu if len(tieu) <= 100 else tieu[:97].rsplit(" ", 1)[0] + "..."
    md = "\n".join([f"{len(kq['chuong'])} money lessons explained in full, {ngay_chu}. Each one is the long version of a Short from the channel.", "", "CHAPTERS"] + [f"{int(a // 60)}:{int(a % 60):02d} {b}" for a, b in kq["chuong"]]
                   + ["", cfg["tai_chinh"]["mien_tru"], "", "#personalfinance #money"])
    tt.them_hang_doi(kq["video"], youtube.gio_dang_ke_tiep(cfg), tieu_de=tieu, mo_ta=md, the=["personal finance", "money tips", "budgeting", "money news"],
                     thumbnail=kq["video"].parent / "thumbnail.jpg", loai="dai", meta={"ngay": hom_qua, "so_short": len(kq["chuong"])})
    shutil.rmtree(_kho_dai(cfg) / hom_qua, ignore_errors=True)
    log.info("Đã xếp hàng video dài %s (%.1f phút)", tieu, kq["thoi_luong"] / 60)
