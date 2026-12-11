"""SQLite: tin đã dùng, hàng đợi video chờ đăng, tiến độ tập (kênh lịch sử).

    tt = trang_thai.mo(cfg)                       # du_lieu/<ma>/trang_thai.db
    if tt.da_dung_gan_giong(tieu_de) or tt.da_dung_url(url): bỏ qua
    tt.ghi_tin(url, tieu_de)
    tt.them_hang_doi(duong_dan_mp4, gio_dang, ...)
"""
from __future__ import annotations

import contextlib
import json
import re
import sqlite3
import unicodedata
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

from . import cau_hinh as _ch

TRANG_THAI_HOP_LE = ("cho", "dang_tai", "da_dang", "dang_tay", "loi")
_SQL = """
CREATE TABLE IF NOT EXISTS tin (
  id INTEGER PRIMARY KEY, url TEXT UNIQUE, url_chuan TEXT, tieu_de TEXT, tieu_de_chuan TEXT,
  nguon TEXT, ngay_dung TEXT);
CREATE INDEX IF NOT EXISTS ix_tin_url ON tin(url_chuan);
CREATE TABLE IF NOT EXISTS hang_doi (
  id INTEGER PRIMARY KEY, duong_dan TEXT, gio_dang TEXT, trang_thai TEXT DEFAULT 'cho',
  tieu_de TEXT, mo_ta TEXT, the TEXT, thumbnail TEXT, loai TEXT, meta TEXT,
  video_id TEXT, loi TEXT, tao_luc TEXT, cap_nhat TEXT);
CREATE TABLE IF NOT EXISTS tien_do (
  ten TEXT PRIMARY KEY, tap INTEGER, meta TEXT, cap_nhat TEXT);
"""


def bay_gio() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def chuan_hoa_tieu_de(s: str) -> str:
    """Chữ thường, bỏ dấu, bỏ dấu câu, gọn khoảng trắng."""
    s = unicodedata.normalize("NFD", (s or "").replace("đ", "d").replace("Đ", "D"))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower()
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def chuan_hoa_url(url: str) -> str:
    """Bỏ scheme, www, fragment, tham số theo dõi (utm_*, fbclid...), dấu / cuối."""
    p = urlsplit((url or "").strip())
    host = p.netloc.lower().removeprefix("www.")
    q = [(k, v) for k, v in parse_qsl(p.query) if not re.match(r"(utm_|fbclid|gclid|ref$|ocid)", k.lower())]
    return f"{host}{p.path.rstrip('/')}" + (f"?{urlencode(sorted(q))}" if q else "")


def do_giong(a: str, b: str) -> float:
    """Độ giống 0..1 giữa hai tiêu đề (lấy lớn hơn của so khớp chuỗi và so khớp tập từ đã sắp xếp)."""
    a, b = chuan_hoa_tieu_de(a), chuan_hoa_tieu_de(b)
    if not a or not b:
        return 0.0
    r1 = SequenceMatcher(None, a, b).ratio()
    sa, sb = " ".join(sorted(a.split())), " ".join(sorted(b.split()))
    return max(r1, SequenceMatcher(None, sa, sb).ratio())


class TrangThai:
    def __init__(self, duong_db: str | Path):
        self.db = Path(duong_db)
        self.db.parent.mkdir(parents=True, exist_ok=True)
        with self._ket_noi() as c:
            c.executescript(_SQL)

    @contextlib.contextmanager
    def _ket_noi(self):
        c = sqlite3.connect(self.db, timeout=30)
        c.row_factory = sqlite3.Row
        try:
            c.execute("PRAGMA journal_mode=WAL")
            yield c
            c.commit()
        finally:
            c.close()

    # ---- tin đã dùng
    def ghi_tin(self, url: str, tieu_de: str, nguon: str = "") -> bool:
        """Ghi tin đã dùng. Trả về False nếu url đã có."""
        with self._ket_noi() as c:
            try:
                c.execute("INSERT INTO tin(url,url_chuan,tieu_de,tieu_de_chuan,nguon,ngay_dung) VALUES(?,?,?,?,?,?)",
                          (url, chuan_hoa_url(url), tieu_de, chuan_hoa_tieu_de(tieu_de), nguon, bay_gio()))
                return True
            except sqlite3.IntegrityError:
                return False

    def da_dung_url(self, url: str) -> bool:
        with self._ket_noi() as c:
            return c.execute("SELECT 1 FROM tin WHERE url_chuan=?", (chuan_hoa_url(url),)).fetchone() is not None

    def da_dung_gan_giong(self, tieu_de: str, nguong: float = 0.8, so_ngay: int | None = 60) -> bool:
        """True nếu có tin đã dùng có tiêu đề giống >= `nguong` (xét `so_ngay` ngày gần nhất; None = tất cả)."""
        with self._ket_noi() as c:
            hang = c.execute("SELECT tieu_de FROM tin ORDER BY id DESC LIMIT 5000").fetchall() if so_ngay is None else \
                c.execute("SELECT tieu_de FROM tin WHERE ngay_dung >= strftime('%Y-%m-%dT%H:%M:%SZ','now',?) "
                          "ORDER BY id DESC LIMIT 5000", (f"-{int(so_ngay)} days",)).fetchall()
        return any(do_giong(tieu_de, h["tieu_de"]) >= nguong for h in hang)

    def danh_sach_tin(self, gioi_han: int = 50) -> list[dict]:
        with self._ket_noi() as c:
            return [dict(r) for r in c.execute("SELECT * FROM tin ORDER BY id DESC LIMIT ?", (gioi_han,))]

    # ---- hàng đợi
    def them_hang_doi(self, duong_dan: str | Path, gio_dang: str | datetime | None = None, *, tieu_de: str = "",
                      mo_ta: str = "", the: list[str] | None = None, thumbnail: str | Path = "", loai: str = "",
                      meta: dict | None = None) -> int:
        """Thêm video chờ đăng. `gio_dang`: datetime có múi giờ hoặc chuỗi ISO UTC; None = đăng ngay."""
        if isinstance(gio_dang, datetime):
            if gio_dang.tzinfo is None:
                gio_dang = gio_dang.replace(tzinfo=timezone.utc)
            gio_dang = gio_dang.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with self._ket_noi() as c:
            cur = c.execute(
                "INSERT INTO hang_doi(duong_dan,gio_dang,trang_thai,tieu_de,mo_ta,the,thumbnail,loai,meta,tao_luc,cap_nhat)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (str(duong_dan), gio_dang, "cho", tieu_de, mo_ta, json.dumps(the or [], ensure_ascii=False),
                 str(thumbnail), loai, json.dumps(meta or {}, ensure_ascii=False), bay_gio(), bay_gio()))
            return cur.lastrowid

    @staticmethod
    def _hang(r: sqlite3.Row) -> dict:
        d = dict(r)
        d["the"] = json.loads(d["the"] or "[]")
        d["meta"] = json.loads(d["meta"] or "{}")
        return d

    def hang_doi(self, trang_thai: str | None = None) -> list[dict]:
        with self._ket_noi() as c:
            if trang_thai:
                rows = c.execute("SELECT * FROM hang_doi WHERE trang_thai=? ORDER BY gio_dang IS NULL, gio_dang, id",
                                 (trang_thai,)).fetchall()
            else:
                rows = c.execute("SELECT * FROM hang_doi ORDER BY id DESC LIMIT 200").fetchall()
        return [self._hang(r) for r in rows]

    def cho_dang(self) -> list[dict]:
        """Video trạng thái 'cho' theo thứ tự giờ đăng."""
        return self.hang_doi("cho")

    def doi_trang_thai(self, id_: int, trang_thai: str, video_id: str | None = None, loi: str | None = None) -> None:
        if trang_thai not in TRANG_THAI_HOP_LE:
            raise ValueError(f"Trạng thái phải thuộc {TRANG_THAI_HOP_LE}")
        with self._ket_noi() as c:
            c.execute("UPDATE hang_doi SET trang_thai=?, video_id=COALESCE(?,video_id), loi=?, cap_nhat=? WHERE id=?",
                      (trang_thai, video_id, loi, bay_gio(), id_))

    def dem_hang_doi(self) -> dict[str, int]:
        with self._ket_noi() as c:
            return {r["trang_thai"]: r["n"] for r in c.execute(
                "SELECT trang_thai, COUNT(*) n FROM hang_doi GROUP BY trang_thai")}

    # ---- tiến độ tập
    def lay_tien_do(self, ten: str = "tap") -> dict:
        """{"tap": số tập đã làm xong (0 nếu chưa có), "meta": {...}}."""
        with self._ket_noi() as c:
            r = c.execute("SELECT tap, meta FROM tien_do WHERE ten=?", (ten,)).fetchone()
        return {"tap": r["tap"], "meta": json.loads(r["meta"] or "{}")} if r else {"tap": 0, "meta": {}}

    def dat_tien_do(self, ten: str, tap: int, meta: dict | None = None) -> None:
        with self._ket_noi() as c:
            c.execute("INSERT INTO tien_do(ten,tap,meta,cap_nhat) VALUES(?,?,?,?) ON CONFLICT(ten) DO UPDATE SET "
                      "tap=excluded.tap, meta=excluded.meta, cap_nhat=excluded.cap_nhat",
                      (ten, int(tap), json.dumps(meta or {}, ensure_ascii=False), bay_gio()))

    def tap_ke_tiep(self, ten: str = "tap") -> int:
        """Số tập kế tiếp cần làm (đã xong + 1)."""
        return self.lay_tien_do(ten)["tap"] + 1


def mo(cfg: dict) -> TrangThai:
    """Mở CSDL của kênh: du_lieu/<ma>/trang_thai.db."""
    return TrangThai(_ch.duong_du_lieu(cfg) / "trang_thai.db")


def da_dung_gan_giong(tieu_de: str, cfg: dict, nguong: float = 0.8) -> bool:
    """Tiện ích mức mô-đun: `trang_thai.da_dung_gan_giong(tieu_de, cfg)`."""
    return mo(cfg).da_dung_gan_giong(tieu_de, nguong)
