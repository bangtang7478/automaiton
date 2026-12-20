"""Tiêu đề, mô tả, thẻ YouTube. Không ghi tên nguồn văn bản gốc."""
from __future__ import annotations

import re


def _hms(g: float) -> str:
    g = int(g)
    return f"{g // 60}:{g % 60:02d}"


def tieu_de_dai(cfg: dict, tap: dict) -> str:
    t = f"{tap['tieu_de']} by {tap['tac_gia']} Explained | Story, Themes & Meaning"
    return t if len(t) <= 100 else f"{tap['tieu_de']} Explained | Story, Themes & Meaning"[:100]


def mo_ta_dai(cfg: dict, tap: dict, kb: dict, moc: list[tuple[float, str]]) -> str:
    dong = [" ".join(kb["chuong"][0]["cau"][:3]), "", "CHAPTERS"]
    truoc = -99.0
    for i, (g, ten) in enumerate(moc):
        if g - truoc >= 10:                        # YouTube yêu cầu mỗi chương dài ít nhất 10 giây
            dong.append(f"{_hms(g)} {'Introduction' if i == 0 else ten}")
            truoc = g
    dong += ["", f"{cfg['kenh']['ten']} explains one classic book per episode: the author and the age, the story, the big ideas, and why it is still worth reading. "
                 f"Today: {tap['tieu_de']} by {tap['tac_gia']}.", *([f"Another classic: {tap['ke_tiep']}"] if tap.get("ke_tiep") else []), "",
             "#books #classicliterature #booksummary"]
    return "\n".join(dong)[:4900]


def the(cfg: dict, tap: dict) -> list[str]:
    rieng = [re.sub(r"\s*\(.*?\)", "", x).replace(",", "").lower() for x in [tap["tieu_de"], tap["tac_gia"], f"{tap['tieu_de']} summary", f"{tap['tieu_de']} analysis"]]
    return list(dict.fromkeys([*rieng, *cfg["youtube"].get("the_mac_dinh", [])]))[:15]
