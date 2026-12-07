"""Kho ảnh phong cảnh thật: lấy từ kho cục bộ, thiếu thì tải thêm (Wikimedia Commons, Pexels)."""
from __future__ import annotations

import hashlib
import io
import json
import logging
import random
import re
import shutil
import time
import unicodedata
from datetime import datetime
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
TI_LE_TOI_THIEU = 1.45   # w/h tối thiểu của ảnh gốc (gần 16:9) để cắt khung ít mất cảnh

# Thể loại (category) Wikimedia báo ảnh có người / công trình / vật thể: loại (khớp nguyên từ, số nhiều tự khớp)
LOAI_CATEGORY_MAC_DINH = [
    "people", "person", "men", "women", "child", "children", "portrait", "face", "ethnic", "hmong", "dao",
    "tourist", "vendor", "farmer", "worker", "fisherman", "fishermen", "market", "night market", "street", "road",
    "vehicle", "motorcycle", "car", "bus", "train", "building", "house", "hotel", "restaurant", "temple",
    "pagoda", "church", "interior", "food", "cuisine", "animal", "bird", "insect", "mammal", "reptile",
    "plant", "flower", "map", "drawing", "painting", "sign", "text", "festival", "event", "cityscape",
    "skyscraper", "bridge", "construction", "aerial photographs of cities", "tour", "tourism", "archives",
    "visitor", "boat trip", "rowing", "sampan", "floating village", "fishing village", "harbour", "harbor",
    "port", "pier", "wharf", "city", "town", "urban", "ward", "beach resort", "swimming", "kayak", "kayaking",
    "canoe", "truck", "jeep", "fence", "village",
]
# Từ thiên nhiên: ảnh nhóm ưu tiên (Việt Nam) phải có ít nhất một từ này ở tên file hoặc category
TU_THIEN_NHIEN = [
    "landscape", "mountain", "hill", "valley", "terrace", "rice field", "paddy", "bay", "sea", "seascape", "beach",
    "coast", "island", "lake", "river", "stream", "waterfall", "falls", "forest", "jungle", "cloud", "sunset",
    "sunrise", "dawn", "dusk", "mist", "misty", "fog", "foggy", "karst", "cliff", "pass", "countryside", "nature",
    "field", "meadow", "peak", "lagoon",
    "núi", "đèo", "ruộng", "vịnh", "biển", "hồ", "sông", "thác", "rừng", "nui", "deo", "ruong", "thac", "rung",
]
_CHU = r"[^\W\d_]"   # một chữ cái Unicode (kể cả chữ Việt có dấu)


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


# ---------- metadata nguồn ảnh (nguon.json) & bộ lọc ----------

def _doc_nguon(kho: Path) -> dict:
    try:
        d = json.loads((kho / "nguon.json").read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _ghi_nguon(kho: Path, nguon: dict) -> None:
    f = kho / "nguon.json"
    tam = f.with_suffix(".tmp")
    tam.write_text(json.dumps(nguon, ensure_ascii=False, indent=0), encoding="utf-8")
    tam.replace(f)


def _re_tu(tu: list[str], unicode_: bool = False) -> re.Pattern | None:
    """Regex khớp nguyên từ (không khớp chuỗi con), cho phép đuôi 's'."""
    tu = [re.escape(t.strip()) for t in tu if t.strip()]
    if not tu:
        return None
    if unicode_:
        return re.compile(rf"(?<!{_CHU})(?:" + "|".join(tu) + rf")s?(?!{_CHU})", re.I)
    return re.compile(r"(?<![a-z])(?:" + "|".join(tu) + r")s?(?![a-z])", re.I)


def _nfc(x: str) -> str:
    return unicodedata.normalize("NFC", x or "")


class BoLoc:
    """Bộ lọc ảnh: loại theo tên/category, nhóm ưu tiên phải có từ thiên nhiên."""

    def __init__(self, cfg: dict):
        a = cfg.get("anh", {})
        self.loai_ten = _re_tu(list(a.get("loai_tu_khoa", [])))
        cat_tu = list(a.get("loai_category", LOAI_CATEGORY_MAC_DINH)) + list(a.get("loai_category_them", []))
        self.loai_cat = _re_tu(cat_tu)
        self.loai_cat_ten = _re_tu([t for t in cat_tu if t.strip().lower() != "dao"])  # "Dao" chỉ xét ở category
        self.thien_nhien = _re_tu(list(a.get("tu_thien_nhien", TU_THIEN_NHIEN)), unicode_=True)

    def qua(self, ten: str, cats: list[str], uu_tien: bool) -> bool:
        ten = _nfc(ten)
        cats = [_nfc(c) for c in cats]
        goc = re.sub(r"^File:", "", ten, flags=re.I)
        if TEN_LOAI.search(ten) or TEN_KHOA_HOC.search(ten):
            return False
        if self.loai_ten and (self.loai_ten.search(ten) or any(self.loai_ten.search(c) for c in cats)):
            return False
        if (self.loai_cat_ten and self.loai_cat_ten.search(goc)) or (self.loai_cat and any(self.loai_cat.search(c) for c in cats)):
            return False
        if uu_tien and self.thien_nhien:
            if not (self.thien_nhien.search(goc) or any(self.thien_nhien.search(c) for c in cats)):
                return False
        return True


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


_lan_goi_cuoi = 0.0


def _goi_api(s: requests.Session, params: dict, cat: str) -> dict | None:
    """Gọi Wikimedia API; bị giới hạn tốc độ (429/503) thì chờ theo Retry-After rồi thử lại."""
    global _lan_goi_cuoi
    for lan in range(5):
        try:
            cho_them = 1.0 - (time.monotonic() - _lan_goi_cuoi)
            if cho_them > 0:
                time.sleep(cho_them)   # nghỉ >= 1 giây giữa hai request
            _lan_goi_cuoi = time.monotonic()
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
    """Sinh (url_tải, tiêu đề, meta) các ảnh Wikimedia đạt lọc, xáo trộn category.
    meta = {"cats": [...], "uu_tien": bool, "ti_le": float}."""
    a = cfg.get("anh", {})
    # ưu tiên phong cảnh thiên nhiên Việt Nam trước, hết mới sang bộ phong cảnh chung
    uu_tien = list(a.get("wikimedia_uu_tien", []))
    chung = list(a.get("wikimedia_categories", []))
    random.shuffle(uu_tien)
    random.shuffle(chung)
    loc = BoLoc(cfg)
    rong = int(a.get("wikimedia_rong_thumb", 2400))
    ti_le_min = float(a.get("ti_le_toi_thieu", TI_LE_TOI_THIEU))

    def mot_cat(cat: str, la_uu_tien: bool):
        params = {
            "action": "query", "format": "json", "generator": "categorymembers",
            "gcmtitle": f"Category:{cat}", "gcmtype": "file", "gcmlimit": 50,
            "prop": "imageinfo|categories", "iiprop": "url|size|mime", "iiurlwidth": rong,
            "clshow": "!hidden", "cllimit": "max",
        }
        tiep: dict = {}
        for _ in range(6):  # tối đa 6 lô (50 file) mỗi category mỗi lượt
            gop: dict = {}  # gộp các trang trả về khi categories còn phân trang (clcontinue)
            while True:
                j = _goi_api(s, {**params, **tiep}, cat)
                if j is None:
                    return
                for k, p in ((j.get("query") or {}).get("pages") or {}).items():
                    g = gop.setdefault(p.get("pageid", k), {"title": p.get("title", ""), "imageinfo": None, "cats": []})
                    if p.get("imageinfo"):
                        g["imageinfo"] = p["imageinfo"]
                    g["cats"] += [c.get("title", "") for c in p.get("categories", [])]
                tiep = j.get("continue") or {}
                if not any(k not in ("continue", "gcmcontinue") for k in tiep):
                    break  # hết phần prop của lô này
            trang = list(gop.values())
            random.shuffle(trang)
            for p in trang:
                ten = p["title"]
                ii = (p["imageinfo"] or [{}])[0]
                w, h = ii.get("width", 0), ii.get("height", 0)
                cats = [re.sub(r"^Category:", "", c) for c in p["cats"]]
                if ii.get("mime") != "image/jpeg" or not h or w < 1920 or w / h < ti_le_min:
                    continue
                if not loc.qua(ten, cats, la_uu_tien):
                    continue
                url = ii.get("thumburl") or ii.get("url")
                if url:
                    yield url, ten, {"cats": cats, "uu_tien": la_uu_tien, "ti_le": round(w / h, 3)}
            if "gcmcontinue" not in tiep:
                return

    def xen_ke(nhom: list[str], la_uu_tien: bool):
        # xen kẽ các bộ ảnh (mỗi lượt lấy tối đa 2 ảnh/bộ) để video có nhiều địa danh khác nhau
        dang_chay = [mot_cat(c, la_uu_tien) for c in nhom]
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

    # trộn nhóm Việt Nam với nhóm Featured/Quality quốc tế theo ty_le_viet_nam (0.5 = xen kẽ 1:1)
    ty_le = float(a.get("ty_le_viet_nam", 0.5))
    nguon = [(xen_ke(uu_tien, True), ty_le), (xen_ke([c for c in chung if c not in uu_tien], False), 1 - ty_le)]
    nguon = [g for g, _ in nguon if g], [w for g, w in nguon if g]
    gens, trong = list(nguon[0]), list(nguon[1])
    if not gens:
        return
    # xen kẽ xác định theo tỉ lệ (không ngẫu nhiên): cộng dồn trọng số
    tich = [0.0] * len(gens)
    while gens:
        for i, w in enumerate(trong):
            tich[i] += w
        i = max(range(len(gens)), key=lambda k: tich[k])
        tich[i] -= 1.0
        try:
            yield next(gens[i])
        except StopIteration:
            del gens[i], trong[i], tich[i]


def _ung_vien_pexels(cfg: dict, s: requests.Session):
    a = cfg.get("anh", {})
    key = a.get("pexels_api_key", "")
    if not key:
        return
    tu_khoa = list(a.get("pexels_tu_khoa", []))
    loc = BoLoc(cfg)
    ti_le_min = float(a.get("ti_le_toi_thieu", TI_LE_TOI_THIEU))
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
            if not h or w < 1920 or w / h < ti_le_min:
                continue
            ten = f"pexels-{ph.get('id')}"
            mo_ta = ph.get("alt") or ""
            if not loc.qua(f"{ten} {mo_ta}", [], False):
                continue
            goc = (ph.get("src") or {}).get("original")
            if goc:
                yield f"{goc}?auto=compress&cs=tinysrgb&w=2400", ten, {"cats": [mo_ta] if mo_ta else [], "uu_tien": False, "ti_le": round(w / h, 3)}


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
            for url, ten, meta in nguon(cfg, s):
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
                try:
                    ng = _doc_nguon(kho)
                    ng[dich.name] = {"ten": ten, **meta, "ngay": datetime.now().isoformat(timespec="seconds")}
                    _ghi_nguon(kho, ng)
                except OSError as e:
                    logger.warning("Không ghi được nguon.json: %s", e)
                duoc += 1
                logger.info("Đã tải ảnh %d/%d: %s", duoc, can, ten[:60])
                time.sleep(1.0)  # lịch sự với máy chủ
        except Exception as e:
            logger.warning("Nguồn ảnh %s lỗi: %s", nguon.__name__, e)
    return duoc


# ---------- làm mới kho cũ ----------

def _thu_muc_kho_cu(kho: Path) -> Path:
    return kho.parent / "kho_anh_cu"


def lam_moi_kho(cfg: dict) -> int:
    """Chuyển ảnh không có metadata (tải bằng code cũ) hoặc không còn qua bộ lọc mới sang
    du_lieu/kho_anh_cu/ (không xóa). Gỡ khỏi dung.json / nguon.json. Trả về số ảnh đã chuyển."""
    kho = _thu_muc_kho(cfg)
    nguon = _doc_nguon(kho)
    loc = BoLoc(cfg)
    ti_le_min = float(cfg.get("anh", {}).get("ti_le_toi_thieu", TI_LE_TOI_THIEU))
    cu = _thu_muc_kho_cu(kho)
    chuyen: list[Path] = []
    for p in _liet_ke_kho(kho):
        m = nguon.get(p.name)
        if not isinstance(m, dict):
            chuyen.append(p)
        elif not loc.qua(m.get("ten", ""), list(m.get("cats", [])), bool(m.get("uu_tien", False))) \
                or (m.get("ti_le") and float(m["ti_le"]) < ti_le_min):
            chuyen.append(p)
    if not chuyen:
        return 0
    cu.mkdir(parents=True, exist_ok=True)
    dem = _doc_dem(kho)
    for p in chuyen:
        dich = cu / p.name
        if dich.exists():
            dich = cu / f"{p.stem}_{int(time.time())}{p.suffix}"
        shutil.move(str(p), str(dich))
        dem.pop(p.name, None)
        nguon.pop(p.name, None)
    _ghi_dem(kho, dem)
    _ghi_nguon(kho, nguon)
    logger.info("Làm mới kho ảnh: chuyển %d ảnh sang %s", len(chuyen), cu)
    return len(chuyen)


# ---------- giao diện chính ----------

def lay_anh(cfg: dict, so_luong: int) -> list[Path]:
    """Trả về `so_luong` ảnh (ưu tiên ít dùng nhất, xáo trộn). Thiếu thì tải thêm."""
    kho = _thu_muc_kho(cfg)
    co = _liet_ke_kho(kho)
    a = cfg.get("anh", {})
    if a.get("tu_lam_moi_kho", True) and co:
        nguon = _doc_nguon(kho)
        if any(p.name not in nguon for p in co):   # có ảnh tải bằng code cũ: dọn một lần
            try:
                lam_moi_kho(cfg)
            except Exception as e:
                logger.warning("Làm mới kho ảnh lỗi: %s", e)
            co = _liet_ke_kho(kho)
    moi_lan = int(a.get("tai_them_moi_lan", 20)) if len(co) < int(a.get("kho_toi_da", 600)) else 0
    can = max(so_luong - len(co), moi_lan)
    if can > 0:
        logger.info("Kho có %d ảnh, cần %d: tải thêm tối đa %d ảnh mới", len(co), so_luong, can)
        try:
            tai_them(cfg, can)
        except Exception as e:  # lỗi mạng: vẫn dùng kho hiện có
            logger.warning("Tải thêm ảnh thất bại: %s", e)
        co = _liet_ke_kho(kho)
    toi_thieu = min(so_luong, int(a.get("so_anh_moi_video", so_luong)))
    if len(co) < toi_thieu:
        thu_cu = _thu_muc_kho_cu(kho)
        cu = _liet_ke_kho(thu_cu) if thu_cu.exists() else []
        if cu:
            them = cu[:so_luong - len(co)]
            logger.warning("CẢNH BÁO: kho ảnh mới chỉ có %d ảnh (< %d) và không tải thêm được; "
                           "tạm dùng %d ảnh từ %s (có thể không phải phong cảnh thuần)", len(co), toi_thieu, len(them), thu_cu)
            co = co + them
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
