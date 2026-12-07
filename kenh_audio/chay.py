"""Điều phối kênh audio: viết truyện -> giọng đọc -> ảnh -> dựng video -> thumbnail -> đăng YouTube hẹn giờ.

    python -m kenh_audio dang-nhap
    python -m kenh_audio lam [--so-video N] [--khong-dang]
    python -m kenh_audio thu
"""
from __future__ import annotations

import argparse
import copy
import json
import logging
import shutil
import sys
from datetime import datetime
from pathlib import Path

from . import cau_hinh
from .cau_hinh import duong_dan

log = logging.getLogger("kenh_audio")


def _cai_log(cfg: dict) -> None:
    d = duong_dan(cfg, cfg["chung"]["thu_muc_du_lieu"])
    d.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s", "%Y-%m-%d %H:%M:%S")
    goc = logging.getLogger()
    goc.setLevel(logging.INFO)
    for h in (logging.StreamHandler(sys.stdout), logging.FileHandler(d / "nhat_ky.log", encoding="utf-8")):
        h.setFormatter(fmt)
        goc.addHandler(h)
    for ten in ("googleapiclient", "urllib3", "httpx"):
        logging.getLogger(ten).setLevel(logging.WARNING)


# ---------------------------------------------------------------- trạng thái từng video

def _tt_doc(tm: Path) -> dict:
    f = tm / "trang_thai.json"
    return json.loads(f.read_text("utf-8")) if f.exists() else {}


def _tt_ghi(tm: Path, **kv) -> dict:
    tt = _tt_doc(tm)
    tt.update(kv)
    tam = tm / "trang_thai.tmp"
    tam.write_text(json.dumps(tt, ensure_ascii=False, indent=1, default=str), "utf-8")
    tam.replace(tm / "trang_thai.json")
    return tt


def _gio(s: float) -> str:
    s = int(s)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60:02d}:{s % 60:02d}"


def _mo_ta(kb: dict, moc: list[float]) -> str:
    dong = [kb.get("mo_ta", "").strip(), ""]
    if len(moc) >= 3:
        dong.append("Mục lục:")
        ten = [c["ten"] for c in kb["chuong"]]
        if moc[0] >= 10:
            dong.append("00:00 Mở đầu")
            dong += [f"{_gio(t)} {n}" for t, n in zip(moc, ten)]
        else:
            dong.append(f"00:00 {ten[0]}")
            dong += [f"{_gio(t)} {n}" for t, n in zip(moc[1:], ten[1:])]
        dong.append("")
    dong.append("Truyện được viết và đọc bởi AI, nhân vật và tình tiết hoàn toàn hư cấu. "
                "Chúc anh chị nghe truyện vui vẻ, nhớ đăng ký kênh để nghe truyện mới mỗi ngày.")
    dong.append("")
    dong.append("#truyenaudio #trungsinh #songlai #truyendemkhuya")
    return "\n".join(dong)[:4900]


def _tieu_de_video(kb: dict) -> str:
    t = kb["tieu_de"].strip()
    duoi = " | Truyện Audio"
    return (t + duoi) if len(t) + len(duoi) <= 100 else t[:100]


# ---------------------------------------------------------------- các bước

def _buoc_san_xuat(cfg: dict, tm: Path) -> None:
    """Giọng đọc, ảnh, video, thumbnail cho một video đã có kịch bản."""
    from . import anh_phong_canh, dung_video, giong_doc, thumbnail

    kb = json.loads((tm / "kich_ban.json").read_text("utf-8"))
    tt = _tt_doc(tm)
    if "thoi_luong" not in tt:
        log.info("[%s] Đọc truyện bằng giọng nam", tm.name)
        g = giong_doc.doc_kich_ban(kb, tm, cfg)
        tt = _tt_ghi(tm, audio=str(g["audio"]), thoi_luong=g["thoi_luong"], moc_chuong=g["moc_chuong"])
        log.info("[%s] Giọng đọc dài %s", tm.name, _gio(g["thoi_luong"]))
    video = tm / "video.mp4"
    if not tt.get("video_xong"):
        so_anh = int(cfg["anh"]["so_anh_moi_video"])
        anh = anh_phong_canh.lay_anh(cfg, so_anh)
        log.info("[%s] Dựng video từ %d ảnh phong cảnh", tm.name, len(anh))
        dung_video.dung_video(Path(tt["audio"]), anh, video, cfg, tt["thoi_luong"])
        tt = _tt_ghi(tm, video_xong=True, anh_bia=str(thumbnail.chon_anh_bia(anh)))
    if not (tm / "thumbnail.jpg").exists():
        nhan_vat = None
        if kb.get("anh_nhan_vat") and cfg.get("thumbnail", {}).get("ve_nhan_vat", True):
            nv = tm / "nhan_vat.png"
            if nv.exists():
                nhan_vat = nv
            else:
                from . import ve_nhan_vat
                nhan_vat = ve_nhan_vat.ve_nhan_vat(kb["anh_nhan_vat"], nv, cfg)
        thumbnail.tao_thumbnail(Path(tt["anh_bia"]), kb["tieu_de"], tm / "thumbnail.jpg", cfg,
                                kb=kb, nhan_vat=nhan_vat)


def _buoc_dang(cfg: dict, tm: Path) -> bool:
    """Trả về False nếu hết hạn mức YouTube (để lần sau đăng tiếp)."""
    from . import lich, youtube

    tt = _tt_doc(tm)
    if tt.get("video_id"):
        return True
    kb = json.loads((tm / "kich_ban.json").read_text("utf-8"))
    if not cfg["youtube"].get("da_qua_kiem_duyet", False):
        # Project API chưa qua kiểm duyệt của YouTube: video tải lên bằng API sẽ bị KHÓA ở chế độ riêng tư vĩnh viễn.
        # Nên không tải lên, để sẵn video + tiêu đề + mô tả cho anh đăng tay bằng YouTube Studio.
        if not tt.get("cho_dang_tay"):
            # giữ chỗ khung giờ đăng (11:00 / 19:00) để anh lên lịch trong YouTube Studio cho đúng
            gio = lich.gio_dang_ke_tiep(cfg)
            lich.ghi_nhan(cfg, gio, "dang-tay", kb["tieu_de"])
            from zoneinfo import ZoneInfo
            gio_vn = gio.astimezone(ZoneInfo(cfg["youtube"].get("mui_gio", "Asia/Ho_Chi_Minh")))
            (tm / "dang_tay.txt").write_text(
                f"LÊN LỊCH ĐĂNG: {gio_vn.strftime('%H:%M ngày %d/%m/%Y')}\n\n"
                f"TIÊU ĐỀ:\n{_tieu_de_video(kb)}\n\nMÔ TẢ:\n{_mo_ta(kb, tt.get('moc_chuong', []))}\n\n"
                f"THẺ:\n{', '.join(kb.get('the', []))}\n", "utf-8")
            _tt_ghi(tm, cho_dang_tay=True, gio_dang=gio_vn.isoformat())
            log.warning("[%s] Chưa bật da_qua_kiem_duyet: KHÔNG tải lên YouTube. Video sẵn để đăng tay ở %s", tm.name, tm)
        return True
    gio = lich.gio_dang_ke_tiep(cfg) if cfg["youtube"].get("hen_gio", True) else None
    try:
        vid = youtube.tai_len(cfg, tm / "video.mp4", tm / "thumbnail.jpg", _tieu_de_video(kb),
                              _mo_ta(kb, tt.get("moc_chuong", [])), kb.get("the", []), gio)
    except youtube.LoiHanMuc as e:
        log.warning("Hết hạn mức YouTube hôm nay (%s). Video giữ lại, lần chạy sau sẽ đăng tiếp.", e)
        return False
    except youtube.ChuaDangNhap as e:
        log.error("Chưa đăng nhập YouTube (%s). Chạy: .venv/bin/python -m kenh_audio dang-nhap", e)
        return False
    if gio:
        lich.ghi_nhan(cfg, gio, vid, kb["tieu_de"])
    _tt_ghi(tm, video_id=vid, gio_dang=gio.isoformat() if gio else "ngay", da_dang=datetime.now().isoformat())
    log.info("[%s] Đã tải lên https://youtu.be/%s, công khai lúc %s", tm.name, vid,
             gio.astimezone().strftime("%d/%m %H:%M") if gio else "ngay bây giờ")
    if cfg["youtube"].get("xoa_sau_khi_dang", True):
        for f in [tm / "video.mp4", Path(tt.get("audio", tm / "giong.m4a"))]:
            f.unlink(missing_ok=True)
        shutil.rmtree(tm / "tts", ignore_errors=True)
    return True


def lam(cfg: dict, so_video: int, dang: bool = True) -> None:
    from .kich_ban import tao_kich_ban
    from .ollama_chay import ollama

    goc = duong_dan(cfg, cfg["chung"]["thu_muc_ra"])
    goc.mkdir(parents=True, exist_ok=True)
    # video dở dang từ lần trước (chưa có kịch bản xong, chưa dựng, hoặc chưa đăng)
    do_dang = [d for d in sorted(goc.iterdir()) if d.is_dir() and not d.name.startswith("thu-")
               and not _tt_doc(d).get("video_id")]
    can_viet = [d for d in do_dang if not (d / "kich_ban.json").exists()]
    so_moi = max(0, so_video - len(can_viet))
    for k in range(so_moi):
        d = goc / datetime.now().strftime(f"%Y%m%d-%H%M%S-{k}")
        d.mkdir()
        can_viet.append(d)
        do_dang.append(d)

    # 1) Viết tất cả kịch bản trong một lần bật Ollama, xong tắt để dành RAM cho dựng video
    if can_viet:
        with ollama(cfg) as url:
            for d in can_viet:
                log.info("[%s] Viết truyện", d.name)
                tao_kich_ban(cfg, d, url)

    # 2) Sản xuất và đăng
    con_han_muc = dang
    for d in do_dang:
        try:
            _buoc_san_xuat(cfg, d)
            if con_han_muc:
                con_han_muc = _buoc_dang(cfg, d)
        except Exception:
            log.exception("[%s] Lỗi, bỏ qua video này, lần chạy sau làm tiếp", d.name)
    log.info("Xong lượt chạy")


def thu(cfg: dict) -> None:
    """Chạy thử nhanh toàn tuyến (2 chương ngắn), không đăng."""
    from .kich_ban import tao_kich_ban
    from .ollama_chay import ollama

    c = copy.deepcopy(cfg)
    c["kich_ban"]["so_chuong"] = 2
    c["kich_ban"]["so_tu_moi_chuong"] = 250
    c["anh"]["so_anh_moi_video"] = 6
    # lịch sử chống trùng của bản thử để riêng, không làm bẩn lịch sử thật
    c["chung"]["thu_muc_du_lieu"] = str(Path(cfg["chung"]["thu_muc_du_lieu"]) / "thu")
    shutil.copytree(duong_dan(cfg, cfg["chung"]["thu_muc_du_lieu"]) / "kho_anh",
                    duong_dan(c, c["chung"]["thu_muc_du_lieu"]) / "kho_anh", dirs_exist_ok=True) \
        if (duong_dan(cfg, cfg["chung"]["thu_muc_du_lieu"]) / "kho_anh").exists() else None
    d = duong_dan(cfg, cfg["chung"]["thu_muc_ra"]) / datetime.now().strftime("thu-%Y%m%d-%H%M%S")
    with ollama(c) as url:
        tao_kich_ban(c, d, url)
    _buoc_san_xuat(c, d)
    log.info("Chạy thử xong. Xem video: %s", d / "video.mp4")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m kenh_audio", description="Kênh audio truyện trùng sinh")
    p.add_argument("--cau-hinh", help="đường dẫn file cấu hình khác")
    sub = p.add_subparsers(dest="lenh", required=True)
    sub.add_parser("dang-nhap", help="đăng nhập YouTube lần đầu")
    l = sub.add_parser("lam", help="làm video và đăng hẹn giờ")
    l.add_argument("--so-video", type=int)
    l.add_argument("--khong-dang", action="store_true")
    sub.add_parser("thu", help="chạy thử nhanh, không đăng")
    sub.add_parser("nghe-thu", help="tạo file nghe thử các giọng nữ")
    a = p.parse_args(argv)

    cfg = cau_hinh.doc(a.cau_hinh)
    _cai_log(cfg)
    if a.lenh == "dang-nhap":
        from . import youtube
        youtube.dang_nhap(cfg)
    elif a.lenh == "lam":
        lam(cfg, a.so_video or int(cfg["chung"].get("so_video_moi_lan", 1)), dang=not a.khong_dang)
    elif a.lenh == "nghe-thu":
        from . import giong_doc
        files = giong_doc.nghe_thu(cfg)
        print("Các file nghe thử:")
        for f in files:
            print("  ", f)
        print("Nghe xong, đổi giọng: sửa vieneu_voice trong kenh_audio/cau_hinh.toml (tên file = tên giọng, _ là khoảng trắng).")
    else:
        thu(cfg)
