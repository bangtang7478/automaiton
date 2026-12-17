"""Tìm và tải ảnh/video phạm vi công cộng, không cần ghi nguồn lên hình.

- NASA images-api (ảnh + video): chính phủ Mỹ, phạm vi công cộng.
- Wikimedia Commons: CHỈ giấy phép PD/CC0 (không CC-BY, không CC-BY-SA).
Nguồn gốc (tác giả, giấy phép, url) lưu NỘI BỘ vào du_lieu/<ma>/nguon_noi_bo/, tuyệt đối không vẽ lên hình.
"""
from __future__ import annotations

import json
import logging
import re
import time
from pathlib import Path

import requests

from . import cau_hinh as _ch

log = logging.getLogger("kenh_chung.nguon_media")

NASA_API = "https://images-api.nasa.gov"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
CANH_DAI_TOI_THIEU = 800
KICH_THUOC_VIDEO_TOI_DA = 250 * 1024 * 1024
KICH_THUOC_ANH_TOI_DA = 30 * 1024 * 1024
_HOP_LE_PD = re.compile(r"^(public domain|pd[\s-]|pd$|cc0|cc[\s-]zero|no restrictions)", re.I)


def user_agent(cfg: dict | None = None) -> str:
    email = (cfg or {}).get("chung", {}).get("email_lien_he", "lien-he@example.com")
    return f"KenhChungBot/1.0 (https://github.com/bangtang7478/automaiton; {email}) python-requests"


def http_get(url: str, cfg: dict | None = None, *, params: dict | None = None, stream: bool = False,
             timeout: float = 60, so_lan: int = 5, method: str = "GET") -> requests.Response:
    """GET có User-Agent chứa email; tôn trọng 429/503 + Retry-After (chờ rồi thử lại)."""
    headers = {"User-Agent": user_agent(cfg)}
    for lan in range(1, so_lan + 1):
        r = requests.request(method, url, params=params, headers=headers, stream=stream, timeout=timeout,
                             allow_redirects=True)
        if r.status_code in (429, 503) and lan < so_lan:
            cho = r.headers.get("Retry-After", "")
            giay = int(cho) if cho.isdigit() else 2 ** lan
            giay = min(max(giay, 1), 120)
            log.warning("%s trả %s, chờ %ds rồi thử lại (%d/%d)", url, r.status_code, giay, lan, so_lan)
            time.sleep(giay)
            continue
        r.raise_for_status()
        return r
    raise RuntimeError(f"Không tải được {url}")


# ---------------------------------------------------------------- NASA
def _manh_nasa(href: str) -> str | None:
    m = re.search(r"~(orig|large|medium|small|mobile|thumb)\.", href)
    return m.group(1) if m else None


def tim_nasa(tu_khoa: str, loai: str = "image", so_luong: int = 10, cfg: dict | None = None) -> list[dict]:
    """Tìm trên NASA images-api. `loai`: "image" | "video". Mỗi kết quả:
    {nguon, id, tieu_de, mo_ta, ngay, trung_tam, loai, url_tai, rong, cao, trang, giay_phep}
    (url_tai chỉ có sau `chon_ban_nasa` / `tai`; rong/cao thường chưa biết)."""
    r = http_get(f"{NASA_API}/search", cfg, params={"q": tu_khoa, "media_type": loai, "page_size": max(so_luong, 10)})
    kq = []
    for it in r.json().get("collection", {}).get("items", [])[:so_luong]:
        d = (it.get("data") or [{}])[0]
        nid = d.get("nasa_id")
        if not nid:
            continue
        kq.append({"nguon": "nasa", "id": nid, "tieu_de": d.get("title", ""), "mo_ta": (d.get("description") or "")[:500],
                   "ngay": d.get("date_created", ""), "trung_tam": d.get("center", ""), "loai": loai,
                   "url_tai": None, "rong": None, "cao": None,
                   "trang": f"https://images.nasa.gov/details/{nid}", "giay_phep": "NASA - phạm vi công cộng (US Gov)",
                   "xem_truoc": ((it.get("links") or [{}])[0]).get("href")})
    return kq


def chon_ban_nasa(kq: dict, cfg: dict | None = None) -> str | None:
    """Gọi /asset/<id> rồi chọn bản tải tốt nhất: ảnh orig>large>medium (jpg/png), video large>orig>medium (mp4);
    bỏ qua bản quá nặng (HEAD Content-Length). Gán kq["url_tai"] và trả về url."""
    r = http_get(f"{NASA_API}/asset/{kq['id']}", cfg)
    hrefs = [i.get("href", "") for i in r.json().get("collection", {}).get("items", [])]
    hrefs = [h.replace("http://", "https://") for h in hrefs]
    if kq["loai"] == "video":
        uu_tien, duoi, toi_da = ("large", "orig", "medium", "small"), (".mp4",), KICH_THUOC_VIDEO_TOI_DA
    else:
        uu_tien, duoi, toi_da = ("orig", "large", "medium"), (".jpg", ".jpeg", ".png"), KICH_THUOC_ANH_TOI_DA
    for manh in uu_tien:
        for h in hrefs:
            if _manh_nasa(h) == manh and h.lower().split("?")[0].endswith(duoi):
                try:
                    n = int(http_get(h, cfg, method="HEAD").headers.get("Content-Length", "0"))
                except (requests.RequestException, RuntimeError, ValueError):
                    n = 0
                if n and n > toi_da:
                    continue
                kq["url_tai"] = h
                return h
    return None


# ---------------------------------------------------------------- Wikimedia Commons
def giay_phep_cong_cong(meta: dict) -> bool:
    """True nếu extmetadata của Commons là PD/CC0 và không có hạn chế (nhân thân, nhãn hiệu...)."""
    def v(k):
        return str((meta.get(k) or {}).get("value", "")).strip()
    ten = v("LicenseShortName") or v("License")
    if v("Restrictions"):
        return False
    if _HOP_LE_PD.match(ten):
        return True
    return v("Copyrighted").lower() == "false" and not re.search(r"cc[\s-]by|gfdl|attribution|share", ten, re.I) \
        and bool(ten)


def _hoi_commons(cfg: dict | None, params: dict, so_lan: int = 4) -> dict:
    """Trang kết quả của API Commons. Máy chủ tìm kiếm quá tải vẫn trả mã 200 kèm "error": chờ rồi hỏi lại."""
    for lan in range(1, so_lan + 1):
        d = http_get(COMMONS_API, cfg, params=params).json()
        if "error" not in d:
            return (d.get("query") or {}).get("pages") or {}
        if lan < so_lan:
            time.sleep(6 * lan)
    raise RuntimeError(f"Commons báo lỗi: {d['error'].get('code')}")


def _ban_thu_nho(url: str, rong: int) -> str:
    """Wikimedia siết tải ảnh gốc nhưng thoáng với các cỡ thu nhỏ chuẩn: ảnh rộng hơn 1280px thì xin bản 1280px."""
    url = url.split("?")[0]
    if rong <= 1280 or "/commons/" not in url:
        return url
    return url.replace("/commons/", "/commons/thumb/", 1) + "/1280px-" + url.rsplit("/", 1)[1]


def tim_wikimedia(tu_khoa: str, so_luong: int = 10, cfg: dict | None = None, rong_thumb: int = 1920) -> list[dict]:
    """Tìm ảnh trên Wikimedia Commons, chỉ giữ giấy phép PD/CC0."""
    trang = _hoi_commons(cfg, {
        "action": "query", "format": "json", "generator": "search", "gsrsearch": f"{tu_khoa} filetype:bitmap haslicense:unrestricted",
        "gsrnamespace": 6, "gsrlimit": min(50, max(so_luong * 3, 10)), "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata", "iiurlwidth": rong_thumb})
    kq = []
    for p in sorted(trang.values(), key=lambda x: x.get("index", 0)):
        ii = (p.get("imageinfo") or [{}])[0]
        meta = ii.get("extmetadata") or {}
        if not giay_phep_cong_cong(meta) or ii.get("mime") not in ("image/jpeg", "image/png"):
            continue
        w, h = ii.get("width", 0), ii.get("height", 0)
        kq.append({"nguon": "wikimedia", "id": p.get("title", ""), "tieu_de": p.get("title", "").removeprefix("File:"),
                   "mo_ta": re.sub(r"<[^>]+>", "", str((meta.get("ImageDescription") or {}).get("value", "")))[:500],
                   "tac_gia": re.sub(r"<[^>]+>", "", str((meta.get("Artist") or {}).get("value", ""))),
                   "loai": "image", "url_tai": ii.get("thumburl") if w > rong_thumb else _ban_thu_nho(ii.get("url") or "", w),
                   "url_goc": ii.get("url"), "rong": w, "cao": h, "trang": ii.get("descriptionurl", ""),
                   "giay_phep": str((meta.get("LicenseShortName") or {}).get("value", ""))})
        if len(kq) >= so_luong:
            break
    return kq


# ---------------------------------------------------------------- bảo tàng mở (CC0)
MET_API = "https://collectionapi.metmuseum.org/public/collection"
CLEVELAND_API = "https://openaccess-api.clevelandart.org/api/artworks/"


def tim_met(tu_khoa: str, so_luong: int = 6, cfg: dict | None = None) -> list[dict]:
    """Hiện vật phạm vi công cộng (CC0) của The Metropolitan Museum of Art; mỗi kết quả tốn thêm một lượt gọi."""
    ma = http_get(f"{MET_API}/v1.1/search", cfg, params={"hasImages": "true", "isPublicDomain": "true", "q": tu_khoa, "limit": so_luong}).json()
    kq = []
    for i in (ma.get("objectIDs") or [])[:so_luong]:
        d = http_get(f"{MET_API}/v1/objects/{i}", cfg).json()
        if not (d.get("isPublicDomain") and d.get("primaryImage")):
            continue
        the = ", ".join(str(t.get("term", "")) for t in d.get("tags") or [])
        kq.append({"nguon": "met", "id": str(i), "tieu_de": d.get("title", ""),
                   "mo_ta": " ".join(str(d.get(x) or "") for x in ("objectName", "culture", "period", "dynasty", "reign", "country")) + " " + the,
                   "tac_gia": d.get("artistDisplayName", ""), "ngay": d.get("objectDate", ""), "loai": "image", "url_tai": d["primaryImage"],
                   "rong": None, "cao": None, "trang": d.get("objectURL", ""), "giay_phep": "CC0 (The Met Open Access)"})
    return kq


def tim_cleveland(tu_khoa: str, so_luong: int = 6, cfg: dict | None = None) -> list[dict]:
    """Hiện vật CC0 của Cleveland Museum of Art."""
    d = http_get(CLEVELAND_API, cfg, params={"q": tu_khoa, "cc0": 1, "has_image": 1, "limit": so_luong,
                                             "fields": "id,title,images,type,culture,creation_date,share_license_status,tombstone,url"}).json()
    kq = []
    for x in d.get("data") or []:
        im = (x.get("images") or {}).get("print") or (x.get("images") or {}).get("web") or {}
        if x.get("share_license_status") != "CC0" or not im.get("url"):
            continue
        kq.append({"nguon": "cleveland", "id": str(x["id"]), "tieu_de": x.get("title", ""),
                   "mo_ta": f"{x.get('type', '')} {' '.join(x.get('culture') or [])}", "ngay": x.get("creation_date", ""), "tac_gia": "",
                   "loai": "image", "url_tai": im["url"], "rong": int(im.get("width") or 0) or None, "cao": int(im.get("height") or 0) or None,
                   "trang": x.get("url", ""), "giay_phep": "CC0 (Cleveland Museum of Art)"})
    return kq


# ---------------------------------------------------------------- lọc, tải, lưu nguồn nội bộ
def loc_anh_nho(ds: list[dict], toi_thieu: int = CANH_DAI_TOI_THIEU) -> list[dict]:
    """Bỏ ảnh có cạnh dài < toi_thieu khi còn lựa chọn khác (ảnh chưa biết cỡ được giữ).
    Nếu tất cả đều nhỏ thì giữ nguyên danh sách."""
    def lon(x):
        r, c = x.get("rong"), x.get("cao")
        return True if not (r and c) else max(r, c) >= toi_thieu
    du = [x for x in ds if lon(x)]
    return du or ds


def thu_muc_nguon_noi_bo(cfg: dict) -> Path:
    p = _ch.duong_du_lieu(cfg) / "nguon_noi_bo"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _ten_file(kq: dict, duoi: str) -> str:
    an_toan = re.sub(r"[^A-Za-z0-9._-]+", "_", kq["id"].removeprefix("File:"))[:80].strip("_")
    return f"{kq['nguon']}_{an_toan}{'' if an_toan.lower().endswith(duoi) else duoi}"


def tai(kq: dict, thu_muc: str | Path, cfg: dict | None = None, so_lan: int = 5) -> Path | None:
    """Tải 1 kết quả về `thu_muc`, ghi nguồn vào du_lieu/<ma>/nguon_noi_bo/<tên>.json. Trả về đường dẫn,
    hoặc None nếu ảnh quá nhỏ (< 800px cạnh dài). Cần cfg để ghi nguồn nội bộ."""
    if kq["nguon"] == "nasa" and not kq.get("url_tai"):
        if not chon_ban_nasa(kq, cfg):
            return None
    url = kq.get("url_tai")
    if not url:
        return None
    duoi = Path(url.split("?")[0]).suffix.lower() or (".mp4" if kq["loai"] == "video" else ".jpg")
    thu_muc = Path(thu_muc)
    thu_muc.mkdir(parents=True, exist_ok=True)
    dich = thu_muc / _ten_file(kq, duoi)
    if not dich.exists():
        tam = dich.with_suffix(dich.suffix + ".part")
        with http_get(url, cfg, stream=True, timeout=120, so_lan=so_lan) as r, open(tam, "wb") as f:
            for c in r.iter_content(1 << 20):
                f.write(c)
        tam.replace(dich)
    if kq["loai"] == "image":
        from PIL import Image
        try:
            with Image.open(dich) as im:
                kq["rong"], kq["cao"] = im.size
        except Exception:  # noqa: BLE001
            dich.unlink(missing_ok=True)
            return None
        if max(kq["rong"], kq["cao"]) < CANH_DAI_TOI_THIEU:
            dich.unlink(missing_ok=True)
            return None
    if cfg:
        ghi_nguon_noi_bo(cfg, dich, kq)
    return dich


def ghi_nguon_noi_bo(cfg: dict, file_da_tai: Path, kq: dict) -> Path:
    """Lưu thông tin nguồn (không bao giờ vẽ lên hình)."""
    p = thu_muc_nguon_noi_bo(cfg) / (file_da_tai.name + ".json")
    d = {k: v for k, v in kq.items() if k != "xem_truoc"}
    d["file"] = str(file_da_tai)
    d["tai_luc"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return p


def tim_va_tai(cfg: dict, tu_khoa: str, thu_muc: str | Path, so_luong: int = 3, loai: str = "image",
               nguon: tuple[str, ...] = ("nasa", "wikimedia")) -> list[Path]:
    """Tìm theo từ khoá ở các nguồn rồi tải tối đa `so_luong` file (ưu tiên ảnh lớn). Lỗi một nguồn thì bỏ qua nguồn đó."""
    ds: list[dict] = []
    for n in nguon:
        try:
            if n == "nasa":
                ds += tim_nasa(tu_khoa, loai, so_luong * 2, cfg)
            elif n == "wikimedia" and loai == "image":
                ds += tim_wikimedia(tu_khoa, so_luong * 2, cfg)
        except (requests.RequestException, RuntimeError, ValueError) as e:
            log.warning("Nguồn %s lỗi cho '%s': %s", n, tu_khoa, e)
    ds = loc_anh_nho(ds) if loai == "image" else ds
    ra: list[Path] = []
    for kq in ds:
        if len(ra) >= so_luong:
            break
        try:
            f = tai(kq, thu_muc, cfg)
        except (requests.RequestException, RuntimeError, OSError) as e:
            log.warning("Không tải được %s: %s", kq.get("id"), e)
            continue
        if f:
            ra.append(f)
    return ra
