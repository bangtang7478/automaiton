"""Gói kênh giả dùng cho test."""
DA_CHAY = []


def san_tin(cfg):
    DA_CHAY.append("san-tin")


def dung_nen(cfg):
    DA_CHAY.append("dung-nen")


def lam_thu(cfg, thu_muc):
    p = thu_muc / "thu.txt"
    p.write_text("ok")
    return p
