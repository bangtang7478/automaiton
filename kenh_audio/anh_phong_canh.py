"""Kho ảnh phong cảnh thật: lấy từ kho cục bộ, thiếu thì tải thêm (Wikimedia Commons, Pexels)."""
from __future__ import annotations

import hashlib
import io
import json
import logging
import random
import re
import time
from pathlib import Path

import requests
from PIL import Image, ImageOps

from .cau_hinh import duong_dan

logger = logging.getLogger(__name__)

WIKI_API = "https://commons.wikimedia.org/w/api.php"
PEXELS_API = "https://api.pexels.com/v1/search"
TEN_LOAI = re.compile(r"map|diagram|svg|logo|chart|flag|coat[_ ]of[_ ]arms|locator|plan", re.I)
# tên khoa học kiểu "(Naja kaouthia)" => ảnh động vật/thực vật, không phải phong cảnh
TEN_KHOA_HOC = re.compile(r"\([A-Z][a-z]+ [a-z]+")
KICH_THUOC = (1920, 1080)


# ---------- kho & bộ đếm ----------

def _thu_muc_kho(cfg: dict) -> Path:
    d = duong_dan(cfg, Path(cfg.get("chung", {}).get("thu_muc_du_lieu", "du_lieu")) / "kho_anh")
    d.mkdir(parents=True, exist_ok=True)
    return d


def _liet_ke_kho(kho: Path) -> list[Path]:
    return sorted(p for p in kho.glob("*.jpg") if p.is_file())


def _doc_dem(kho: Path) -> dict:
    f = kho / "dung.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _ghi_dem(kho: Path, dem: dict) -> None:
    f = kho / "dung.json"
    tam = f.with_suffix(".tmp")
    tam.write_text(json.dumps(dem, ensure_ascii=False, indent=0), encoding="utf-8")
    tam.replace(f)


# ---------- chuẩn hóa ----------

def chuan_hoa_anh(nguon: bytes | Path, dich: Path, kich_thuoc: tuple[int, int] = KICH_THUOC) -> Path:
    """Scale kiểu cover + cắt giữa về 1920x1080, lưu JPEG."""
    dich.parent.mkdir(parents=True, exist_ok=True)
    data = io.BytesIO(nguon) if isinstance(nguon, (bytes, bytearray)) else nguon
    with Image.open(data) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im = ImageOps.fit(im, kich_thuoc, Image.LANCZOS, centering=(0.5, 0.5))
        tam = dich.with_suffix(".part")
        im.save(tam, format="JPEG", quality=90, optimize=True)
    tam.replace(dich)
    return dich


def _ten_anh(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8")).hexdigest()


# ---------- tải ----------

def _phien(cfg: dict) -> requests.Session:
    email = cfg.get("chung", {}).get("email_lien_he", "")
    s = requests.Session()
    s.headers["User-Agent"] = f"KenhAudioTruyen/1.0 ({email}) python-requests"
    return s


def _tai_bytes(s: requests.Session, url: str, headers: dict | None = None, thu: int = 3) -> bytes | None:
    for lan in range(thu):
        try:
            r = s.get(url, headers=headers, timeout=60)
            if r.status_code == 200:
                return r.content
            if r.status_code in (429, 500, 502, 503, 504):
                cho = int(r.headers.get("Retry-After", 0) or 0) or 5 * (lan + 1)
                logger.warning("Tải ảnh %s: HTTP %s, chờ %d s", url[:80], r.status_code, cho)
                time.sleep(min(cho, 60))
                continue
            logger.warning("Tải ảnh %s: HTTP %s", url[:80], r.status_code)
            return None
        except requests.RequestException as e:
            logger.warning("Tải ảnh lỗi mạng (%s)", e)
            time.sleep(3 * (lan + 1))
    return None


def _goi_api(s: requests.Session, params: dict, cat: str) -> dict | None:
    """Gọi Wikimedia API; bị giới hạn tốc độ (429/503) thì chờ theo Retry-After rồi thử lại."""
    for lan in range(5):
        try:
            r = s.get(WIKI_API, params=params, timeout=40)
            if r.status_code in (429, 503):
                cho = min(120, int(r.headers.get("Retry-After", 0) or 0) or 15 * (2 ** lan))
                logger.info("Wikimedia bảo chờ (%d), nghỉ %d giây rồi thử lại", r.status_code, cho)
                time.sleep(cho)
                continue
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError) as e:
            logger.warning("Wikimedia API lỗi (%s) ở '%s'", e, cat)
            time.sleep(5)
    logger.warning("Bỏ qua '%s' sau 5 lần thử", cat)
    return None


def _ung_vien_wikimedia(cfg: dict, s: requests.Session):
    """Sinh (url_tải, tiêu đề) các ảnh Wikimedia đạt lọc, xáo trộn category."""
    a = cfg.get("anh", {})
    # ưu tiên phong cảnh Việt Nam / châu Á trước, hết mới sang bộ phong cảnh chung
    uu_tien = list(a.get("wikimedia_uu_tien", []))
    chung = list(a.get("wikimedia_categories", []))
    random.shuffle(uu_tien)
    random.shuffle(chung)
    loai_them = a.get("loai_tu_khoa", [])
    # so theo nguyên từ (không khớp chuỗi con) để "cat" không loại nhầm "Cat Ba", "Cát Tiên"
    tu = [re.escape(t.strip()) for t in loai_them if t.strip()]
    loai_re = re.compile(r"(?<![a-z])(?:" + "|".join(tu) + r")s?(?![a-z])", re.I) if tu else None
    rong = int(a.get("wikimedia_rong_thumb", 2400))

    def mot_cat(cat: str):
        params = {
            "action": "query", "format": "json", "generator": "categorymembers",
            "gcmtitle": f"Category:{cat}", "gcmtype": "file", "gcmlimit": 50,
            "prop": "imageinfo", "iiprop": "url|size|mime", "iiurlwidth": rong,
        }
        tiep: dict = {}
        for _ in range(6):  # tối đa 6 trang mỗi category mỗi lượt
            j = _goi_api(s, {**params, **tiep}, cat)
            if j is None:
                return
            trang = list((j.get("query") or {}).get("pages", {}).values())
            random.shuffle(trang)
            for p in trang:
                ten = p.get("title", "")
                ii = (p.get("imageinfo") or [{}])[0]
                w, h = ii.get("width", 0), ii.get("height", 0)
                if (ii.get("mime") != "image/jpeg" or not h or w < 1920 or w / h < 1.3
                        or TEN_LOAI.search(ten) or TEN_KHOA_HOC.search(ten) or (loai_re and loai_re.search(ten))):
                    continue
                url = ii.get("thumburl") or ii.get("url")
                if url:
                    yield url, ten
            if "continue" not in j:
                return
            tiep = j["continue"]
            time.sleep(0.5)

    # xen kẽ các bộ ảnh (mỗi lượt lấy tối đa 2 ảnh/bộ) để video có nhiều địa danh khác nhau;
    # nhóm ưu tiên (Việt Nam) dùng hết trước rồi mới tới nhóm chung
    for nhom in (uu_tien, [c for c in chung if c not in uu_tien]):
        dang_chay = [mot_cat(c) for c in nhom]
        while dang_chay:
            con = []
            for g in dang_chay:
                lay = 0
                for muc in g:
                    yield muc
                    lay += 1
                    if lay >= 2:
                        con.append(g)
                        break
            dang_chay = con


def _ung_vien_pexels(cfg: dict, s: requests.Session):
    a = cfg.get("anh", {})
    key = a.get("pexels_api_key", "")
    if not key:
        return
    tu_khoa = list(a.get("pexels_tu_khoa", []))
    random.shuffle(tu_khoa)
    for tk in tu_khoa:
        trang = random.randint(1, 5)
        try:
            r = s.get(PEXELS_API, headers={"Authorization": key}, timeout=40,
                      params={"query": tk, "orientation": "landscape", "per_page": 40, "page": trang})
            r.raise_for_status()
            ds = r.json().get("photos", [])
        except (requests.RequestException, ValueError) as e:
            logger.warning("Pexels lỗi (%s) ở '%s'", e, tk)
            continue
        random.shuffle(ds)
        for ph in ds:
            w, h = ph.get("width", 0), ph.get("height", 0)
            if not h or w < 1920 or w / h < 1.3:
                continue
            goc = (ph.get("src") or {}).get("original")
            if goc:
                yield f"{goc}?auto=compress&cs=tinysrgb&w=2400", f"pexels-{ph.get('id')}"


def tai_them(cfg: dict, can: int) -> int:
    """Tải thêm tối đa `can` ảnh vào kho. Trả về số ảnh tải được."""
    kho = _thu_muc_kho(cfg)
    toi_da = int(cfg.get("anh", {}).get("kho_toi_da", 600))
    can = min(can, toi_da - len(_liet_ke_kho(kho)))
    if can <= 0:
        return 0
    s = _phien(cfg)
    duoc = 0
    for nguon in (_ung_vien_wikimedia, _ung_vien_pexels):
        if duoc >= can:
            break
        try:
            for url, ten in nguon(cfg, s):
                if duoc >= can:
                    break
                dich = kho / f"{_ten_anh(url)}.jpg"
                if dich.exists():
                    continue
                data = _tai_bytes(s, url)
                if not data:
                    continue
                try:
                    chuan_hoa_anh(data, dich)
                except Exception as e:  # ảnh hỏng / không đọc được
                    logger.warning("Bỏ ảnh %s: %s", ten, e)
                    continue
                duoc += 1
                logger.info("Đã tải ảnh %d/%d: %s", duoc, can, ten[:60])
                time.sleep(1.0)  # lịch sự với máy chủ
        except Exception as e:
            logger.warning("Nguồn ảnh %s lỗi: %s", nguon.__name__, e)
    return duoc


# ---------- giao diện chính ----------

def lay_anh(cfg: dict, so_luong: int) -> list[Path]:
    """Trả về `so_luong` ảnh (ưu tiên ít dùng nhất, xáo trộn). Thiếu thì tải thêm."""
    kho = _thu_muc_kho(cfg)
    co = _liet_ke_kho(kho)
    a = cfg.get("anh", {})
    moi_lan = int(a.get("tai_them_moi_lan", 20)) if len(co) < int(a.get("kho_toi_da", 600)) else 0
    can = max(so_luong - len(co), moi_lan)
    if can > 0:
        logger.info("Kho có %d ảnh, cần %d: tải thêm tối đa %d ảnh mới", len(co), so_luong, can)
        try:
            tai_them(cfg, can)
        except Exception as e:  # lỗi mạng: vẫn dùng kho hiện có
            logger.warning("Tải thêm ảnh thất bại: %s", e)
        co = _liet_ke_kho(kho)
    if not co:
        raise RuntimeError("Kho ảnh trống và không tải được ảnh nào (kiểm tra mạng)")

    dem = _doc_dem(kho)
    random.shuffle(co)
    co.sort(key=lambda p: dem.get(p.name, 0))  # sort ổn định: giữ thứ tự xáo trong cùng mức
    chon = co[:so_luong]
    if len(chon) < so_luong:
        logger.warning("Kho chỉ có %d ảnh < %d, lặp lại ảnh", len(chon), so_luong)
        chon = [co[i % len(co)] for i in range(so_luong)]
    random.shuffle(chon)
    for p in chon:
        dem[p.name] = dem.get(p.name, 0) + 1
    _ghi_dem(kho, dem)
    return chon
