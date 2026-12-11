"""Dữ liệu mẫu dùng chung cho test."""

def tin_mau(url="https://www.nasa.gov/a/", tieu_de="NASA Telescope Finds Water Vapor", **kw):
    t = {"tieu_de": tieu_de, "url": url, "tom_tat": "x", "ngay": "2026-12-11T01:00:00Z", "nguon": "NASA",
         "chi_chu": False, "van_ban": "NASA telescope found water vapor around a distant planet. " * 40,
         "anh_urls": [], "diem": 0, "ly_do": [], "nong": False}
    t.update(kw)
    return t


NGUON = ("Kaani, north of the equator, turned counterclockwise, while Bertrand, south of it, spun clockwise. "
         "The VIIRS instrument on the NOAA-20 satellite captured the image on December 10, 2026. "
         "Bertrand's winds measured 150 kilometers per hour over the Indian Ocean. ") * 3

FRASES = ["Two storms spun in opposite directions over the Indian Ocean", "Kaani turned counterclockwise near the equator",
          "Bertrand spun clockwise south of the equator", "The satellite captured both storms in one image",
          "The winds measured 150 kilometers per hour", "Think of two dancers spinning in opposite directions",
          "The VIIRS instrument took the picture", "Forecasters keep watching both storms"]


def kb_tot(n_cau=14, them=""):
    cau = [f"{FRASES[i % len(FRASES)]}{them if i == 3 else ''}." for i in range(n_cau)]
    return {"title": "Twin cyclones spin in opposite directions", "thumb_words": "Twin Cyclones", "key_number": "150",
            "media_queries": ["tropical cyclone satellite"],
            "hook": cau[:1], "what_happened": cau[1:6], "why_it_matters": cau[6:9], "context": cau[9:12], "what_next": cau[12:]}
