"""Biên tập hình theo lời: mỗi câu đọc chọn một cảnh khớp nội dung (số liệu, bản đồ, câu lớn kèm hình vẽ nét)."""
from __future__ import annotations

import re
from typing import Callable

# (hình trong do_hoa_dong.HINH, từ khoá). Hình cụ thể đứng trước hình chung chung.
TU_HINH = [
    ("bao", "bão, áp thấp, lốc xoáy, cyclone, hurricane, storm, typhoon"),
    ("mua", "mưa, lũ, ngập, rain, flood, precipitation"),
    ("ret", "rét, lạnh, băng giá, tuyết, snow, ice, cold, frozen, glacier"),
    ("nang", "nắng, nhiệt độ, nóng, heat, sunlight, solar, sun"),
    ("chan_dong", "động đất, dư chấn, rung chấn, earthquake, seismic, tremor"),
    ("lua", "cháy, hoả hoạn, hỏa hoạn, fire, wildfire, eruption, volcano"),
    ("ten_lua", "tên lửa, phóng, rocket, launch, liftoff, booster"),
    ("ve_tinh", "vệ tinh, satellite, orbiter, spacecraft, probe"),
    ("kinh_thien_van", "kính thiên văn, telescope, hubble, webb, observatory"),
    ("hanh_tinh", "hành tinh, planet, moon, mars, jupiter, saturn, venus, lunar, asteroid, galaxy, star, stars"),
    ("nguyen_tu", "hạt nhân, nguyên tử, atom, particle, molecule, chemical, physics, material, materials"),
    ("may_bay", "sân bay, hàng không, máy bay, chuyến bay, airport, aircraft, flight, airplane"),
    ("tau", "cảng, tàu, hàng hải, ngư dân, port, ship, vessel"),
    ("duong", "cao tốc, quốc lộ, đường bộ, giao thông, đường sắt, cầu vượt, cây cầu, xây cầu, dự án cầu, metro, tuyến đường, highway, road"),
    ("y_te", "y tế, bệnh, sức khoẻ, sức khỏe, vắc xin, thuốc, health, medical, disease"),
    ("truong", "học sinh, sinh viên, giáo dục, trường, đào tạo, tuyển sinh, student, students, education, university"),
    ("tien", "tỷ đồng, triệu đồng, đồng, lương, giá, vay, ngân hàng, lãi suất, thuế, ngân sách, usd, cost, budget, funding"),
    ("bieu_do", "tăng, tăng trưởng, gdp, xuất khẩu, kinh tế, chỉ số, thị trường, growth, increase, increased, rise, rising, trend, data"),
    ("dien", "điện, năng lượng, power, energy, electricity"),
    ("nha_may", "nhà máy, công nghiệp, sản xuất, factory, manufacturing, industry"),
    ("nha", "nhà ở, căn hộ, nhà, hộ dân, housing, home, homes"),
    ("la_cay", "nông nghiệp, rừng, cây, môi trường, lúa, plant, plants, forest, crop, crops, vegetation, ecosystem"),
    ("song", "biển, sông, hồ nước, nước biển, nước sạch, nguồn nước, thuỷ lợi, thủy lợi, ocean, oceans, sea, water, river, lake"),
    ("nui", "núi, đất, sạt lở, mountain, land, terrain, soil, rock, rocks"),
    ("khien", "an toàn, an ninh, bảo vệ, phòng, quốc phòng, safety, protect, security, defense"),
    ("can_ly", "luật, nghị định, nghị quyết, thông tư, quyết định, xử phạt, toà án, tòa án, law, rule, court"),
    ("may_tinh", "số hoá, số hóa, chuyển đổi số, công nghệ, dữ liệu, trí tuệ nhân tạo, phần mềm, software, computer, ai, digital, algorithm"),
    ("bat_tay", "hợp tác, hội đàm, hội kiến, thăm, ký kết, đối tác, partner, partners, partnership, agreement, collaboration"),
    ("dia_cau", "du lịch, du khách, thế giới, quốc tế, toàn cầu, quốc gia, world, global, earth, international, countries"),
    ("loi_noi", "phát biểu, cho biết, đề nghị, yêu cầu, nhấn mạnh, kêu gọi, said, says, explained, according"),
    ("lich", "ngày, tháng, năm, dự kiến, kế hoạch, lịch, week, month, year, schedule, planned, next"),
    ("kinh_lup", "findings, published, paper, journal, nghiên cứu, phát hiện, kiểm tra, điều tra, study, research, researchers, scientists, discovered, found"),
    ("tru_so", "chính phủ, thủ tướng, quốc hội, bộ, uỷ ban, ủy ban, trung ương, government, agency, nasa, center"),
    ("nhom_nguoi", "người dân, nhân dân, người, lao động, cán bộ, team, crew, people, astronauts"),
]
_BANG = [(h, [re.compile(r"(?<!\w)" + re.escape(t.strip()) + r"(?!\w)", re.I) for t in ds.split(",")]) for h, ds in TU_HINH]
NEN_THEO_HINH = {"bao": "dong_muc", "mua": "dong_muc", "ret": "dong_muc", "nang": "dong_muc", "song": "dong_muc", "nui": "dong_muc", "chan_dong": "dong_muc",
                 "bieu_do": "cot", "tien": "cot", "nha_may": "cot", "duong": "cheo", "may_bay": "cheo", "tau": "cheo",
                 "ten_lua": "sao", "ve_tinh": "sao", "hanh_tinh": "sao", "kinh_thien_van": "sao"}


def chon_hinh(cau: str, da_dung: list[str] | tuple = ()) -> str:
    """Hình khớp câu: nhiều từ khoá trùng nhất, hoà thì từ xuất hiện sớm hơn; tránh hình đã dùng ở hai cảnh gần nhất."""
    tot = []
    for uu_tien, (h, bang) in enumerate(_BANG):
        vt = [m.start() for p in bang if (m := p.search(cau))]
        if vt:
            tot.append((-len(vt), uu_tien // 8, min(vt), h))
    tot.sort()
    gan = list(da_dung)[-2:]
    for *_, h in tot:
        if h not in gan:
            return h
    return next((h for h in ("tai_lieu", "loi_noi", "dia_cau") if h not in gan), "tai_lieu")


_SO_EN = re.compile(r"(?<![\w.,-])(?P<d>\$?)(?P<so>\d[\d,]*(?:\.\d+)?)(?P<c>\+?)\s*(?P<dv>%|percent|(?:million|billion|trillion|thousand)?\s?"
                    r"(?:light[- ]years|kilometers|miles|meters|feet|pounds|tons|degrees(?: Fahrenheit| Celsius)?|years|days|hours|minutes|seconds|months|weeks|"
                    r"people|members|projects|papers|authors|satellites|galaxies|stars|planets|images|samples|countries|students|acres|knots|times|dollars)?)", re.I)


def tim_so_en(cau: str) -> tuple[str, str] | None:
    """(số kèm đơn vị, "") cho câu tiếng Anh; bỏ năm, ngày và số nhỏ không đơn vị. Nhãn để trống: phụ đề đã nói trọn câu."""
    tot = None
    for m in _SO_EN.finditer(cau):
        so, dv = m["so"].rstrip(","), (m["dv"] or "").strip()
        v = float(so.replace(",", "") or 0)
        if not dv and (re.fullmatch(r"(1[5-9]|20)\d\d", so) or v < 100):
            continue
        if re.search(r"\b(Jan|Feb|Mar|Apr|May|June?|July?|Aug|Sep|Oct|Nov|Dec)\w*\.?\s*$", cau[:m.start()]):
            continue
        diem = (2 if dv else 0) + (1 if "%" in dv or "percent" in dv.lower() else 0) + min(len(so), 6) / 6
        if tot is None or diem > tot[0]:
            tot = (diem, f"{m['d']}{so}{m['c']}" + ("%" if dv.lower() in ("%", "percent") else f" {dv}" if dv else ""))
    return (tot[1], "") if tot else None


def tu_noi_bat(tieu_de: str, toi_da: int = 3) -> list[str]:
    """Từ tô màu trong tiêu đề lớn: cụm có số, không có thì vài từ cuối (phần mới của tin thường ở cuối)."""
    tu = tieu_de.split()
    so = [i for i, w in enumerate(tu) if re.search(r"\d", w)]
    if so:
        return tu[so[0]:so[0] + 2]
    return tu[-min(toi_da, max(1, len(tu) // 3)):]


def ke_hoach(cau: list[str], tieu_de: str, nhan: str, *, tim_so: Callable | None = None, tim_ban_do: Callable | None = None,
             nen: str | None = None, mo_dau: bool = True) -> list[dict]:
    """Một cảnh động cho mỗi câu. `tim_so(cau) -> (số, nhãn)|None`; `tim_ban_do(cau) -> {"anh","diem","ten"}|None`.

    Không lặp cùng một số hoặc cùng một địa điểm; không quá hai cảnh cùng loại liền nhau nếu có lựa chọn khác.
    """
    hinh_chinh = chon_hinh(tieu_de)
    nen = nen or NEN_THEO_HINH.get(hinh_chinh, "luoi")
    canh, da_so, da_dia, da_hinh = [], set(), set(), []
    for i, c in enumerate(cau):
        truoc = [x["dong"]["loai"] for x in canh[-2:]]
        d = None
        if i == 0 and mo_dau:
            d = {"loai": "mo_dau", "nhan": nhan, "chu": tieu_de, "noi_bat": tu_noi_bat(tieu_de), "hinh": hinh_chinh}
        if d is None and tim_ban_do and len(c.split()) >= 7:
            b = tim_ban_do(c)
            if b and b["ten"] not in da_dia:
                da_dia.add(b["ten"])
                d = {"loai": "ban_do", **b}
        if d is None and tim_so and truoc != ["so_lieu", "so_lieu"]:
            s = tim_so(c)
            if s and s[0] not in da_so:
                da_so.add(s[0])
                d = {"loai": "so_lieu", "so": s[0], "nhan": s[1]}
        if d is None:
            h = chon_hinh(c, da_hinh)
            da_hinh.append(h)
            d = {"loai": "cau_lon", "hinh": h}
        d["nen"] = nen
        canh.append({"dong": d, "cau": [c], "kieu": d["loai"]})
    return canh
