"""Đăng nhập YouTube và tải video lên (resumable, hẹn giờ)."""
from __future__ import annotations

import logging
import os
import socket
import ssl
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

from . import cau_hinh as _ch

log = logging.getLogger("kenh_audio.youtube")

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube",
]
LOI_TAM = (500, 502, 503, 504)
LOI_HAN_MUC = {"quotaExceeded", "uploadLimitExceeded", "dailyLimitExceeded", "rateLimitExceeded_daily"}
SO_LAN_TOI_DA = 10
CHUNK = 8 * 1024 * 1024


class LoiHanMuc(Exception):
    """Hết hạn mức YouTube API/ số video tải lên trong ngày: dừng đăng, để lần sau."""


class ChuaDangNhap(Exception):
    """Chưa có hoặc hết hạn token đăng nhập YouTube."""


def _luu_token(cfg: dict, creds) -> None:
    p = _ch.duong_dan(cfg, cfg["youtube"]["token"])
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tam = tempfile.mkstemp(dir=p.parent, prefix=".token.", suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(creds.to_json())
    os.chmod(tam, 0o600)
    os.replace(tam, p)


def dang_nhap(cfg: dict):
    """Đăng nhập OAuth lần đầu (chạy qua đường hầm ssh), lưu token.json."""
    from google_auth_oauthlib.flow import InstalledAppFlow

    cs = _ch.duong_dan(cfg, cfg["youtube"]["client_secret"])
    if not cs.exists():
        raise ChuaDangNhap(
            f"Không thấy file {cs}. Anh tạo OAuth client (Desktop app) rồi copy lên đó, xem HUONG_DAN.md."
        )
    import socket

    def _cong_trong(c: int) -> bool:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as so:
            try:
                so.bind(("127.0.0.1", c))
                return True
            except OSError:
                return False

    cong = next((c for c in (8080, 8085, 8090, 8765, 9080) if _cong_trong(c)), None)
    if cong is None:
        raise RuntimeError("Các cổng 8080/8085/8090/8765/9080 đều đang bận, tắt bớt chương trình rồi thử lại.")
    print()
    print("=" * 64)
    print(f" BƯỚC 1: Trên LAPTOP (PowerShell mới) chạy đúng lệnh này:")
    print(f"     ssh -L {cong}:localhost:{cong} root@<IP-VPS>")
    print(" BƯỚC 2: Mở link bên dưới bằng Chrome trên laptop, chọn kênh, Allow.")
    print("=" * 64)
    flow = InstalledAppFlow.from_client_secrets_file(str(cs), SCOPES)
    creds = flow.run_local_server(
        host="localhost", bind_addr="127.0.0.1", port=cong, open_browser=False,
        authorization_prompt_message="Link đăng nhập: {url}",
        success_message="Đăng nhập xong, anh đóng tab này được rồi.",
    )
    _luu_token(cfg, creds)
    print("Đã lưu token.")
    return creds


def lay_dich_vu(cfg: dict):
    """Trả về đối tượng dịch vụ YouTube; tự refresh token."""
    from google.auth.exceptions import RefreshError
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    tp = _ch.duong_dan(cfg, cfg["youtube"]["token"])
    if not tp.exists():
        raise ChuaDangNhap(
            "Chưa đăng nhập YouTube. Anh chạy: .venv/bin/python -m kenh_audio dang-nhap (xem HUONG_DAN.md)."
        )
    try:
        creds = Credentials.from_authorized_user_file(str(tp), SCOPES)
    except (ValueError, OSError) as e:
        raise ChuaDangNhap(f"File token hỏng ({e}). Anh xóa {tp} rồi chạy lại dang-nhap.") from e
    if not creds.valid:
        if creds.refresh_token:
            try:
                creds.refresh(Request())
            except RefreshError as e:
                raise ChuaDangNhap(
                    "Token đã hết hạn hoặc bị thu hồi (app ở chế độ Testing thì hết hạn sau 7 ngày). "
                    "Anh chạy lại dang-nhap và nên bấm Publish app."
                ) from e
            _luu_token(cfg, creds)
        else:
            raise ChuaDangNhap("Token thiếu refresh_token. Anh xóa token.json rồi chạy lại dang-nhap.")
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def _ly_do(e) -> str:
    try:
        return e.error_details[0].get("reason", "") if getattr(e, "error_details", None) else ""
    except Exception:
        pass
    return ""


def _ly_do_http(e) -> str:
    import json
    r = _ly_do(e)
    if r:
        return r
    try:
        return json.loads(e.content.decode("utf-8"))["error"]["errors"][0]["reason"]
    except Exception:
        return ""


def _la_loi_mang(e: Exception) -> bool:
    return isinstance(e, (ConnectionError, TimeoutError, socket.timeout, socket.error, ssl.SSLError, OSError)) \
        and not isinstance(e, (FileNotFoundError, PermissionError))


def _thu_lai(ham, ten: str):
    """Chạy ham() với backoff; ném LoiHanMuc khi hết quota."""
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
        cho = min(2 ** lan, 120)
        log.warning("%s lỗi (%s), thử lại lần %d/%d sau %ds", ten, loi, lan, SO_LAN_TOI_DA, cho)
        time.sleep(cho)


def _cat_the(the: list, toi_da: int = 480) -> list[str]:
    kq, tong = [], 0
    for t in the or []:
        t = str(t).strip().replace("<", "").replace(">", "")
        if not t or t in kq:
            continue
        them = len(t) + (2 if " " in t else 0) + (1 if kq else 0)  # YouTube tính thêm dấu ngoặc kép + dấu phẩy
        if tong + them > toi_da:
            break
        kq.append(t)
        tong += them
    return kq


def _rfc3339_utc(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def tai_len(cfg: dict, video: Path, thumbnail: Path, tieu_de: str, mo_ta: str,
            the: list, gio_dang: datetime | None) -> str:
    """Tải video lên, đặt thumbnail, trả về video_id."""
    from googleapiclient.http import MediaFileUpload

    yt = lay_dich_vu(cfg)
    tieu_de = (tieu_de or "").replace("<", "").replace(">", "").strip()[:100]
    mo_ta = (mo_ta or "").replace("<", "").replace(">", "")[:5000]
    body = {
        "snippet": {
            "title": tieu_de,
            "description": mo_ta,
            "tags": _cat_the(the),
            "categoryId": str(cfg["youtube"].get("danh_muc", "24")),
            "defaultLanguage": "vi",
            "defaultAudioLanguage": "vi",
        },
        "status": {
            "privacyStatus": "private" if gio_dang else "public",
            "selfDeclaredMadeForKids": False,
            "containsSyntheticMedia": True,
        },
    }
    if gio_dang:
        body["status"]["publishAt"] = _rfc3339_utc(gio_dang)

    media = MediaFileUpload(str(video), mimetype="video/mp4", chunksize=CHUNK, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)

    def tai_tiep():
        return req.next_chunk()

    phan_tram = -1
    resp = None
    while resp is None:
        status, resp = _thu_lai(tai_tiep, "Tải video")
        if status:
            pt = int(status.progress() * 100)
            if pt // 10 != phan_tram // 10:
                log.info("Đã tải %d%%", pt)
                phan_tram = pt
    video_id = resp["id"]
    log.info("Đã tải lên video %s", video_id)

    if thumbnail and Path(thumbnail).exists():
        def dat_thumb():
            return yt.thumbnails().set(
                videoId=video_id,
                media_body=MediaFileUpload(str(thumbnail), mimetype="image/jpeg"),
            ).execute()
        try:
            _thu_lai(dat_thumb, "Đặt thumbnail")
        except LoiHanMuc:
            raise
        except Exception as e:  # noqa: BLE001
            log.warning("Không đặt được thumbnail (video vẫn đã đăng): %s", e)
    return video_id


# ---------------------------------------------------------------- phát hiện project đã qua kiểm duyệt

def _tao_video_thu(duong: Path) -> None:
    """Video thử 3 giây: màn đen 1280x720 + im lặng."""
    import subprocess
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error",
         "-f", "lavfi", "-i", "color=c=black:s=1280x720:r=15:d=3",
         "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
         "-t", "3", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(duong)],
        check=True, capture_output=True, timeout=120,
    )


def kiem_tra_da_duyet(cfg: dict) -> bool | None:
    """Tải thử video 3 giây (unlisted) rồi xem YouTube có ép về private không; luôn xóa video thử.

    True = đã duyệt (còn unlisted), False = chưa duyệt (bị ép private), None = không xác định được.
    Không ném lỗi ra ngoài.
    """
    yt = None
    vid = None
    try:
        from googleapiclient.http import MediaFileUpload

        yt = lay_dich_vu(cfg)
        with tempfile.TemporaryDirectory(prefix="kiemtra_") as tmp:
            f = Path(tmp) / "thu.mp4"
            _tao_video_thu(f)
            body = {
                "snippet": {"title": "kiem tra he thong - se xoa", "description": "", "categoryId": "24"},
                "status": {"privacyStatus": "unlisted", "selfDeclaredMadeForKids": False},
            }
            media = MediaFileUpload(str(f), mimetype="video/mp4", chunksize=CHUNK, resumable=True)
            req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
            resp = None
            while resp is None:
                _, resp = _thu_lai(req.next_chunk, "Tải video thử")
            vid = resp["id"]
        log.info("Đã tải video thử %s để kiểm tra kiểm duyệt", vid)

        privacy = None
        for lan in range(15):  # tối đa ~5 phút, 20 giây một lần
            r = _thu_lai(lambda: yt.videos().list(part="status", id=vid).execute(), "Đọc trạng thái video thử")
            items = (r or {}).get("items") or []
            st = items[0].get("status", {}) if items else {}
            privacy = st.get("privacyStatus")
            if st.get("uploadStatus") and st.get("uploadStatus") != "uploaded":
                break
            if lan < 14:
                time.sleep(20)
        if privacy == "unlisted":
            return True
        if privacy == "private":
            return False
        return None
    except Exception as e:  # noqa: BLE001  (gồm LoiHanMuc, ChuaDangNhap, lỗi mạng, thiếu ffmpeg)
        log.warning("Không kiểm tra được trạng thái kiểm duyệt: %s", e)
        return None
    finally:
        if vid and yt is not None:
            try:
                _thu_lai(lambda: yt.videos().delete(id=vid).execute(), "Xóa video thử")
                log.info("Đã xóa video thử %s", vid)
            except Exception as e:  # noqa: BLE001
                log.warning("KHÔNG xóa được video thử %s, anh xóa tay trong YouTube Studio: %s", vid, e)


def tieu_de_da_co_tren_kenh(cfg: dict) -> set[str]:
    """Tiêu đề của 200 video gần nhất trên kênh (để biết video nào đã đăng tay)."""
    yt = lay_dich_vu(cfg)
    kenh = _thu_lai(lambda: yt.channels().list(part="contentDetails", mine=True).execute(), "Đọc kênh")
    ds_up = kenh["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    kq: set[str] = set()
    trang = None
    for _ in range(4):
        r = _thu_lai(lambda: yt.playlistItems().list(
            part="snippet", playlistId=ds_up, maxResults=50, pageToken=trang).execute(), "Đọc danh sách video")
        for it in r.get("items", []):
            t = (it.get("snippet") or {}).get("title")
            if t:
                kq.add(t.strip())
        trang = r.get("nextPageToken")
        if not trang:
            break
    return kq
