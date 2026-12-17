"""YouTube: đăng nhập (mỗi kênh một token riêng), tải lên có thử lại, hẹn giờ theo giờ VN, thumbnail,
phát hiện project đã/chưa được duyệt kiểm định (chưa duyệt thì xuất dang_tay.txt).

    youtube.dang_nhap(cfg)                      # một lần, qua ssh -L
    r = youtube.dang(cfg, video, thumb, tieu_de, mo_ta, the, gio_dang)   # đường cao cấp: đăng hoặc xuất dang_tay.txt
"""
from __future__ import annotations

import json
import logging
import os
import socket
import ssl
import subprocess
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import cau_hinh as _ch

log = logging.getLogger("kenh_chung.youtube")

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube",
]
LOI_TAM = (500, 502, 503, 504)
LOI_HAN_MUC = {"quotaExceeded", "uploadLimitExceeded", "dailyLimitExceeded", "rateLimitExceeded_daily"}
SO_LAN_TOI_DA = 10
CHUNK = 8 * 1024 * 1024
CONG_UNG_VIEN = (8080, 8085, 8090, 8765, 9080)


class LoiHanMuc(Exception):
    """Hết hạn mức YouTube API / số video tải lên trong ngày: dừng đăng, để lần sau."""


class ChuaDangNhap(Exception):
    """Chưa có hoặc hết hạn token đăng nhập YouTube."""


# ---------------------------------------------------------------- đăng nhập
def _luu_token(cfg: dict, creds) -> None:
    p = _ch.duong_token(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tam = tempfile.mkstemp(dir=p.parent, prefix=".token.", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(creds.to_json())
    os.chmod(tam, 0o600)
    os.replace(tam, p)


def _cong_trong(c: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as so:
        try:
            so.bind(("127.0.0.1", c))
            return True
        except OSError:
            return False


def chon_cong() -> int:
    """Chọn cổng trống trong danh sách cố định (để anh mở ssh -L đúng cổng)."""
    cong = next((c for c in CONG_UNG_VIEN if _cong_trong(c)), None)
    if cong is None:
        raise RuntimeError(f"Các cổng {'/'.join(map(str, CONG_UNG_VIEN))} đều đang bận, tắt bớt chương trình rồi thử lại.")
    return cong


def dang_nhap(cfg: dict):
    """Đăng nhập OAuth lần đầu cho kênh này (chạy qua đường hầm ssh), lưu token riêng của kênh."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    cs = _ch.duong_client_secret(cfg)
    if not cs.exists():
        raise ChuaDangNhap(f"Không thấy file {cs}. Tạo OAuth client (Desktop app) cho project Google Cloud "
                           f"của kênh này rồi copy lên đó, xem HUONG_DAN.md.")
    cong = chon_cong()
    print()
    print("=" * 64)
    print(" BƯỚC 1: Trên LAPTOP (PowerShell mới) chạy đúng lệnh này:")
    print(f"     ssh -L {cong}:localhost:{cong} root@<IP-VPS>")
    print(" BƯỚC 2: Mở link bên dưới bằng Chrome trên laptop, chọn đúng kênh, Allow.")
    print("=" * 64)
    flow = InstalledAppFlow.from_client_secrets_file(str(cs), SCOPES)
    creds = flow.run_local_server(
        host="localhost", bind_addr="127.0.0.1", port=cong, open_browser=False,
        authorization_prompt_message="Link đăng nhập: {url}",
        success_message="Đăng nhập xong, đóng tab này được rồi.",
    )
    _luu_token(cfg, creds)
    print("Đã lưu token.")
    return creds


def lay_dich_vu(cfg: dict):
    """Đối tượng dịch vụ YouTube v3 của kênh; tự refresh token."""
    from google.auth.exceptions import RefreshError
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    tp = _ch.duong_token(cfg)
    if not tp.exists():
        raise ChuaDangNhap("Chưa đăng nhập YouTube cho kênh này. Chạy: kenh (chọn kênh, Đăng nhập YouTube).")
    try:
        creds = Credentials.from_authorized_user_file(str(tp), SCOPES)
    except (ValueError, OSError) as e:
        raise ChuaDangNhap(f"File token hỏng ({e}). Xoá {tp} rồi đăng nhập lại.") from e
    if not creds.valid:
        if creds.refresh_token:
            try:
                creds.refresh(Request())
            except RefreshError as e:
                raise ChuaDangNhap("Token hết hạn hoặc bị thu hồi (app ở chế độ Testing thì hết hạn sau 7 ngày). "
                                   "Đăng nhập lại và nên bấm Publish app.") from e
            _luu_token(cfg, creds)
        else:
            raise ChuaDangNhap("Token thiếu refresh_token. Xoá token rồi đăng nhập lại.")
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


# ---------------------------------------------------------------- thử lại
def _ly_do_http(e) -> str:
    try:
        if getattr(e, "error_details", None):
            r = e.error_details[0].get("reason", "")
            if r:
                return r
    except Exception:  # noqa: BLE001
        pass
    try:
        return json.loads(e.content.decode("utf-8"))["error"]["errors"][0]["reason"]
    except Exception:  # noqa: BLE001
        return ""


def _la_loi_mang(e: Exception) -> bool:
    return isinstance(e, (ConnectionError, TimeoutError, socket.timeout, socket.error, ssl.SSLError, OSError)) \
        and not isinstance(e, (FileNotFoundError, PermissionError))


def thu_lai(ham, ten: str, cho_toi_da: int = 120):
    """Chạy ham() với backoff; ném LoiHanMuc khi hết quota; lỗi 5xx/mạng thì thử lại tới SO_LAN_TOI_DA lần."""
    from googleapiclient.errors import HttpError

    for lan in range(1, SO_LAN_TOI_DA + 1):
        try:
            return ham()
        except HttpError as e:
            st = getattr(e.resp, "status", 0)
            ly_do = _ly_do_http(e)
            if st == 403 and ly_do in LOI_HAN_MUC:
                raise LoiHanMuc(f"YouTube báo hết hạn mức ({ly_do}); dừng đăng, để lần sau.") from e
            if st not in LOI_TAM or lan == SO_LAN_TOI_DA:
                raise
            loi = f"HTTP {st}"
        except Exception as e:  # noqa: BLE001
            if not _la_loi_mang(e) or lan == SO_LAN_TOI_DA:
                raise
            loi = repr(e)
        cho = min(2 ** lan, cho_toi_da)
        log.warning("%s lỗi (%s), thử lại lần %d/%d sau %ds", ten, loi, lan, SO_LAN_TOI_DA, cho)
        time.sleep(cho)


# ---------------------------------------------------------------- giờ đăng
def _cat_the(the: list, toi_da: int = 480) -> list[str]:
    kq, tong = [], 0
    for t in the or []:
        t = str(t).strip().replace("<", "").replace(">", "")
        if not t or t in kq:
            continue
        them = len(t) + (2 if " " in t else 0) + (1 if kq else 0)
        if tong + them > toi_da:
            break
        kq.append(t)
        tong += them
    return kq


def rfc3339_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def chu_gio(cfg: dict, dt: datetime) -> str:
    """Giờ để anh đọc: luôn có giờ VN; kênh đăng theo múi giờ khác thì ghi kèm giờ nơi đó."""
    s = dt.astimezone(ZoneInfo("Asia/Ho_Chi_Minh")).strftime("%d/%m/%Y %H:%M (giờ VN)")
    tz = cfg["youtube"].get("mui_gio", "Asia/Ho_Chi_Minh")
    return s if tz == "Asia/Ho_Chi_Minh" else s + f" = {dt.astimezone(ZoneInfo(tz)):%H:%M} {tz.split('/')[-1].replace('_', ' ')}"


def gio_vn(cfg: dict, ngay: str, hhmm: str) -> datetime:
    """Ghép ngày "YYYY-MM-DD" + giờ "HH:MM" theo múi giờ cấu hình (mặc định Asia/Ho_Chi_Minh) thành datetime có tz."""
    tz = ZoneInfo(cfg["youtube"].get("mui_gio", "Asia/Ho_Chi_Minh"))
    h, m = (int(x) for x in hhmm.split(":"))
    y, mo, d = (int(x) for x in ngay.split("-"))
    return datetime(y, mo, d, h, m, tzinfo=tz)


def gio_dang_ke_tiep(cfg: dict, gio: list[str] | None = None, bay_gio: datetime | None = None,
                     cach_toi_thieu_phut: int = 20, bo_qua: set[datetime] | None = None) -> datetime | None:
    """Mốc giờ đăng kế tiếp (theo cfg["youtube"]["mui_gio"], tự đổi giờ mùa hè) trong danh sách "HH:MM" (mặc định cfg["youtube"]["gio_dang"]), cách bây giờ
    ít nhất `cach_toi_thieu_phut` (YouTube yêu cầu publishAt ở tương lai) và không nằm trong `bo_qua`.
    Danh sách rỗng -> None (đăng ngay)."""
    gio = gio if gio is not None else cfg["youtube"].get("gio_dang", [])
    if not gio:
        return None
    tz = ZoneInfo(cfg["youtube"].get("mui_gio", "Asia/Ho_Chi_Minh"))
    bay_gio = (bay_gio or datetime.now(tz)).astimezone(tz)
    gioi_han = bay_gio + timedelta(minutes=cach_toi_thieu_phut)
    bo_qua = bo_qua or set()
    for ngay in range(0, 15):
        d = (bay_gio + timedelta(days=ngay)).date()
        for hm in sorted(gio):
            h, m = (int(x) for x in hm.split(":"))
            ung = datetime(d.year, d.month, d.day, h, m, tzinfo=tz)
            if ung >= gioi_han and ung not in bo_qua:
                return ung
    return None


# ---------------------------------------------------------------- tải lên
def tai_len(cfg: dict, video: Path, thumbnail: Path | None, tieu_de: str, mo_ta: str, the: list,
            gio_dang: datetime | None = None, *, rieng_tu: bool | None = None, danh_muc: str | None = None,
            ngon_ngu: str | None = None) -> str:
    """Tải video lên, đặt thumbnail, trả về video_id.
    `gio_dang` (datetime có tz) -> private + publishAt; None -> công khai ngay (hoặc private nếu rieng_tu=True)."""
    from googleapiclient.http import MediaFileUpload

    yt = lay_dich_vu(cfg)
    yc = cfg["youtube"]
    ngon_ngu = ngon_ngu or cfg["kenh"].get("ngon_ngu", "en")
    tieu_de = (tieu_de or "").replace("<", "").replace(">", "").strip()[:100]
    mo_ta = (mo_ta or "").replace("<", "").replace(">", "")[:5000]
    body = {
        "snippet": {"title": tieu_de, "description": mo_ta, "tags": _cat_the(the),
                    "categoryId": str(danh_muc or yc.get("danh_muc", "25")),
                    "defaultLanguage": ngon_ngu, "defaultAudioLanguage": ngon_ngu},
        "status": {"privacyStatus": "private" if (gio_dang or rieng_tu) else "public",
                   "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True},
    }
    if gio_dang:
        body["status"]["publishAt"] = rfc3339_utc(gio_dang)
    media = MediaFileUpload(str(video), mimetype="video/mp4", chunksize=CHUNK, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    phan_tram, resp = -1, None
    while resp is None:
        status, resp = thu_lai(req.next_chunk, "Tải video")
        if status:
            pt = int(status.progress() * 100)
            if pt // 10 != phan_tram // 10:
                log.info("Đã tải %d%%", pt)
                phan_tram = pt
    video_id = resp["id"]
    log.info("Đã tải lên video %s", video_id)
    if thumbnail and Path(thumbnail).exists():
        dat_thumbnail(yt, video_id, Path(thumbnail))
    return video_id


def dat_thumbnail(yt, video_id: str, thumbnail: Path) -> bool:
    """Đặt thumbnail; lỗi (trừ hết hạn mức) chỉ cảnh báo vì video đã lên."""
    from googleapiclient.http import MediaFileUpload

    def f():
        return yt.thumbnails().set(videoId=video_id, media_body=MediaFileUpload(str(thumbnail), mimetype="image/jpeg")).execute()
    try:
        thu_lai(f, "Đặt thumbnail")
        return True
    except LoiHanMuc:
        raise
    except Exception as e:  # noqa: BLE001
        log.warning("Không đặt được thumbnail (video vẫn đã đăng): %s", e)
        return False


# ---------------------------------------------------------------- kiểm duyệt
def _tao_video_thu(duong: Path) -> None:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "color=c=black:s=1280x720:r=15:d=3",
                    "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "3", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", str(duong)], check=True, capture_output=True, timeout=120)


def kiem_tra_da_duyet(cfg: dict) -> bool | None:
    """Tải thử video 3 giây (unlisted) rồi xem YouTube có ép về private không; luôn xoá video thử.
    True = đã duyệt, False = chưa duyệt (bị ép private), None = không xác định. Không ném lỗi ra ngoài.
    Tốn ~1.650 đơn vị hạn mức mỗi lần."""
    yt, vid = None, None
    try:
        from googleapiclient.http import MediaFileUpload
        yt = lay_dich_vu(cfg)
        with tempfile.TemporaryDirectory(prefix="kiemtra_") as tmp:
            f = Path(tmp) / "thu.mp4"
            _tao_video_thu(f)
            body = {"snippet": {"title": "kiem tra he thong - se xoa", "description": "", "categoryId": "24"},
                    "status": {"privacyStatus": "unlisted", "selfDeclaredMadeForKids": False}}
            media = MediaFileUpload(str(f), mimetype="video/mp4", chunksize=CHUNK, resumable=True)
            req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
            resp = None
            while resp is None:
                _, resp = thu_lai(req.next_chunk, "Tải video thử")
            vid = resp["id"]
        privacy = None
        for lan in range(15):
            r = thu_lai(lambda: yt.videos().list(part="status", id=vid).execute(), "Đọc trạng thái video thử")
            items = (r or {}).get("items") or []
            st = items[0].get("status", {}) if items else {}
            privacy = st.get("privacyStatus")
            if st.get("uploadStatus") and st.get("uploadStatus") != "uploaded":
                break
            if lan < 14:
                time.sleep(20)
        return True if privacy == "unlisted" else False if privacy == "private" else None
    except Exception as e:  # noqa: BLE001
        log.warning("Không kiểm tra được trạng thái kiểm duyệt: %s", e)
        return None
    finally:
        if vid and yt is not None:
            try:
                thu_lai(lambda: yt.videos().delete(id=vid).execute(), "Xoá video thử")
            except Exception as e:  # noqa: BLE001
                log.warning("KHÔNG xoá được video thử %s, xoá tay trong YouTube Studio: %s", vid, e)


def _file_kiem_duyet(cfg: dict) -> Path:
    return _ch.duong_du_lieu(cfg) / "kiem_duyet.json"


def doc_kiem_duyet(cfg: dict) -> dict:
    p = _file_kiem_duyet(cfg)
    try:
        return json.loads(p.read_text("utf-8")) if p.exists() else {}
    except ValueError:
        return {}


def ghi_nhan_duyet(cfg: dict, da_duyet: bool | None) -> dict:
    """Ghi nhận kết quả kiểm duyệt vào du_lieu/<ma>/kiem_duyet.json. None (không rõ) giữ trạng thái cũ."""
    d = doc_kiem_duyet(cfg)
    if da_duyet is not None:
        d["da_duyet"] = bool(da_duyet)
    d["lan_kiem_tra_cuoi"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    _file_kiem_duyet(cfg).write_text(json.dumps(d, ensure_ascii=False, indent=1), "utf-8")
    return d


def da_duoc_duyet(cfg: dict, tu_kiem_tra: bool = True) -> bool:
    """Project đã được duyệt kiểm định chưa? True nếu cấu hình ép (da_qua_kiem_duyet) hoặc đã ghi nhận.
    Nếu chưa duyệt, bật `tu_kiem_tra_duyet` và lần kiểm tra cuối > 20 giờ thì thử lại (1 lần/ngày)."""
    yc = cfg["youtube"]
    if yc.get("da_qua_kiem_duyet"):
        return True
    d = doc_kiem_duyet(cfg)
    if d.get("da_duyet"):
        return True
    if tu_kiem_tra and yc.get("tu_kiem_tra_duyet", True):
        cuoi = d.get("lan_kiem_tra_cuoi")
        cu = True
        if cuoi:
            try:
                cu = datetime.now(timezone.utc) - datetime.strptime(cuoi, "%Y-%m-%dT%H:%M:%SZ").replace(
                    tzinfo=timezone.utc) > timedelta(hours=20)
            except ValueError:
                cu = True
        if cu:
            return bool(ghi_nhan_duyet(cfg, kiem_tra_da_duyet(cfg)).get("da_duyet"))
    return False


# ---------------------------------------------------------------- đường cao cấp: đăng hoặc xuất dang_tay
def xuat_dang_tay(cfg: dict, thu_muc: Path, video: Path, thumbnail: Path | None, tieu_de: str, mo_ta: str,
                  the: list, gio_dang: datetime | None) -> Path:
    """Ghi dang_tay.txt (tiêu đề, mô tả, thẻ, giờ đăng, đường dẫn file) để đăng tay trên YouTube Studio."""
    thu_muc.mkdir(parents=True, exist_ok=True)
    p = thu_muc / "dang_tay.txt"
    gio = chu_gio(cfg, gio_dang) if gio_dang else "ngay khi xong"
    p.write_text(
        f"ĐĂNG TAY VÀO YOUTUBE STUDIO (project chưa được duyệt kiểm định nên API chỉ tải lên riêng tư)\n"
        f"Kênh: {cfg['kenh'].get('ten', '')}\n\n"
        f"TIÊU ĐỀ:\n{tieu_de}\n\nMÔ TẢ:\n{mo_ta}\n\nTHẺ:\n{', '.join(_cat_the(the))}\n\n"
        f"GIỜ ĐĂNG: {gio}\nDANH MỤC (categoryId): {cfg['youtube'].get('danh_muc', '25')}\n"
        f"NGÔN NGỮ: {cfg['kenh'].get('ngon_ngu', 'en')}\n"
        f"Chọn: không dành cho trẻ em; bật 'nội dung thay đổi hoặc tổng hợp' (có dùng giọng AI).\n\n"
        f"FILE VIDEO: {video}\nFILE THUMBNAIL: {thumbnail or '(không có)'}\n", "utf-8")
    return p


def xoa_file_cuc_bo(*duong: Path | str | None) -> None:
    """Xoá file đã đăng xong (ổ đĩa ít) và thư mục cha nếu rỗng."""
    for d in duong:
        if not d:
            continue
        p = Path(d)
        try:
            p.unlink(missing_ok=True)
            if p.parent.exists() and not any(p.parent.iterdir()):
                p.parent.rmdir()
        except OSError as e:
            log.warning("Không xoá được %s: %s", p, e)


def dang(cfg: dict, video: Path | str, thumbnail: Path | str | None, tieu_de: str, mo_ta: str, the: list,
         gio_dang: datetime | None = None, *, thu_muc_dang_tay: Path | None = None, xoa_them: list | None = None,
         kiem_tra_duyet: bool = True) -> dict:
    """Đăng một video:
    - Đã duyệt kiểm định -> tải lên (hẹn giờ nếu có `gio_dang` và cfg hen_gio), thành công thì xoá file cục bộ.
    - Chưa duyệt -> không tải, xuất dang_tay.txt cạnh video, giữ file.
    Trả về {"trang_thai": "da_dang"|"dang_tay", "video_id": str|None, "dang_tay_txt": Path|None}.
    Có thể ném LoiHanMuc / ChuaDangNhap."""
    video = Path(video)
    thumbnail = Path(thumbnail) if thumbnail else None
    yc = cfg["youtube"]
    if not da_duoc_duyet(cfg, kiem_tra_duyet):
        p = xuat_dang_tay(cfg, thu_muc_dang_tay or video.parent, video, thumbnail, tieu_de, mo_ta, the, gio_dang)
        log.info("Chưa được duyệt kiểm định: đã xuất %s", p)
        return {"trang_thai": "dang_tay", "video_id": None, "dang_tay_txt": p}
    hen = gio_dang if (gio_dang and yc.get("hen_gio", True)) else None
    vid = tai_len(cfg, video, thumbnail, tieu_de, mo_ta, the, hen)
    if yc.get("xoa_sau_khi_dang", True):
        xoa_file_cuc_bo(video, thumbnail, *(xoa_them or []))
    return {"trang_thai": "da_dang", "video_id": vid, "dang_tay_txt": None}


def dang_hang_doi(cfg: dict, tt=None) -> dict:
    """Xử lý hàng đợi: mỗi video 'cho' được đăng (hoặc chuyển 'dang_tay'). Hết hạn mức thì dừng, để lần sau.
    Trả về {"da_dang": n, "dang_tay": n, "loi": n, "dung_vi_han_muc": bool}."""
    from . import trang_thai as _tt
    tt = tt or _tt.mo(cfg)
    kq = {"da_dang": 0, "dang_tay": 0, "loi": 0, "dung_vi_han_muc": False}
    for h in tt.cho_dang():
        video = Path(h["duong_dan"])
        if not video.exists():
            tt.doi_trang_thai(h["id"], "loi", loi="Không thấy file video")
            kq["loi"] += 1
            continue
        gio = None
        if h["gio_dang"]:
            gio = datetime.strptime(h["gio_dang"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
            if gio < datetime.now(timezone.utc) + timedelta(minutes=15):
                gio = None  # giờ đã qua: đăng ngay
        try:
            tt.doi_trang_thai(h["id"], "dang_tai")
            r = dang(cfg, video, h["thumbnail"] or None, h["tieu_de"], h["mo_ta"], h["the"], gio)
        except LoiHanMuc as e:
            tt.doi_trang_thai(h["id"], "cho", loi=str(e))
            kq["dung_vi_han_muc"] = True
            break
        except ChuaDangNhap as e:
            tt.doi_trang_thai(h["id"], "cho", loi=str(e))
            kq["loi"] += 1
            break
        except Exception as e:  # noqa: BLE001
            log.exception("Đăng lỗi")
            tt.doi_trang_thai(h["id"], "loi", loi=repr(e)[:500])
            kq["loi"] += 1
            continue
        tt.doi_trang_thai(h["id"], r["trang_thai"], video_id=r["video_id"])
        kq[r["trang_thai"]] += 1
    return kq


def xac_nhan_dang_tay(cfg: dict, id_hang_doi: int, tt=None) -> None:
    """Đã đăng tay xong: đánh dấu và xoá file cục bộ."""
    from . import trang_thai as _tt
    tt = tt or _tt.mo(cfg)
    h = next((x for x in tt.hang_doi() if x["id"] == id_hang_doi), None)
    if not h:
        raise KeyError(id_hang_doi)
    tt.doi_trang_thai(id_hang_doi, "da_dang", video_id="dang-tay")
    if cfg["youtube"].get("xoa_sau_khi_dang", True):
        xoa_file_cuc_bo(h["duong_dan"], h["thumbnail"], Path(h["duong_dan"]).parent / "dang_tay.txt")


def tieu_de_da_co_tren_kenh(cfg: dict) -> set[str]:
    """Tiêu đề 200 video gần nhất trên kênh (để biết video nào đã đăng tay)."""
    yt = lay_dich_vu(cfg)
    kenh = thu_lai(lambda: yt.channels().list(part="contentDetails", mine=True).execute(), "Đọc kênh")
    ds_up = kenh["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    kq: set[str] = set()
    trang = None
    for _ in range(4):
        r = thu_lai(lambda: yt.playlistItems().list(part="snippet", playlistId=ds_up, maxResults=50,
                                                    pageToken=trang).execute(), "Đọc danh sách video")
        for it in r.get("items", []):
            t = (it.get("snippet") or {}).get("title")
            if t:
                kq.add(t.strip())
        trang = r.get("nextPageToken")
        if not trang:
            break
    return kq
