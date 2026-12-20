"""Tiêu đề, mô tả, thẻ YouTube."""
from __future__ import annotations

import re


def _hms(g: float) -> str:
    g = int(g)
    return f"{g // 60}:{g % 60:02d}"


def tieu_de_dai(cfg: dict, tap: dict) -> str:
    return f"{tap['tieu_de']} | {cfg['kenh']['ten']} #{tap['so']}"[:100]


def tieu_de_short(tap: dict) -> str:
    return f"{tap['tieu_de']} #Shorts"[:100]


def mo_ta_dai(cfg: dict, tap: dict, kb: dict, moc: list[tuple[float, str]]) -> str:
    dong = [" ".join(kb["chuong"][0]["cau"][:3]), "", "CHAPTERS"]
    truoc = -99.0
    for i, (g, ten) in enumerate(moc):
        if g - truoc >= 10:                        # YouTube yêu cầu mỗi chương dài ít nhất 10 giây
            dong.append(f"{_hms(g)} {'Introduction' if i == 0 else ten}")
            truoc = g
    dong += ["", f"{cfg['kenh']['ten']} tells the story of humanity from the beginning to today, one episode a day, in chronological order. "
                 f"This is episode {tap['so']}.", *([f"Next episode: {tap['ke_tiep']}"] if tap.get("ke_tiep") else []), "",
             "#history #worldhistory #documentary"]
    return "\n".join(dong)[:4900]


def mo_ta_short(cfg: dict, tap: dict, kb: dict) -> str:
    return (f"{kb['short'][0]}\n\nWatch the full episode \"{tap['tieu_de']}\" on this channel: {cfg['kenh']['ten']}, episode {tap['so']}.\n\n"
            "#Shorts #history #worldhistory")


def the(cfg: dict, tap: dict) -> list[str]:
    rieng = [re.sub(r"\s*\(.*?\)", "", x).replace(",", "").lower() for x in [*tap["trang"], tap["tieu_de"].split(":")[0]]]
    return list(dict.fromkeys([*rieng, *cfg["youtube"].get("the_mac_dinh", [])]))[:15]
