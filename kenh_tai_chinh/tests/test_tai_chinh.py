import json

import cairocffi as cairo
import pytest

from kenh_tai_chinh import am, dung
from kenh_tai_chinh.kenh import MAU


@pytest.fixture
def canh():
    kb = json.loads(MAU.read_text(encoding="utf-8"))
    tg = [{"text": c, "start": i * 2.2, "end": i * 2.2 + 2.0} for i, c in enumerate(kb["cau"])]
    cum = []
    for x in tg:
        ds = [q.strip() + "." for q in x["text"].replace("?", ".").split(".") if q.strip()]
        b = 2.0 / len(ds)
        cum.append([(q, x["start"] + j * b, x["start"] + (j + 1) * b - .1) for j, q in enumerate(ds)])
    c = dung.DaoThuTu(kb, tg, cum)
    c.dat_phu_de([q for d in cum for q in d])
    return c


def test_so_tien_khop():
    kb = json.loads(MAU.read_text(encoding="utf-8"))
    assert sum(x["truoc"] for x in kb["chi"]) == kb["luong"]
    assert sum(x["sau"] for x in kb["chi"]) + kb["de_danh"] == kb["luong"]


def test_ve_moi_thoi_diem(canh):
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, dung.RONG, dung.CAO)
    for i in range(int(canh.tong * 5)):
        canh.ve(cairo.Context(s), i / 5)
    for t in (canh.lat, canh.bo, canh.lon, canh.hoi, canh.hoi + .06, *canh.chi):
        canh.ve(cairo.Context(s), t)


def test_hieu_ung_co_du(canh):
    for _, ten, _ in canh.su_kien():
        assert len(am.hieu_ung(ten)) > 0
