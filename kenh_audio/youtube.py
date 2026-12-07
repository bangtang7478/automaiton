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
    print("Trên laptop, mở một cửa sổ terminal khác và chạy:")
    print("    ssh -L 8080:localhost:8080 <user>@<IP_VPS>")
    print("Rồi mở đường link hiện ra bên dưới trong trình duyệt trên laptop và cho phép truy cập.")
    flow = InstalledAppFlow.from_client_secrets_file(str(cs), SCOPES)
    creds = flow.run_local_server(
        host="localhost", port=8080, open_browser=False,
        authorization_prompt_message="Mở link này trong trình duyệt: {url}",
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
