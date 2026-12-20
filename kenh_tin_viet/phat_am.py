"""Bảng phát âm: chữ viết tắt / tiếng nước ngoài -> cách đọc. Dùng cho giong_doc.doc(phat_am=...).
Chữ hiển thị (phụ đề) giữ nguyên; chỉ lời đọc được thay. Số, %, ngày giờ do bộ chuẩn hoá của VieNeu đọc.
Có thể bổ sung trong cau_hinh.toml mục [giong].phat_am (đè lên bảng này)."""
from __future__ import annotations

BANG: dict[str, str] = {
    # địa danh, cơ quan
    "TP.HCM": "Thành phố Hồ Chí Minh", "TP. HCM": "Thành phố Hồ Chí Minh", "TPHCM": "Thành phố Hồ Chí Minh",
    "TP.": "Thành phố", "TP": "Thành phố", "UBND": "Ủy ban nhân dân", "HĐND": "Hội đồng nhân dân",
    "TTXVN": "Thông tấn xã Việt Nam", "LHQ": "Liên hợp quốc", "ĐBSCL": "Đồng bằng sông Cửu Long",
    "CSGT": "Cảnh sát giao thông", "PCCC": "Phòng cháy chữa cháy", "BHXH": "Bảo hiểm xã hội", "BHYT": "Bảo hiểm y tế",
    "THPT": "Trung học phổ thông", "THCS": "Trung học cơ sở", "ĐH": "Đại học", "BCH": "Ban chấp hành",
    "TTg": "Thủ tướng", "NĐ-CP": "Nghị định Chính phủ", "QĐ-TTg": "Quyết định Thủ tướng", "CP": "Chính phủ",
    # đài, báo
    "VTV": "Vê Tê Vê", "VOV": "Vê Ô Vê", "VOH": "Vê Ô Hát", "VNA": "Vê En A", "VTC": "Vê Tê Xê",
    "VnExpress": "Vi En Ếch Sờ Prét", "Dân Trí": "Dân Trí", "VietnamPlus": "Việt Nam Plát",
    # kinh tế, tổ chức quốc tế
    "GDP": "Gi Đi Pi", "CPI": "Xi Pi Ai", "FDI": "Ép Đê I", "ODA": "Ô Đê A", "IMF": "I Em Ép", "WTO": "Vê Kép Tê Ô",
    "WHO": "Vê Kép Hát Ô", "EU": "Ê U", "NATO": "Na Tô", "ASEAN": "A Xê An", "APEC": "A Pếch", "G20": "Gi Hai Mươi",
    "G7": "Gi Bảy", "OPEC": "Ô Pếch", "AI": "Ây Ai", "VN-Index": "Vi En In Đếch",
    "Fed": "Phét", "FED": "Phét", "COVID-19": "Cô vít mười chín", "Covid-19": "Cô vít mười chín",
    # đơn vị, tiền tệ
    "USD": "đô la Mỹ", "EUR": "ơ rô", "VND": "đồng", "km": "ki lô mét", "km2": "ki lô mét vuông", "m2": "mét vuông",
    "kg": "ki lô gam", "ha": "héc ta", "kWh": "ki lô oát giờ", "MW": "mê ga oát", "GW": "ghi ga oát",
    "°C": "độ xê", "km/h": "ki lô mét trên giờ",
}


def bang(cfg: dict | None = None) -> dict[str, str]:
    """Bảng mặc định đè bằng cfg["giong"]["phat_am"]."""
    kq = dict(BANG)
    if cfg:
        kq.update(cfg.get("giong", {}).get("phat_am") or {})
    return kq
