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
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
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
        dung_video.dung_video(Path(tt["audio"]), anh, video, cfg, tt["thoi_luong"], kb.get("tieu_de"))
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


KHOANG_KIEM_TRA = timedelta(hours=20)
_da_kiem_tra_luot = False          # chỉ kiểm tra duyệt tối đa 1 lần mỗi lượt chạy
_tieu_de_kenh_cache: set[str] | None = None
_doc_kenh_loi = False              # đọc danh sách kênh lỗi một lần thì không thử lại trong cùng lượt

# Tên thư mục video thật (đúng định dạng tạo trong lam); nghe_thu, thu-... không khớp
MAU_THU_MUC_VIDEO = re.compile(r"^\d{8}-\d{6}-\d+$")


def _dat_lai_cache() -> None:
    global _da_kiem_tra_luot, _tieu_de_kenh_cache, _doc_kenh_loi
    _da_kiem_tra_luot = False
    _tieu_de_kenh_cache = None
    _doc_kenh_loi = False


def _chuan_tieu_de(t: str) -> str:
    """Chuẩn hóa tiêu đề để so khớp: bỏ khoảng trắng thừa, không phân biệt hoa thường, bỏ đuôi ' | Truyện Audio'."""
    t = " ".join(str(t).split()).casefold()
    duoi = "| truyện audio"
    if t.endswith(duoi):
        t = t[: -len(duoi)].rstrip()
    return t


def _dung_luong_trong_gb(duong: Path) -> float:
    return shutil.disk_usage(duong).free / 1024 ** 3


def _file_kiem_duyet(cfg: dict) -> Path:
    return duong_dan(cfg, cfg["chung"]["thu_muc_du_lieu"]) / "kiem_duyet.json"


def _doc_kiem_duyet(cfg: dict) -> dict:
    try:
        d = json.loads(_file_kiem_duyet(cfg).read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _ghi_kiem_duyet(cfg: dict, da_duyet: bool) -> None:
    p = _file_kiem_duyet(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    tam = p.with_suffix(".tmp")
    tam.write_text(json.dumps({"da_duyet": bool(da_duyet),
                               "lan_kiem_tra_cuoi": datetime.now(timezone.utc).isoformat()},
                              ensure_ascii=False, indent=1), "utf-8")
    tam.replace(p)


def _kiem_tra_ngay(cfg: dict) -> bool | None:
    """Chạy kiểm tra thật, ghi file trạng thái nếu xác định được. True/False/None."""
    from . import youtube

    kq = youtube.kiem_tra_da_duyet(cfg)
    if kq is not None:
        _ghi_kiem_duyet(cfg, kq)
        if kq:
            log.warning("=" * 60)
            log.warning("YouTube đã duyệt project: từ giờ agent tự đăng")
            log.warning("=" * 60)
    return kq


def _da_duyet(cfg: dict) -> bool:
    """Project YouTube API đã qua kiểm duyệt chưa (cấu hình, hoặc tự phát hiện mỗi ~20 giờ)."""
    global _da_kiem_tra_luot
    yt = cfg["youtube"]
    if yt.get("da_qua_kiem_duyet"):
        return True
    kd = _doc_kiem_duyet(cfg)
    if kd.get("da_duyet") is True:
        return True
    if _da_kiem_tra_luot or not yt.get("tu_kiem_tra_duyet", True):
        return False
    if not duong_dan(cfg, yt.get("token", "du_lieu/token.json")).exists():
        return False
    try:
        cuoi = datetime.fromisoformat(str(kd.get("lan_kiem_tra_cuoi", "")))
        if cuoi.tzinfo is None:
            cuoi = cuoi.replace(tzinfo=timezone.utc)
    except ValueError:
        cuoi = None
    if cuoi and datetime.now(timezone.utc) - cuoi < KHOANG_KIEM_TRA:
        return False
    _da_kiem_tra_luot = True
    return _kiem_tra_ngay(cfg) is True


def _tieu_de_tren_kenh(cfg: dict) -> set[str]:
    """Tiêu đề video đã có trên kênh, lấy 1 lần mỗi lượt chạy. Ném lỗi nếu không lấy được."""
    global _tieu_de_kenh_cache
    if _tieu_de_kenh_cache is None:
        from . import youtube
        _tieu_de_kenh_cache = youtube.tieu_de_da_co_tren_kenh(cfg)
    return _tieu_de_kenh_cache


def _xoa_file_nang(cfg: dict, tm: Path, tt: dict) -> None:
    if cfg["youtube"].get("xoa_sau_khi_dang", True):
        for f in [tm / "video.mp4", Path(tt.get("audio", tm / "giong.m4a"))]:
            f.unlink(missing_ok=True)
        shutil.rmtree(tm / "tts", ignore_errors=True)


def _da_dang_tay_tren_kenh(cfg: dict, tm: Path, kb: dict) -> bool:
    """Chưa duyệt nhưng đã có token: video chờ đăng tay mà tiêu đề đã có trên kênh thì coi như đã đăng.
    Chỉ đọc danh sách (không bị khóa), 1 lần mỗi lượt; lỗi đọc kênh thì bỏ qua êm."""
    global _doc_kenh_loi
    if _doc_kenh_loi or not duong_dan(cfg, cfg["youtube"].get("token", "du_lieu/token.json")).exists():
        return False
    try:
        co = {_chuan_tieu_de(t) for t in _tieu_de_tren_kenh(cfg)}
    except Exception as e:  # noqa: BLE001
        _doc_kenh_loi = True
        log.warning("[%s] Không đọc được danh sách video trên kênh (%s), bỏ qua lượt này", tm.name, e)
        return False
    if _chuan_tieu_de(_tieu_de_video(kb)) not in co and _chuan_tieu_de(kb["tieu_de"]) not in co:
        return False
    tt = _tt_doc(tm)
    _tt_ghi(tm, video_id="dang-tay", da_dang=datetime.now().isoformat())
    log.info("[%s] Video đã được đăng tay trên kênh, xóa file nặng", tm.name)
    _xoa_file_nang(cfg, tm, tt)
    return True


def _buoc_dang(cfg: dict, tm: Path) -> bool:
    """Trả về False nếu hết hạn mức YouTube (để lần sau đăng tiếp)."""
    from . import lich, youtube

    tt = _tt_doc(tm)
    if tt.get("video_id"):
        return True
    kb = json.loads((tm / "kich_ban.json").read_text("utf-8"))
    if not _da_duyet(cfg):
        if tt.get("cho_dang_tay") and _da_dang_tay_tren_kenh(cfg, tm, kb):
            return True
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
    hen_gio = cfg["youtube"].get("hen_gio", True)
    gio = None
    if tt.get("cho_dang_tay"):
        # video từng chờ đăng tay: nếu anh đã đăng rồi thì không tải trùng
        tieu_de = _tieu_de_video(kb).replace("<", "").replace(">", "").strip()[:100]
        try:
            da_co = tieu_de in _tieu_de_tren_kenh(cfg)
        except (youtube.LoiHanMuc, youtube.ChuaDangNhap) as e:
            log.warning("[%s] Chưa kiểm tra được video đã đăng tay (%s), để lần sau", tm.name, e)
            return False
        except Exception as e:  # noqa: BLE001
            log.warning("[%s] Không đọc được danh sách video trên kênh (%s), để lần sau", tm.name, e)
            return True
        if da_co:
            _tt_ghi(tm, video_id="dang-tay", da_dang=datetime.now().isoformat())
            log.info("[%s] Video đã được đăng tay trên kênh, không tải lại", tm.name)
            _xoa_file_nang(cfg, tm, tt)
            return True
        try:
            cu = datetime.fromisoformat(tt["gio_dang"]) if tt.get("gio_dang") else None
            if cu is not None and cu.tzinfo is None:
                cu = cu.replace(tzinfo=timezone.utc)
        except ValueError:
            cu = None
        if hen_gio and cu is not None and cu >= datetime.now(timezone.utc) + timedelta(hours=1):
            gio = cu.astimezone(timezone.utc)  # dùng lại giờ đã giữ chỗ
    if gio is None and hen_gio:
        gio = lich.gio_dang_ke_tiep(cfg)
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
    _xoa_file_nang(cfg, tm, tt)
    return True


def kiem_tra_duyet(cfg: dict) -> None:
    """Lệnh kiem-tra-duyet: kiểm tra ngay, in kết quả, ghi du_lieu/kiem_duyet.json."""
    if not duong_dan(cfg, cfg["youtube"]["token"]).exists():
        print("Chưa đăng nhập YouTube, chạy dang-nhap trước.")
        return
    print("Đang tải thử video 3 giây để kiểm tra (mất vài phút, video thử sẽ được xóa ngay)...")
    kq = _kiem_tra_ngay(cfg)
    if kq is True:
        print("ĐÃ DUYỆT: YouTube đã duyệt project. Từ giờ agent tự đăng hẹn giờ.")
    elif kq is False:
        print("CHƯA DUYỆT: YouTube vẫn ép video tải lên bằng API về riêng tư. Tiếp tục đăng tay theo dang_tay.txt.")
    else:
        print("KHÔNG XÁC ĐỊNH ĐƯỢC (lỗi mạng, hết hạn mức hoặc chưa đăng nhập). Xem nhat_ky.log, thử lại sau.")


def lam(cfg: dict, so_video: int, dang: bool = True) -> None:
    from .kich_ban import tao_kich_ban
    from .ollama_chay import ollama

    goc = duong_dan(cfg, cfg["chung"]["thu_muc_ra"])
    goc.mkdir(parents=True, exist_ok=True)
    # video dở dang từ lần trước (chưa có kịch bản xong, chưa dựng, hoặc chưa đăng); chỉ nhận thư mục đúng định dạng tên video
    do_dang = [d for d in sorted(goc.iterdir()) if d.is_dir() and MAU_THU_MUC_VIDEO.match(d.name)
               and not _tt_doc(d).get("video_id")]
    can_viet = [d for d in do_dang if not (d / "kich_ban.json").exists()]
    so_moi = max(0, so_video - len(can_viet))
    toi_thieu = float(cfg["chung"].get("dung_luong_toi_thieu_gb", 12))
    trong = _dung_luong_trong_gb(goc)
    if so_moi and trong < toi_thieu:
        log.warning("Ổ đĩa chỉ còn %.1f GB trống, ít hơn mức tối thiểu %.1f GB: KHÔNG tạo video mới đêm nay "
                    "(vẫn làm tiếp video dở). Hãy xóa thư mục đã đăng tay trong dau_ra/ để lấy lại chỗ.", trong, toi_thieu)
        so_moi = 0
    for k in range(so_moi):
        d = goc / datetime.now().strftime(f"%Y%m%d-%H%M%S-{k}")
        d.mkdir()
        can_viet.append(d)
        do_dang.append(d)

    # 1) Viết tất cả kịch bản trong một lần bật Ollama, xong tắt để dành RAM cho dựng video
    if can_viet:
        with ollama(cfg) as url:
            for d in can_viet:
                try:
                    log.info("[%s] Viết truyện", d.name)
                    tao_kich_ban(cfg, d, url)
                except Exception:
                    log.exception("[%s] Lỗi khi viết truyện, bỏ qua video này, lượt sau làm tiếp", d.name)
                    do_dang.remove(d)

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


def lam_moi_anh(cfg: dict) -> int:
    """Chuyển ảnh cũ không đạt bộ lọc phong cảnh sang kho_anh_cu rồi tải đủ ảnh mới."""
    from . import anh_phong_canh
    n = anh_phong_canh.lam_moi_kho(cfg)
    log.info("Đã chuyển %d ảnh cũ sang kho_anh_cu", n)
    can = int(cfg["anh"]["so_anh_moi_video"])
    duoc = anh_phong_canh.tai_them(cfg, can)
    log.info("Đã tải thêm %d/%d ảnh phong cảnh mới", duoc, can)
    print(f"Chuyển {n} ảnh cũ sang kho_anh_cu; tải mới {duoc}/{can} ảnh.")
    return duoc


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m kenh_audio", description="Kênh audio truyện trùng sinh")
    p.add_argument("--cau-hinh", help="đường dẫn file cấu hình khác")
    sub = p.add_subparsers(dest="lenh", required=True)
    sub.add_parser("dang-nhap", help="đăng nhập YouTube lần đầu")
    l = sub.add_parser("lam", help="làm video và đăng hẹn giờ")
    l.add_argument("--so-video", type=int)
    l.add_argument("--khong-dang", action="store_true")
    sub.add_parser("thu", help="chạy thử nhanh, không đăng")
    sub.add_parser("kiem-tra-duyet", help="kiểm tra ngay YouTube đã duyệt project chưa")
    sub.add_parser("nghe-thu", help="tạo file nghe thử các giọng nữ")
    sub.add_parser("lam-moi-anh", help="dọn kho ảnh cũ (không phải phong cảnh) và tải ảnh phong cảnh mới")
    a = p.parse_args(argv)

    cfg = cau_hinh.doc(a.cau_hinh)
    _cai_log(cfg)
    if a.lenh == "dang-nhap":
        from . import youtube
        youtube.dang_nhap(cfg)
    elif a.lenh == "lam":
        lam(cfg, a.so_video or int(cfg["chung"].get("so_video_moi_lan", 1)), dang=not a.khong_dang)
    elif a.lenh == "kiem-tra-duyet":
        kiem_tra_duyet(cfg)
    elif a.lenh == "lam-moi-anh":
        lam_moi_anh(cfg)
    elif a.lenh == "nghe-thu":
        from . import giong_doc
        files = giong_doc.nghe_thu(cfg)
        print("Các file nghe thử:")
        for f in files:
            print("  ", f)
        print("Nghe xong, đổi giọng: sửa vieneu_voice trong kenh_audio/cau_hinh.toml (tên file = tên giọng, _ là khoảng trắng).")
    else:
        thu(cfg)
