"""Hợp đồng gói kênh với kenh_chung: dung_nen(cfg), lam_thu(cfg, thu_muc), san_tin(cfg).

Mỗi ngày lúc 17:30 giờ New York (nice 19, nhường các kênh tin): làm tập kế tiếp cho tới khi có sẵn video cho `lam_truoc_ngay` ngày tới (2 tập),
tối đa 2 tập mỗi lần. Mỗi ngày đăng 1 tập lúc 11:00 giờ New York (`[youtube] gio_dang`); không có Short. Tiến độ nằm trong SQLite
(`tien_do` tên "tap"); kịch bản đã viết được giữ lại nên mất điện hoặc dựng hỏng không phải viết lại từ đầu.
"""
from __future__ import annotations

import json
import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path

from kenh_chung import cau_hinh as _ch
from kenh_chung import khoa, nguon_media, ollama, trang_thai, youtube

from . import dung, hinh, kich_ban, mo_ta, nguon
from . import tap as _tap

log = logging.getLogger("kenh_sach_kinh_dien")
KICH_BAN_MAU = Path(__file__).with_name("kich_ban_mau.json")


def san_tin(cfg: dict) -> None:
    """Kênh sách không săn tin."""


def _iso(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def thu_muc_tap(cfg: dict, so: int) -> Path:
    return _ch.duong_dau_ra(cfg) / f"tap_{so:03d}"


def so_tap_co_san(tt, bay: datetime | None = None) -> int:
    """Số video dài sẽ công khai từ giờ trở đi, kể cả bản đã tải lên YouTube và đang hẹn giờ."""
    bay = bay or datetime.now(timezone.utc)
    return sum(1 for h in tt.hang_doi() if h["loai"] == "tap_dai" and h["trang_thai"] != "loi" and h["gio_dang"] and _iso(h["gio_dang"]) > bay)


def so_can_san(cfg: dict) -> int:
    """Số tập cần có sẵn: số ngày làm trước x số giờ đăng mỗi ngày."""
    return int(cfg["tap"]["lam_truoc_ngay"]) * len(cfg["youtube"]["gio_dang"])


def gio_trong(cfg: dict, tt, bay: datetime | None = None) -> datetime:
    """Giờ đăng kế tiếp chưa có tập nào giữ chỗ."""
    ban = {_iso(h["gio_dang"]) for h in tt.hang_doi() if h["loai"] == "tap_dai" and h["gio_dang"]}
    g = youtube.gio_dang_ke_tiep(cfg, bay_gio=bay, bo_qua=ban)
    if g is None:
        raise RuntimeError("Chưa đặt [youtube] gio_dang cho kênh sách kinh điển")
    return g


# ---------------------------------------------------------------- làm một tập
def viet(cfg: dict, tap: dict, thu_muc: Path, nhuong=None) -> tuple[dict, dict]:
    """(kịch bản, tư liệu); dùng lại bản đã lưu nếu có."""
    thu_muc.mkdir(parents=True, exist_ok=True)
    f_tl, f_kb = thu_muc / "tu_lieu.json", thu_muc / "kich_ban.json"
    if f_tl.exists():
        tl = json.loads(f_tl.read_text("utf-8"))
    else:
        tl = nguon.lay_tu_lieu(cfg, tap)
        f_tl.write_text(json.dumps(tl, ensure_ascii=False), "utf-8")
    if f_kb.exists():
        return json.loads(f_kb.read_text("utf-8")), tl
    with ollama.ollama(cfg):
        kb = kich_ban.viet_tap(cfg, tap, tl, nhuong, thu_muc / "dang_viet.json")
    f_kb.write_text(json.dumps(kb, ensure_ascii=False, indent=1), "utf-8")
    (thu_muc / "dang_viet.json").unlink(missing_ok=True)
    # hồ sơ nội bộ để tra lại dữ kiện (không đưa lên hình)
    (nguon_media.thu_muc_nguon_noi_bo(cfg) / f"tap_{tap['so']:03d}.json").write_text(json.dumps(
        {"tap": tap["so"], "tieu_de": tap["tieu_de"], "gutenberg": tap["gutenberg"], "trang": [{"ten": t["ten"], "phien_ban": t["phien_ban"]} for t in tl["trang"]],
         "kich_ban": kb, "mo_hinh": cfg["ollama"]["model"]}, ensure_ascii=False, indent=1), "utf-8")
    return kb, tl


def dung_tap(cfg: dict, tap: dict, kb: dict, tl: dict, thu_muc: Path, nhuong=None, *, co_dai: bool = True) -> dict:
    """Tìm ảnh và dựng video của tập đã có kịch bản. Không đụng hàng đợi hay tiến độ."""
    if nhuong:
        nhuong()
    anh = hinh.lay_anh(cfg, tap, tl, kb["chuong"], thu_muc / "media", nhuong)
    kq = {"tap": tap, "kb": kb, "so_anh": len(anh), "thumbnail": dung.tao_thumbnail(cfg, tap, kb, anh, thu_muc / "thumbnail.jpg")}
    if co_dai:
        kq["dai"] = dung.dung_dai(cfg, tap, kb, anh, thu_muc, nhuong)
        if kq["dai"]["thoi_luong"] < cfg["kich_ban"]["phut_toi_thieu"] * 60:
            (thu_muc / "kich_ban.json").unlink(missing_ok=True)       # lần sau viết lại
            raise kich_ban.KhongViet(f"video chỉ dài {kq['dai']['thoi_luong'] / 60:.1f} phút")
    return kq


def lam_tap(cfg: dict, so: int, thu_muc: Path, nhuong=None, *, co_dai: bool = True) -> dict:
    """Viết, tìm ảnh, dựng tập `so`. Không đụng hàng đợi hay tiến độ."""
    tap = _tap.lay(so)
    if not tap:
        raise ValueError(f"Không có tập {so}")
    kb, tl = viet(cfg, tap, thu_muc, nhuong)
    return dung_tap(cfg, tap, kb, tl, thu_muc, nhuong, co_dai=co_dai)


def xep_hang(cfg: dict, tt, kq: dict, gio: datetime) -> None:
    tap, kb = kq["tap"], kq["kb"]
    tt.them_hang_doi(kq["dai"]["video"], gio, tieu_de=mo_ta.tieu_de_dai(cfg, tap), mo_ta=mo_ta.mo_ta_dai(cfg, tap, kb, kq["dai"]["moc"]),
                     the=mo_ta.the(cfg, tap), thumbnail=kq["thumbnail"], loai="tap_dai",
                     meta={"tap": tap["so"], "thoi_luong": round(kq["dai"]["thoi_luong"], 1), "so_anh": kq["so_anh"]})


def don(thu_muc: Path) -> None:
    """Xoá file trung gian, giữ video, thumbnail và kịch bản."""
    for x in ("media", "hinh"):
        shutil.rmtree(thu_muc / x, ignore_errors=True)
    for x in ("dai.wav", "dai.wav.json", "tu_lieu.json", "so_do.png"):
        (thu_muc / x).unlink(missing_ok=True)


def dung_nen(cfg: dict, bay: datetime | None = None, nhuong=khoa.nhuong_uu_tien) -> list[int]:
    """Timer "dung-nen" (17:30 New York). Trả về số các tập vừa làm xong."""
    khoa.ha_uu_tien_tien_trinh()
    tt = trang_thai.mo(cfg)
    c, xong = cfg["tap"], []
    for _ in range(int(c["tap_moi_dem"])):
        if so_tap_co_san(tt, bay) >= so_can_san(cfg):
            log.info("Đã có sẵn %d tập chờ đăng, nghỉ", so_tap_co_san(tt, bay))
            break
        trong = shutil.disk_usage(_ch.duong_du_lieu(cfg)).free / 2**30
        if trong < cfg["chung"]["dung_luong_toi_thieu_gb"]:
            log.warning("Ổ đĩa còn %.1f GB, không làm tập mới", trong)
            break
        td = tt.lay_tien_do("tap")
        so, meta = td["tap"] + 1, td["meta"]
        if not _tap.lay(so):
            log.info("Đã làm hết %d tập trong danh sách. Thêm sách mới vào kenh_sach_kinh_dien/danh_sach_tap.txt", td["tap"])
            break
        thu_muc = thu_muc_tap(cfg, so)
        try:
            kq = lam_tap(cfg, so, thu_muc, nhuong)
        except Exception as e:  # noqa: BLE001
            hong = int(meta.get("hong", 0)) + 1 if meta.get("tap_hong") == so else 1
            log.exception("Tập %d hỏng (lần %d)", so, hong)
            if hong >= int(c["hong_toi_da"]):
                log.error("Bỏ qua tập %d sau %d lần hỏng", so, hong)
                tt.dat_tien_do("tap", so, {"bo_qua": [*meta.get("bo_qua", []), so]})
                shutil.rmtree(thu_muc, ignore_errors=True)
                continue
            tt.dat_tien_do("tap", td["tap"], {**meta, "tap_hong": so, "hong": hong, "loi": str(e)[:200]})
            break
        xep_hang(cfg, tt, kq, gio_trong(cfg, tt, bay))
        tt.dat_tien_do("tap", so, {"bo_qua": meta.get("bo_qua", [])})
        don(thu_muc)
        xong.append(so)
        log.info("Xong tập %d: %.1f phút", so, kq["dai"]["thoi_luong"] / 60)
    return xong


def lam_thu(cfg: dict, thu_muc: Path) -> Path | None:
    """Làm thử tập kế tiếp (đủ các bước viết, kiểm, tìm ảnh, dựng), KHÔNG đăng và không đổi tiến độ."""
    so = trang_thai.mo(cfg).tap_ke_tiep("tap")
    if not _tap.lay(so):
        return None
    return lam_tap(cfg, so, Path(thu_muc))["dai"]["video"]


def lam_mau(cfg: dict, thu_muc: Path, kich_ban_json: Path = KICH_BAN_MAU, nhuong=None) -> dict:
    """Video mẫu KHÔNG cần Ollama: kịch bản viết tay trong `kich_ban_mau.json` ({"so": số tập trong danh sách, "kich_ban": {...}}) chạy qua đúng đường dựng thật
    (lấy ảnh PD/CC0 thật nếu có mạng, đọc giọng, dựng, thumbnail). Trả về {"video","thumbnail","thoi_luong","so_anh"}."""
    mau = json.loads(Path(kich_ban_json).read_text("utf-8"))
    tap = _tap.lay(int(mau["so"]))
    thu_muc = Path(thu_muc)
    thu_muc.mkdir(parents=True, exist_ok=True)
    tl = nguon.lay_tu_lieu(cfg, tap) if mau.get("lay_tu_lieu", True) else {"trang": [], "muc": [], "chu": ""}
    kq = dung_tap(cfg, tap, mau["kich_ban"], tl, thu_muc, nhuong)
    return {"video": kq["dai"]["video"], "thumbnail": kq["thumbnail"], "thoi_luong": kq["dai"]["thoi_luong"], "so_anh": kq["so_anh"]}
