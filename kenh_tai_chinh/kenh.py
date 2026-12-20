"""Kênh tài chính (tiếng Anh): mỗi ngày 5 Short theo giờ New York (`[youtube] gio_short`) và 1 video dài ghép 5 Short đó.

Hợp đồng với kenh_chung: san_tin(cfg), dung_nen(cfg), lam_thu(cfg, thu_muc).
san_tin (mỗi 30 phút): làm trước cho các khung Short trong `[tai_chinh] lam_truoc_gio` giờ tới, mỗi lượt 1 video, tải lên và hẹn đúng khung.
  Khung `khung_tin` dành cho tin tài chính trong ngày (làm sát giờ, `tin_truoc_gio`); không có tin đạt thì thay bằng mẹo. Các khung khác là mẹo
  theo chu_de.json, xoay vòng không lặp.
dung_nen (01:00 New York): ghép các Short của chiều tối hôm trước thành video ngang, hẹn `[youtube] gio_dang` (09:00).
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

from . import am, canh, dung, kich_ban, tin  # noqa: F401  (canh tự đăng ký kiểu "chung")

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


def lam_short(cfg, kb: dict, thu_muc) -> Path:
    """Giọng -> hình -> âm -> tự kiểm. Trả về đường dẫn short.mp4 (kèm thumbnail.jpg cùng thư mục)."""
    d = Path(thu_muc); d.mkdir(parents=True, exist_ok=True); g = cfg["giong"]
    tg = giong_doc.doc(kb["cau"], g["lang"], g["voice"], d / "giong.wav", toc_do=g["toc_do"], khoang_lang=g["khoang_lang_giay"])
    cum = tach_cum(d / "giong.wav", tg)
    canh_ = dung.KIEU[kb["kieu"]](kb, tg, cum)
    canh_.dat_phu_de([q for c in cum for q in c])
    ra = dung.dung(canh_, am.tron(d / "giong.wav", canh_.su_kien(), canh_.tong, d / "am.wav"), d / "short.mp4")
    kq = kiem_hinh.kiem_video(ra)
    if kq["loi"]:
        raise RuntimeError("Tự kiểm không đạt: " + "; ".join(map(str, kq["loi"])))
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
    kb, cd, t = None, None, None
    with ollama.ollama(cfg):
        if la_tin:
            r = _tim_tin(cfg, tt)
            if r:
                t, vb = r
                kb = kich_ban.viet_tin(cfg, t, vb)
                if not kb:
                    tt.ghi_tin(t["url"], t["tieu_de"], t["nguon"])
        for _ in range(3 if not kb else 0):
            cd = chon_chu_de(cfg, tt)
            kb = kich_ban.viet_meo(cfg, cd)
            _qua_chu_de(tt)                                    # chủ đề hỏng cũng bỏ qua, lần sau lấy chủ đề khác
            if kb:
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
    luu = _kho_dai(cfg) / ngay.strftime("%Y-%m-%d"); luu.mkdir(parents=True, exist_ok=True)
    try:
        os.link(video, luu / f"{ngay:%H%M}.mp4")                # bản cho video dài; còn lại khi Short đã xoá sau khi đăng
    except OSError:
        shutil.copy2(video, luu / f"{ngay:%H%M}.mp4")
    (luu / f"{ngay:%H%M}.json").write_text(json.dumps({"tieu_de": kb["tieu_de_yt"], "loai": kb["loai"]}, ensure_ascii=False), "utf-8")
    tt.them_hang_doi(video, gio, tieu_de=kb["tieu_de_yt"], mo_ta=md, the=the, thumbnail=thu_muc / "thumbnail.jpg", loai="short",
                     meta={"loai": kb["loai"], "ma": (cd or {}).get("ma"), "url_tin": t["url"] if kb["loai"] == "tin" else None})
    log.info("Đã xếp hàng Short %s (%s), hẹn %s", kb["tieu_de_yt"], kb["loai"], youtube.chu_gio(cfg, gio))


# ---------------------------------------------------------------- video dài
def _nen_ngang(tieu: str, so: int, tong: int, loai: str, ra: Path) -> Path:
    """Khung 1920x1080: nền giấy, bảng chữ bên trái; Short dọc đặt bên phải."""
    import cairocffi as cairo
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, 1920, 1080); c = cairo.Context(s)
    n = dung.nen(0); c.set_source_surface(n, 0, -300); c.paint()
    nhan = f"{'MONEY NEWS' if loai == 'tin' else 'MONEY TIP'}  {so} OF {tong}"
    w = dung.rong(c, nhan, 40) + 56; dung.hop(c, 150, 300, w, 66, 33); c.set_source_rgb(*(dung.DO if loai == "tin" else dung.XANH)); c.fill()
    dung.chu(c, nhan, 150 + w / 2, 346, 40, dung.TRANG)
    co = 76; dong = canh.chia_dong(c, tieu, co, 900)
    while len(dong) > 5:
        co *= .9; dong = canh.chia_dong(c, tieu, co, 900)
    y = 470 + co
    for d in dong:
        dung.chu(c, d, 150, y, co, dung.MUC, giua=False); y += co * 1.22
    s.write_to_png(str(ra)); return ra


def ghep_video_dai(cfg, ngay: str, ra: Path) -> dict | None:
    """Ghép các Short đã lưu của ngày `ngay` (giờ New York) thành video ngang. None nếu dưới `dai_toi_thieu` Short."""
    d = _kho_dai(cfg) / ngay
    clip = sorted(d.glob("*.mp4")) if d.exists() else []
    if len(clip) < cfg["tai_chinh"]["dai_toi_thieu"]:
        log.warning("Ngày %s chỉ có %d Short, không ghép video dài", ngay, len(clip))
        return None
    ra.mkdir(parents=True, exist_ok=True); phan, chuong, t = [], [], 0.0
    for i, f in enumerate(clip, 1):
        m = json.loads(f.with_suffix(".json").read_text("utf-8"))
        nen = _nen_ngang(m["tieu_de"], i, len(clip), m["loai"], ra / f"nen{i}.png"); o = ra / f"p{i}.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", str(nen), "-i", str(f), "-filter_complex",
                        "[1:v]scale=-2:1000[v];[0:v][v]overlay=1236:40:shortest=1,fps=30,format=yuv420p[o]", "-map", "[o]", "-map", "1:a",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", str(o)], check=True)
        chuong.append((t, m["tieu_de"])); t += float(kiem_hinh.kiem_video(o)["thoi_luong"]); phan.append(o)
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
    tieu = f"{len(kq['chuong'])} Money Moves for {ngay_chu}: {kq['chuong'][0][1]}"
    tieu = tieu if len(tieu) <= 100 else tieu[:97].rsplit(" ", 1)[0] + "..."
    md = "\n".join([f"Today's money tips and news, {ngay_chu}.", "", "CHAPTERS"] + [f"{int(a // 60)}:{int(a % 60):02d} {b}" for a, b in kq["chuong"]]
                   + ["", cfg["tai_chinh"]["mien_tru"], "", "#personalfinance #money"])
    tt.them_hang_doi(kq["video"], youtube.gio_dang_ke_tiep(cfg), tieu_de=tieu, mo_ta=md, the=["personal finance", "money tips", "budgeting", "money news"],
                     thumbnail=kq["video"].parent / "thumbnail.jpg", loai="dai", meta={"ngay": hom_qua, "so_short": len(kq["chuong"])})
    shutil.rmtree(_kho_dai(cfg) / hom_qua, ignore_errors=True)
    log.info("Đã xếp hàng video dài %s (%.1f phút)", tieu, kq["thoi_luong"] / 60)
