"""Dữ liệu mẫu dùng chung cho test (hình dạng đúng như feed thật)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

BAY_GIO = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)


def feature(id="us7000u6ya", mag=5.2, place="52 km ENE of Ossora, Russia", lon=163.9563, lat=59.3649, depth=10.0, gio=None, sig=416, **p):
    gio = gio or BAY_GIO - timedelta(hours=8)
    props = {"mag": mag, "place": place, "time": int(gio.timestamp() * 1000), "magType": "mww", "type": "earthquake", "tsunami": 0, "sig": sig,
             "alert": None, "felt": None, "status": "reviewed", "title": f"M {mag} - {place}",
             "url": f"https://earthquake.usgs.gov/earthquakes/eventpage/{id}"}
    props.update(p)
    return {"type": "Feature", "id": id, "properties": props, "geometry": {"type": "Point", "coordinates": [lon, lat, depth]}}


def usgs(*fs):
    return {"type": "FeatureCollection", "metadata": {"count": len(fs)}, "features": list(fs)}


def eonet(titles=("Tropical Cyclone Bertrand",), cat="severeStorms", kts=45.0, gio=None):
    gio = (gio or BAY_GIO - timedelta(hours=20)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"events": [{"id": f"EONET_{i}", "title": t, "link": f"https://eonet.gsfc.nasa.gov/api/v3/events/EONET_{i}", "closed": None,
                        "categories": [{"id": cat, "title": cat}], "sources": [{"id": "JTWC", "url": "https://example.gov"}],
                        "geometry": [{"magnitudeValue": kts, "magnitudeUnit": "kts", "date": gio, "type": "Point", "coordinates": [68.0, -21.4]}]}
                       for i, t in enumerate(titles, 1000)]}


NHC_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:nhc="https://www.nhc.noaa.gov"><channel><title>NHC Atlantic</title>
<item><title>Hurricane Milton Advisory Number 12</title><link>https://www.nhc.noaa.gov/text/MIATCPAT4.shtml</link>
<nhc:Cyclone><nhc:center>26.4, -80.1</nhc:center><nhc:type>Hurricane</nhc:type><nhc:name>Milton</nhc:name><nhc:atcf>AL142026</nhc:atcf>
<nhc:movement>NE at 14 mph</nhc:movement><nhc:pressure>965 mb</nhc:pressure><nhc:wind>115 mph</nhc:wind><nhc:headline>Milton moving toward the coast</nhc:headline></nhc:Cyclone></item>
</channel></rss>"""

NHC_VANG = """<?xml version="1.0"?><rss version="2.0"><channel><title>NHC Atlantic</title><item><title>season</title></item></channel></rss>"""


def su_kien_quake(id="usgs:us7000u6ya", mag=5.2, vi_tri="52 km ENE of Ossora, Russia", lon=163.9563, lat=59.3649, do_sau=10.0, sig=416, gio=None, **kw):
    e = {"id": id, "loai": "quake", "ten": f"M {mag} - {vi_tri}", "lat": lat, "lon": lon, "gio": (gio or "2026-12-18T03:45:23Z"), "mag": mag,
         "kieu_mag": "mww", "do_sau": do_sau, "vi_tri": vi_tri, "diem": float(sig), "url": f"https://earthquake.usgs.gov/earthquakes/eventpage/{id[5:]}",
         "nguon": "USGS", "them": {"tsunami": 0, "alert": None, "sig": sig, "felt": None, "status": "reviewed"}}
    e.update(kw)
    return e
