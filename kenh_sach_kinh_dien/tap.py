"""Danh sách tập (danh_sach_tap.txt): số | ID Gutenberg | tên sách | tác giả | trang Wikipedia sách ; trang Wikipedia tác giả."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote

DUONG = Path(__file__).with_name("danh_sach_tap.txt")


def tieu_de_wiki(link: str) -> str:
    """https://en.wikipedia.org/wiki/Mary_Shelley -> "Mary Shelley"."""
    return unquote(link.strip().rsplit("/wiki/", 1)[-1]).replace("_", " ")


@lru_cache(maxsize=1)
def danh_sach() -> dict[int, dict]:
    kq = {}
    for dong in DUONG.read_text("utf-8").splitlines():
        if dong.lstrip().startswith("#"):
            continue
        p = [x.strip() for x in dong.split("|")]
        if len(p) == 5 and p[0].isdigit() and p[1].isdigit():
            link = [x.strip() for x in p[4].split(";") if x.strip()]
            kq[int(p[0])] = {"so": int(p[0]), "gutenberg": int(p[1]), "tieu_de": p[2], "tac_gia": p[3], "link": link,
                             "trang": [tieu_de_wiki(x) for x in link]}
    return kq


def lay(so: int) -> dict | None:
    """Tập số `so` kèm tiêu đề tập sau; None nếu đã hết danh sách."""
    ds = danh_sach()
    if so not in ds:
        return None
    return dict(ds[so], ke_tiep=ds.get(so + 1, {}).get("tieu_de", ""))
