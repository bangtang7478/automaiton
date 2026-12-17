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
            if max(im.size) < 500 or min(im.size) < 400:     # ảnh của chính bài: nhỏ hơn mức chung vẫn đáng dùng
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
# ---------------------------------------------------------------- quy tắc chọn media (tin mới KHÔNG dùng footage cũ của sự kiện khác)
SO_NGAY_MEDIA = 14
_PHAN_CUNG = re.compile(
    r"\b(International Space Station|ISS|Hubble|Webb|Chandra|Voyager|Artemis|Orion|SLS|Perseverance|Curiosity|Europa Clipper|"
    r"Parker Solar Probe|Juno|Cassini|Starliner|Dragon|Starship|Landsat|Suomi|NOAA-\d+|GOES-\d+|Roman|Psyche|Lucy|OSIRIS-REx|"
    r"Ingenuity|Dragonfly|Artemis II|Astrobee|Canadarm2|OSIRIS-APEX|Terra|Aqua|Landsat \d|Roman Space Telescope)\b", re.I)
# buổi lễ, chân dung, họp báo: đúng ngày, đúng nơi nhưng không minh hoạ cho nội dung khoa học
_LE_LAT = re.compile(r"\b(sign(s|ed|ing)? (an? |the )?(agreement|memorandum|certificate)|agreement|ceremony|ribbon|award(s|ed)?|administrator|director|"
                     r"poses?|portrait|visit(s|ed|ing)?|tour(s|ed)?|handshake|certificate|employees?|students?|guests?|senator|congress\w*|briefing|panel|"
                     r"team members?|members of|crowd|gather(s|ed)?|celebrat\w+|cheer\w*|look on|watch(es|ing)? (the|from))\b", re.I)
_CO_CHU_SAN = re.compile(r"\b(interview|sound ?bites?|b-?roll|talks?|explains?|says|meteorologist|scientist|astronaut .{0,20}(says|answers)|"
                         r"reel|ask ?nasa|host|presenter|speaks?|photograph(s|er)?|credits?)\b", re.I)
_TU_KHONG_PHAI_TEN = {"The", "A", "An", "In", "On", "At", "NASA", "NOAA", "USGS", "December", "November", "January", "February",
                      "March", "April", "May", "June", "July", "August", "September", "October", "Note", "Both", "Satellites", "Image",
                      "Story", "According", "Around", "References", "Earth", "Moon", "Mars", "North", "South", "Northern", "Southern",
                      "Hemisphere", "Universal", "Time", "Category", "Resources", "Observatory", "Accessed", "These", "This", "That",
                      "Future", "Getting", "Once", "For", "From", "When", "While", "With", "And", "But", "One", "Two"}


def ten_su_kien(tin: dict) -> set[str]:
    """Tên riêng của sự kiện/đối tượng (bão, tàu, sứ mệnh, địa danh...) lấy từ tiêu đề và đầu bài nguồn."""
    van = tin["tieu_de"] + ". " + (tin.get("van_ban") or "")[:1800]
    ten, dau_cau = set(), {}
    for cau in re.split(r"(?<=[.!?])\s+", van):
        tok = re.findall(r"[A-Za-z][\w'-]*", cau)
        for i, w in enumerate(tok):
            if w[0].isupper() and len(w) >= 4 and w not in _TU_KHONG_PHAI_TEN:
                if i > 0 or w.isupper():
                    ten.add(w.lower())
                else:  # đầu câu: chỉ tính là tên nếu xuất hiện từ 2 lần trở lên
                    dau_cau[w.lower()] = dau_cau.get(w.lower(), 0) + 1
    ten |= {w for w, n in dau_cau.items() if n >= 2}
    return ten


def ten_phan_cung(tin: dict) -> set[str]:
    """Tàu/thiết bị là NHÂN VẬT của tin: có trong tiêu đề hoặc được nhắc >= 2 lần (nhắc thoáng qua một lần thì không)."""
    trong_td = {m.group(0).lower() for m in _PHAN_CUNG.finditer(tin["tieu_de"])}
    dem: dict[str, int] = {}
    for m in _PHAN_CUNG.finditer(tin.get("van_ban") or ""):
        dem[m.group(0).lower()] = dem.get(m.group(0).lower(), 0) + 1
    return trong_td | {k for k, n in dem.items() if n >= 2}


def ten_chinh(tin: dict) -> set[str]:
    """Tên riêng của sự kiện có mặt NGAY TRONG tiêu đề tin (SkyFall, Terra...). Địa danh, trung tâm chỉ nêu trong thân bài không tính."""
    td = {w.lower() for w in re.findall(r"[A-Za-z][\w-]*", tin["tieu_de"])}
    chung = {"space", "science", "center", "mission", "missions", "research", "telescope", "satellite", "image", "images", "view", "hunt", "world",
             "oceans", "ocean", "star", "first", "initial", "testing", "test", "tunnel", "wind", "completes", "shot", "parting", "distant", "shining"}
    chung |= {"university", "observatory", "institute", "laboratory", "langley", "goddard", "house", "flight", "propulsion", "coast", "river", "science"}
    than = (tin.get("van_ban") or "").lower()
    # tên không có trong tiêu đề (vd tên cơn bão) vẫn tính nếu cả bài xoay quanh nó: nhắc >= 3 lần
    goc = tin.get("van_ban") or ""

    def la_tu_thuong(t: str) -> bool:     # tiêu đề viết hoa mọi từ: từ nào thân bài viết thường thì không phải tên riêng
        return bool(re.search(r"\b" + re.escape(t) + r"\b", goc))
    return {t for t in ten_su_kien(tin) if t not in chung and "'" not in t and not la_tu_thuong(t) and (t in td or len(re.findall(r"\b" + re.escape(t) + r"\b", than)) >= 3)}


def anh_du_sang(duong: Path) -> bool:
    """Loại ảnh gần như đen, trắng hoặc trơn: lên hình không thấy gì."""
    import cv2
    im = cv2.imread(str(duong), cv2.IMREAD_GRAYSCALE)
    if im is None:
        return False
    nho = cv2.resize(im, (160, 120), interpolation=cv2.INTER_AREA)
    giua = nho[30:90, 40:120]            # ảnh thiên văn: nền đen là bình thường, miễn chủ thể ở giữa đủ sáng
    return bool(nho.std() > 14 and ((nho > 38).mean() > 0.12 or (giua > 38).mean() > 0.12) and (nho < 244).mean() > 0.15)


def _ngay(s: str | None):
    from datetime import datetime
    try:
        return datetime.fromisoformat((s or "")[:10])
    except ValueError:
        return None


_VE_TINH_CHUP = re.compile(r"(terra|aqua|landsat|suomi|noaa-|goes-|hubble|webb|chandra|roman)", re.I)
_ANH_VE_TINH = re.compile(r"artist'?s? (concept|rendering|impression)|illustration of|(satellite|spacecraft) (is|in|at|on|being|undergo\w*) (the )?"
                          r"(clean ?room|launch|prepar\w+|test\w*|vandenberg|processing|encapsulat\w+)|(terra|aqua|landsat[ -]?\d) (spacecraft|satellite) (launch|lifts)|"
                          r"(hubble|webb|chandra|roman)( space telescope)?( \w+){0,3} (in orbit|above earth|over earth|deployed|drifts|floats|servicing)|servicing mission", re.I)


def media_hop_le(kq: dict, tin: dict, ten: set[str] | None = None, phan_cung: set[str] | None = None,
                 loai: str = "image") -> bool:
    """Quy tắc: (1) bỏ media có chữ/tên người cài sẵn (suy từ mô tả); (2) nhận nếu tên sự kiện khớp VÀ ngày tạo trong
    14 ngày trước tin; (3) ngoại lệ: hình phần cứng/tàu vũ trụ đúng tên, dù cũ. Còn lại (footage cũ của sự kiện khác) bị loại."""
    van = f"{kq.get('tieu_de', '')} {(kq.get('mo_ta') or '')[:300]}"
    if _CO_CHU_SAN.search(van) or (loai == "image" and _LE_LAT.search(van)):
        return False
    ten = ten_su_kien(tin) if ten is None else ten
    phan_cung = ten_phan_cung(tin) if phan_cung is None else phan_cung
    low = van.lower()
    for h in phan_cung if loai == "image" else ():
        if not re.search(r"\b" + re.escape(h), low):
            continue
        # vệ tinh chụp Trái Đất: ảnh cũ trong kho hầu hết là cảnh do nó CHỤP (sự kiện khác), chỉ nhận ảnh của chính vệ tinh
        if _VE_TINH_CHUP.match(h) and not _ANH_VE_TINH.search(van):
            continue
        return True
    d, dt = _ngay(kq.get("ngay")), _ngay(tin.get("ngay"))
    if not d or not dt or not ten or not any(re.search(r"\b" + re.escape(t), low) for t in ten):
        return False
    return -2 <= (dt - d).days <= SO_NGAY_MEDIA


def lay_media(cfg: dict, tin: dict, kb: dict | None, thu_muc: Path, *, so_video: int | None = None,
              so_anh: int | None = None, toi_thieu: int = 3) -> list[dict]:
    """Thứ tự ưu tiên: (a) ảnh trong chính bài nguồn NASA; (b) video/ảnh NASA mới (<= 14 ngày) khớp tên sự kiện, hoặc hình
    phần cứng đúng tên; (c) thiếu thì đồ hoạ tự vẽ (thẻ số/thẻ giải thích, xem do_hoa). Không dùng media cũ của sự kiện khác.
    Trả về [{"file","loai": "video"|"image"|"do_hoa"}]."""
    from . import do_hoa
    hc = cfg.get("hinh", {})
    so_video = hc.get("video_toi_da_moi_tin", 3) if so_video is None else so_video
    so_anh = hc.get("anh_toi_da_moi_tin", 6) if so_anh is None else so_anh
    ten, phan_cung = ten_chinh(tin), ten_phan_cung(tin)
    truy_van = sorted(ten)[:3] + sorted(phan_cung)[:2] + list((kb or {}).get("media_queries", [])) + [re.sub(r"\s+", " ", tin["tieu_de"])]
    truy_van = list(dict.fromkeys(q for q in truy_van if q))[:7]
    videos, anh = [], []

    # (a) ảnh trong bài
    for u in tin.get("anh_urls") or []:
        if len(anh) >= so_anh:
            break
        f = tai_anh_bai(cfg, u, thu_muc, tin["url"])
        if f and anh_du_sang(f):
            anh.append({"file": f, "loai": "image", "id": f.name})

    # (b) NASA images-api: mới + khớp tên, hoặc phần cứng đúng tên
    for loai, ds_ra, gioi_han in (("video", videos, so_video), ("image", anh, so_anh)):
        for q in truy_van:
            if len(ds_ra) >= gioi_han:
                break
            try:
                ds = nguon_media.tim_nasa(q, loai, 10, cfg)
            except Exception as e:  # noqa: BLE001
                log.warning("Tìm %s NASA '%s' lỗi: %s", loai, q, e)
                continue
            for kq in ds:
                if len(ds_ra) >= gioi_han:
                    break
                if any(x["id"] == kq["id"] for x in ds_ra) or not media_hop_le(kq, tin, ten, phan_cung, loai):
                    continue
                try:
                    f = nguon_media.tai(kq, thu_muc, cfg)
                except Exception as e:  # noqa: BLE001
                    log.warning("Không tải được %s: %s", kq["id"], e)
                    continue
                if f and (loai == "video" or anh_du_sang(f)):
                    ds_ra.append({"file": f, "loai": loai, "id": kq["id"]})

    ra = []
    if anh:
        ra.append(anh.pop(0))
    while videos or anh:
        if videos:
            ra.append(videos.pop(0))
        if anh:
            ra.append(anh.pop(0))
    # (c) đồ hoạ tự vẽ: bản đồ định vị có hoạt cảnh (khi nhận ra được loại tin), khung zoom từ ảnh bài, rồi thẻ số
    import hashlib
    dh = thu_muc / "do_hoa" / hashlib.md5(str(tin.get("url", tin.get("title", ""))).encode()).hexdigest()[:8]
    bd = do_hoa.ban_do_cap_bao(tin, dh / "ban_do.mp4", cfg)
    if bd:
        ra.insert(min(1, len(ra)), {"file": bd, "loai": "video", "id": "ban_do", "do_hoa": True})
    hero = next((m for m in ra if m["loai"] == "image" and m.get("id", "").startswith("nasa-bai_")), None)
    if hero and not cfg.get("phong_cach", {}).get("anh_tran", True):   # kiểu cũ; kiểu mới tự xen toàn - cận khi dựng
        zooms = cat_zoom(hero["file"], dh)
        for i, z in enumerate(zooms):
            ra.insert(min(3 + 2 * i, len(ra)), {"file": z, "loai": "image", "id": z.name, "do_hoa": True})
    if len(ra) < toi_thieu + 2:
        ra += do_hoa.tao_the(tin, kb, dh, toi_thieu + 2 - len(ra), cfg)
    return ra


def cat_zoom(anh: Path, thu_muc: Path, cac_khung=((0.0, 0.0), (0.4, 0.4), (0.2, 0.2)), kich_thuoc: float = 0.6) -> list[Path]:
    """Cắt ảnh chính thành các khung zoom khác nhau (góc trên-trái, góc dưới-phải, giữa) để có nhịp hình."""
    from PIL import Image as _I
    thu_muc.mkdir(parents=True, exist_ok=True)
    ra = []
    with _I.open(anh) as im:
        im = im.convert("RGB")
        w, h = im.size
        for i, (fx, fy) in enumerate(cac_khung):
            c = im.crop((int(fx * w), int(fy * h), int((fx + kich_thuoc) * w), int((fy + kich_thuoc) * h)))
            if max(c.size) > 1920:
                c.thumbnail((1920, 1920))
            f = thu_muc / f"zoom_{i}.jpg"
            c.save(f, quality=90)
            ra.append(f)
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
