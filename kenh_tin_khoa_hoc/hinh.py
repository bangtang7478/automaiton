"""Tìm hình/video cho tin: NASA images-api (video trước) -> ảnh bài NASA (nasa.gov/wp-content) -> ảnh NASA/Commons PD-CC0.
ESA/ESO/MIT... chỉ làm nguồn chữ. Không bao giờ vẽ chữ nguồn lên hình; nguồn lưu du_lieu/<ma>/nguon_noi_bo/.
"""
from __future__ import annotations

import html as html_lib
import logging
import re
import subprocess
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests

from kenh_chung import nguon_media
from kenh_chung.dung_video import la_clip

log = logging.getLogger("kenh_tin_khoa_hoc.hinh")

_DUNG_TU = set("""the a an of in on at to for from with by and or as is are was were be been this that these those its it
into over under new after before about more than has have had will can how why what who when where their they them
nasa noaa usgs says said using use used helps help show shows study first space earth science news latest
advances advance future research project projects technology technologies mission missions image images video""".split())


def _goc(w: str) -> str:
    """Gốc từ thô: bỏ s/es/ing cuối để cyclone ~ cyclones, manufacturing ~ manufacture."""
    for duoi in ("ing", "es", "s"):
        if w.endswith(duoi) and len(w) - len(duoi) >= 4:
            return w[:-len(duoi)]
    return w


_CREDIT_OK = re.compile(r"\b(NASA|JPL|NOAA|USGS|GSFC|Goddard|Caltech|Langley|Ames|Glenn|Marshall|Johnson Space|"
                        r"Kennedy Space|Earth Observatory|ISS|Webb|Hubble|Chandra|Landsat|Suomi|VIIRS|MODIS)\b", re.I)
_DOMAIN_ANH_OK = ("nasa.gov",)  # ảnh bài viết chỉ lấy ở miền NASA (kể cả science./www./jpl.)


def _tu(van: str) -> set[str]:
    return {_goc(w) for w in re.findall(r"[a-z][a-z0-9-]{3,}", van.lower()) if w not in _DUNG_TU}


def tu_khoa_chu_de(tin: dict, kb: dict | None = None) -> dict[str, set[str]]:
    """{"loi": từ của chính tiêu đề tin, "tat_ca": thêm từ của tiêu đề kịch bản và cụm tìm kiếm} (đã lấy gốc từ)."""
    loi = _tu(tin["tieu_de"])
    return {"loi": loi, "tat_ca": loi | _tu(" ".join([(kb or {}).get("title", "")] + list((kb or {}).get("media_queries", []))))}


def dung_chu_de(kq: dict, tu: dict[str, set[str]], toi_thieu: int = 2) -> bool:
    """Đúng chủ đề khi tiêu đề/đầu mô tả kết quả chứa >= `toi_thieu` từ của tin VÀ ít nhất 1 từ nằm trong chính tiêu đề tin."""
    van = f"{kq.get('tieu_de', '')} {(kq.get('mo_ta') or '')[:220]}".lower()  # chỉ đầu mô tả: danh sách dài (vd 'One Year of Storms') dễ khớp nhầm
    co = {w for w in tu["tat_ca"] if re.search(r"\b" + re.escape(w), van)}
    return len(co) >= min(toi_thieu, len(tu["tat_ca"])) and bool(co & tu["loi"])


# ---------------------------------------------------------------- ảnh trong bài NASA
_CUOI_NOI_DUNG = re.compile(r'hds-related|related-article|hds-content-item|<aside|id="comments"')
_LA_ANH = re.compile(r"\.(jpe?g|png)(\?|$)", re.I)


def _vung_noi_dung(html: str) -> str:
    """Phần thân bài (class="entry-content") đến trước khối bài liên quan/thanh bên."""
    i = html.find('class="entry-content"')
    seg = html[i:] if i >= 0 else html
    m = _CUOI_NOI_DUNG.search(seg)
    return seg[:m.start()] if m else seg


def _nasa_cho_phep(u: str) -> bool:
    host = urlparse(u).netloc.lower()
    return any(host.endswith(d) for d in _DOMAIN_ANH_OK) and bool(_LA_ANH.search(u)) and \
        any(k in u for k in ("wp-content/uploads", "content/dam", "dynamicimage"))


def _anh_dung_thang(u: str, ngay: str | None) -> bool:
    m = re.search(r"wp-content/uploads/(\d{4})/(\d{2})/", u)
    if not m or not ngay:
        return True
    try:
        n = int(ngay[:4]) * 12 + int(ngay[5:7])
    except ValueError:
        return True
    return 0 <= n - (int(m.group(1)) * 12 + int(m.group(2))) <= 1


def anh_bai_viet(html: str, url: str, ngay: str | None = None) -> list[str]:
    """URL ảnh trong THÂN bài NASA: link tải ảnh gốc (<a href=...jpg>), <img> trong <figure>; chú thích Credit của bên
    khác NASA (ESA, hãng tư nhân, nhiếp ảnh gia) bị loại; ảnh ở khối "bài liên quan" không lấy. Dự phòng: og:image.
    Chỉ áp dụng cho miền nasa.gov. Có `ngay` (ISO) thì ảnh wp-content phải được tải lên cùng tháng hoặc tháng trước đó
    (ảnh cũ năm trước thường là khối liên kết/ảnh tái dùng, không đúng chủ đề bài)."""
    host = urlparse(url).netloc.lower()
    if not any(host.endswith(d) for d in _DOMAIN_ANH_OK):
        return []
    vung = _vung_noi_dung(html)
    ra = []
    for a in re.finditer(r'(?i)<a\b[^>]*\bhref="([^"]+)"', vung):
        ra.append(html_lib.unescape(a.group(1)))
    for fig in re.finditer(r"(?is)<figure\b.*?</figure>", vung):
        khoi = fig.group(0)
        m = re.search(r"(?i)<img[^>]+>", khoi)
        if not m:
            continue
        cap = re.sub(r"<[^>]+>", " ", khoi)
        if re.search(r"credit", cap, re.I) and not _CREDIT_OK.search(cap):
            continue
        tag = m.group(0)
        src = re.search(r'(?i)\bsrc="([^"]+)"', tag)
        ss = re.search(r'(?i)\bsrcset="([^"]+)"', tag)
        cand = None
        if ss:
            cs = [x.strip().rsplit(" ", 1) for x in ss.group(1).split(",") if x.strip()]
            cs = [(c[0], int(re.sub(r"\D", "", c[1]) or 0)) for c in cs if len(c) == 2]
            if cs:
                cand = max(cs, key=lambda x: x[1])[0]
        cand = cand or (src.group(1) if src else None)
        if cand:
            ra.append(html_lib.unescape(cand))
    # ảnh trong <a> không nằm trong figure có Credit lạ thì vẫn lấy; lọc Credit lạ ở mức figure nên bỏ link của figure đó
    loai = set()
    for fig in re.finditer(r"(?is)<figure\b.*?</figure>", vung):
        cap = re.sub(r"<[^>]+>", " ", fig.group(0))
        if re.search(r"credit", cap, re.I) and not _CREDIT_OK.search(cap):
            loai.update(html_lib.unescape(x) for x in re.findall(r'(?i)(?:href|src)="([^"]+)"', fig.group(0)))
    if not ra:
        for m in re.finditer(r'(?i)<meta[^>]+property="og:image"[^>]+content="([^"]+)"', html):
            ra.append(html_lib.unescape(m.group(1)))
    kq, thay = [], set()
    for u in ra:
        u = urljoin(url, u.strip())
        if u in loai or not _nasa_cho_phep(u) or not _anh_dung_thang(u, ngay):
            continue
        goc = re.sub(r"-\d{2,4}x\d{2,4}(?=\.\w+$)", "", u.split("?")[0])  # bản gốc, không phải thumbnail
        khoa = re.sub(r"_(th|lrg)(?=\.\w+$)", "", goc).rsplit("/", 1)[-1].lower()
        if khoa in thay:
            continue
        thay.add(khoa)
        kq.append(u if "dynamicimage" in u or "content/dam" in u else goc)
    kq.sort(key=lambda u: ("_lrg" not in u, ))  # bản lớn của Earth Observatory trước
    return kq[:8]


def tai_anh_bai(cfg: dict, url_anh: str, thu_muc: Path, url_bai: str) -> Path | None:
    from PIL import Image
    thu_muc.mkdir(parents=True, exist_ok=True)
    ten = re.sub(r"[^A-Za-z0-9._-]+", "_", url_anh.rsplit("/", 1)[-1])[:80]
    dich = thu_muc / f"nasa-bai_{ten}"
    try:
        r = nguon_media.http_get(url_anh, cfg, stream=True, timeout=60)
        with open(dich, "wb") as f:
            for c in r.iter_content(1 << 20):
                f.write(c)
        with Image.open(dich) as im:
            if max(im.size) < nguon_media.CANH_DAI_TOI_THIEU or min(im.size) < 400:
                dich.unlink(missing_ok=True)
                return None
            rong, cao = im.size
    except Exception as e:  # noqa: BLE001
        log.warning("Không tải được ảnh bài %s: %s", url_anh, e)
        dich.unlink(missing_ok=True)
        return None
    nguon_media.ghi_nguon_noi_bo(cfg, dich, {"nguon": "nasa-bai-viet", "id": ten, "loai": "image", "url_tai": url_anh,
                                             "trang": url_bai, "rong": rong, "cao": cao,
                                             "giay_phep": "NASA - phạm vi công cộng (ảnh trong bài của NASA)"})
    return dich


# ---------------------------------------------------------------- tổng hợp
def lay_media(cfg: dict, tin: dict, kb: dict | None, thu_muc: Path, *, so_video: int | None = None,
              so_anh: int | None = None) -> list[dict]:
    """Trả về [{"file": Path, "loai": "video"|"image"}] ưu tiên: video NASA đúng chủ đề, ảnh bài NASA, ảnh NASA/Commons.
    Xen kẽ video và ảnh để nhịp hình đa dạng. Danh sách rỗng nếu không có gì đúng chủ đề."""
    hc = cfg.get("hinh", {})
    so_video = hc.get("video_toi_da_moi_tin", 3) if so_video is None else so_video
    so_anh = hc.get("anh_toi_da_moi_tin", 6) if so_anh is None else so_anh
    tu = tu_khoa_chu_de(tin, kb)
    truy_van = list((kb or {}).get("media_queries", [])) + [re.sub(r"\s+", " ", tin["tieu_de"])]
    truy_van = list(dict.fromkeys(q for q in truy_van if q))[:5]
    videos, anh = [], []

    # 1. video NASA
    for q in truy_van:
        if len(videos) >= so_video:
            break
        try:
            ds = nguon_media.tim_nasa(q, "video", 8, cfg)
        except Exception as e:  # noqa: BLE001
            log.warning("Tìm video NASA '%s' lỗi: %s", q, e)
            continue
        for kq in ds:
            if len(videos) >= so_video:
                break
            if not dung_chu_de(kq, tu) or any(v["id"] == kq["id"] for v in videos):
                continue
            try:
                f = nguon_media.tai(kq, thu_muc, cfg)
            except Exception as e:  # noqa: BLE001
                log.warning("Không tải được video %s: %s", kq["id"], e)
                continue
            if f:
                videos.append({"file": f, "loai": "video", "id": kq["id"]})

    # 2. ảnh trong bài của NASA
    for u in tin.get("anh_urls") or []:
        if len(anh) >= so_anh:
            break
        f = tai_anh_bai(cfg, u, thu_muc, tin["url"])
        if f:
            anh.append({"file": f, "loai": "image", "id": f.name})

    # 3. ảnh NASA images-api rồi Commons PD/CC0
    for nguon in (("nasa",), ("wikimedia",)):
        if len(anh) >= so_anh or (len(anh) >= 2 and nguon == ("wikimedia",) and not tin.get("chi_chu")):
            break
        for q in truy_van:
            if len(anh) >= so_anh:
                break
            try:
                ds = nguon_media.tim_nasa(q, "image", 8, cfg) if nguon == ("nasa",) else nguon_media.tim_wikimedia(q, 8, cfg)
            except Exception as e:  # noqa: BLE001
                log.warning("Tìm ảnh '%s' lỗi: %s", q, e)
                continue
            for kq in nguon_media.loc_anh_nho(ds):
                if len(anh) >= so_anh:
                    break
                if not dung_chu_de(kq, tu) or any(a["id"] == kq["id"] for a in anh):
                    continue
                try:
                    f = nguon_media.tai(kq, thu_muc, cfg)
                except Exception as e:  # noqa: BLE001
                    log.warning("Không tải được ảnh %s: %s", kq["id"], e)
                    continue
                if f:
                    anh.append({"file": f, "loai": "image", "id": kq["id"]})

    # xen kẽ: ảnh bài (đẹp nhất, đúng tin) đầu tiên, rồi video/ảnh xen nhau
    ra = []
    if anh:
        ra.append(anh.pop(0))
    while videos or anh:
        if videos:
            ra.append(videos.pop(0))
        if anh:
            ra.append(anh.pop(0))
    return ra


def khung_hinh(video: Path, out_jpg: Path, giay: float = 3.0) -> Path | None:
    """Cắt 1 khung từ clip để làm nền thumbnail."""
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", str(giay), "-i", str(video), "-frames:v", "1",
                        "-q:v", "2", str(out_jpg)], capture_output=True, timeout=60)
    return out_jpg if r.returncode == 0 and out_jpg.exists() else None


def anh_nen_thumbnail(media: list[dict], thu_muc: Path) -> Path | None:
    for m in media:
        if m["loai"] == "image":
            return m["file"]
    for m in media:
        if la_clip(m["file"]):
            return khung_hinh(m["file"], thu_muc / "khung_nen.jpg")
    return None
