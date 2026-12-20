from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from PIL import Image

from kenh_chung import cau_hinh, dang_ky, kiem_hinh, lich, ollama, trang_thai
from kenh_lich_su import ban_do, dung, hinh, kenh, kich_ban, mo_ta, nguon, tap

VN = ZoneInfo("Asia/Ho_Chi_Minh")
DOAN = ("Ramesses II led the Egyptian army north toward the city of Kadesh in 1274 BC. The Hittite king Muwatalli II waited behind the city with 2,500 chariots. "
        "Two captured spies misled the pharaoh about the enemy position. The Hittite chariots struck the Re division while it was still marching. "
        "The Ne'arin troops arrived from Amurru and saved the camp. Both sides later signed a peace treaty in 1258 BC. ")
WIKI = ("The Battle of Kadesh took place in 1274 BC near the Orontes River. " + DOAN + "\n\n== Background ==\n" + DOAN * 3 + "\n== Battle ==\n" + DOAN * 3 +
        "\n=== First phase ===\n" + DOAN * 2 + "\n== Aftermath ==\n" + DOAN * 3 + "\n== Documentation ==\n" + DOAN * 2 + "\n== See also ==\nX\n=== Con ===\nY\n== References ==\nZ")


def tu_lieu():
    muc = nguon.tach_muc(WIKI)
    return {"trang": [{"ten": "Battle of Kadesh", "muc": muc, "chu": "\n".join(m["chu"] for m in muc), "phien_ban": 1}], "muc": muc,
            "chu": "\n".join(m["chu"] for m in muc), "dia_danh": {"Kadesh": (34.56, 36.52), "Egypt": (27, 31)}}


def test_danh_sach_tap_lien_tuc_va_noi_tap_sau():
    ds = tap.danh_sach()
    assert list(ds) == list(range(1, len(ds) + 1)) and len(ds) >= 126 and all(t["trang"] for t in ds.values())
    assert tap.lay(1)["ke_tiep"] == ds[2]["tieu_de"] and tap.lay(len(ds))["ke_tiep"] == "" and tap.lay(9999) is None
    assert tap.lay(117)["hien_dai"] and not tap.lay(20)["hien_dai"]


def test_tach_muc_bo_muc_tham_khao_ca_muc_con():
    ten = [m["ten"] for m in nguon.tach_muc(WIKI)]
    assert ten == ["", "Background", "Battle", "First phase", "Aftermath", "Documentation"]


def test_chia_nhom_giu_thu_tu_va_gioi_han():
    muc = [{"ten": f"M{i}", "cap": 2, "chu": "Câu dài. " * (40 + 90 * (i % 4))} for i in range(11)]
    g = kich_ban.chia_nhom(muc, 5, 2000)
    assert len(g) == 5 and [t for x in g for t in x["ten"]] == [m["ten"] for m in muc] and all(len(x["chu"]) <= 2600 for x in g)
    assert len(kich_ban.chia_nhom(muc[:2], 5)) == 2


def test_loi_cau_bat_so_la_ten_la_nam_tcn():
    n = tu_lieu()["chu"]
    assert kich_ban.loi_cau("The two armies met at Kadesh in 1274 BC.", n) == ""
    assert "1300" in kich_ban.loi_cau("The two armies met at Kadesh in 1300 BC.", n)
    assert kich_ban.loi_cau("Then the soldiers of Alexander arrived near the city.", n)
    assert kich_ban.loi_cau("According to Wikipedia the two armies met there.", n)
    assert "trước Công nguyên" in kich_ban.loi_cau("There were many chariots in 2500 BC near the city.", n)


def test_cat_bot_giu_mo_dau_va_ket():
    ch = [{"ten": str(i), "cau": ["one two three four five."] * 20} for i in range(4)]
    kich_ban.cat_bot(ch, 250)
    assert len(ch[0]["cau"]) == len(ch[3]["cau"]) == 20 and len(ch[1]["cau"]) == len(ch[2]["cau"]) == 5 + 1


def test_viet_tat_thanh_chu_doc_duoc():
    assert kich_ban._tach_cau("Riwat (2 Ma) is old. It was -20 to -30°C there.") == ["Riwat (2 million years ago) is old.", "It was minus 20 to minus 30 degrees Celsius there."]


def test_loc_cau_bo_cau_lap():
    giu, bo = kich_ban.loc_cau(["The king waited behind the city.", "The king waited behind the city walls."], tu_lieu()["chu"], [])
    assert len(giu) == 1 and len(bo) == 1


def test_loc_cau_bo_sao_rong_tu_loi_thoi_va_trung_y():
    n = "Stone tools from Riwat. " + tu_lieu()["chu"]
    ds = ["Stone tools suggest an early presence near Riwat.", "An early presence near Riwat is suggested by stone tools found there.",
          "Understanding these events helps us appreciate our shared history.", "The army had mongoloid traits in that old report."]
    giu, bo = kich_ban.loc_cau(ds, n, [])
    assert giu == ds[:1] and [b.split(" | ")[0] for b in bo] == ["lặp câu đã kể", "câu sáo rỗng", "từ ngữ lỗi thời"]


CAU = ["The pharaoh marched north with his army.", "Two captured spies told him a clever lie.", "The enemy king was hiding behind the city.", "Suddenly the chariots struck the marching column.",
       "The camp was close to collapse that day.", "Then fresh troops arrived and saved the king.", "In 1274 BC neither side could claim everything.", "Years later both kings chose peace instead.",
       "Their treaty was signed in 1258 BC.", "It showed that words could end a war.", "The Orontes River still flows past the ruins.", "The Hittite chariots numbered 2,500 on that field."]


def llm_gia(dem):
    """Mỗi lần gọi trả câu khác nhau (thêm đuôi khác) để không bị coi là lặp."""
    def f(p):
        dem.append(p)
        duoi = ["before dawn", "under a burning sun", "beside the quiet water", "with great care", "as the dust settled", "far from home", "while scribes watched", "once more"][len(dem) % 8]
        so = int(__import__("re").search(r"about (\d+) words in total", p)[1])
        cau = [f"{c[:-1]}, {duoi}." for c in CAU]
        return {"chapter_title": "The Trap at the River", "sentences": (cau * 3)[:max(4, so // 9)]}
    return f


def test_viet_tap_du_phan_va_moi_cau_dat(cfg, monkeypatch):
    cfg["tap"]["co_short"] = True
    dem = []
    ollama.dat_phan_hoi_gia([llm_gia(dem)] * 60)
    cfg["kich_ban"].update(tu_mo_dau=40, tu_moi_chuong=50, tu_ket=40)
    monkeypatch.setattr(kich_ban, "do_giong", lambda a, b: 1.0 if a == b else 0.0)
    monkeypatch.setattr(kich_ban, "trung_y", lambda a, b: a == b)
    tl = tu_lieu()
    kb = kich_ban.viet_tap(cfg, tap.lay(13), tl)
    assert len(kb["chuong"]) >= 5 and kb["chuong"][-1]["cau"][-1].startswith("Next time") and kb["short"][-1] == cfg["kich_ban"]["cau_moi_short"]
    nguon_ca = "Ramesses II and the Battle of Kadesh\n" + tl["chu"]
    for ch in kb["chuong"]:
        for c in ch["cau"]:
            assert c.startswith("Next time") or kich_ban.loi_cau(c, nguon_ca) == ""
    assert "neutral" not in dem[0]


def test_viet_do_dang_thi_viet_tiep(cfg, tmp_path, monkeypatch):
    dem, f = [], tmp_path / "t.json"
    cfg["kich_ban"].update(tu_mo_dau=40, tu_moi_chuong=50, tu_ket=40)
    monkeypatch.setattr(kich_ban, "do_giong", lambda a, b: 1.0 if a == b else 0.0)
    monkeypatch.setattr(kich_ban, "trung_y", lambda a, b: a == b)
    goc = kich_ban.viet_phan

    def do_dang(*a, **k):
        if len(dem) >= 2:
            raise RuntimeError("mất điện")
        return goc(*a, **k)
    ollama.dat_phan_hoi_gia([llm_gia(dem)] * 60)
    monkeypatch.setattr(kich_ban, "viet_phan", do_dang)
    with pytest.raises(RuntimeError):
        kich_ban.viet_tap(cfg, tap.lay(13), tu_lieu(), None, f)
    monkeypatch.setattr(kich_ban, "viet_phan", goc)
    kb = kich_ban.viet_tap(cfg, tap.lay(13), tu_lieu(), None, f)
    assert len(kb["chuong"]) >= 5 and sum("Write the opening" in p for p in dem) == 1


def test_viet_tap_hong_thi_bao(cfg):
    ollama.dat_phan_hoi_gia([{"sentences": ["Alexander came in 1999 with Napoleon."]}] * 60)
    with pytest.raises(kich_ban.KhongViet):
        kich_ban.viet_tap(cfg, tap.lay(13), tu_lieu())


@pytest.mark.parametrize("cau,nam", [("Around 300,000 years ago, people lived here.", "300,000 years ago"), ("By 1.8 million years ago they left.", "1.8 million years ago"), ("In 1274 BC two armies met.", "1274 BC"),
                                     ("By the 13th century BC it fell.", "13th century BC"), ("In 1945 the war ended.", "1945"), ("In AD 79 it erupted.", "AD 79"),
                                     ("An army of 2,000 men came.", None), ("Ships sailed from 480 ports.", None)])
def test_tim_nam(cau, nam):
    r = dung.tim_nam(cau)
    assert (r[0] if r else None) == nam


def test_tim_dia_danh_khong_nham():
    d = {"Alexandria": (31, 30), "Paris": (48, 2), "Asia": (40, 90), "Kadesh": (34, 36)}
    assert ban_do.tim_dia_danh("They marched toward Kadesh at dawn.", d) == "Kadesh"
    assert ban_do.tim_dia_danh("Prince Paris sailed away.", d) is None and ban_do.tim_dia_danh("All of Asia knew it.", d) is None


def test_ban_do_diem_ghim_trong_khung(tmp_path):
    mau = {"nen": [13, 38, 42], "nhan": [255, 150, 104]}
    for lat, lon in ((34, 36), (-41, 174), (64, -150), (21, 105)):
        p, (x, y) = ban_do.ve(lat, lon, 480, 270, mau, tmp_path / "a.png", k=1)
        W, H = Image.open(p).size
        assert W * .1 < x < W * .9 and H * .1 < y < H * .9


def anh_gia(d: Path, n=4):
    ra = []
    for i, tu in enumerate(({"chariot", "battle"}, {"treaty", "tablet"}, {"pharaoh", "statue"}, {"river", "orontes"})[:n]):
        p = d / f"{i}.jpg"
        Image.linear_gradient("L").resize((1600, 1000 + i)).convert("RGB").save(p)
        ra.append({"file": p, "tu": tu, "tieu_de": str(i)})
    return ra


def test_chon_anh_khop_cau(tmp_path):
    a = anh_gia(tmp_path)
    assert hinh.chon_anh("The chariots struck first.", a, {}, None)[0] == 0 and hinh.chon_anh("They signed a treaty.", a, {}, None)[0] == 1
    assert hinh.chon_anh("The chariots struck first.", a, {0: 3}, None)[0] != 0


def test_tap_viet_nam_duoc_bu_anh():
    assert [n for n in (10, 33, 58, 85, 90) if not hinh.la_viet_nam(tap.lay(n))] == []
    assert [n for n in (1, 13, 49, 70, 87, 113) if hinh.la_viet_nam(tap.lay(n))] == []
    assert "Cham sculpture" in hinh.truy_van(tap.lay(58), []) and not hinh.hop_le({"tieu_de": "Đường Bạch Đằng ra sân bay", "mo_ta": "", "rong": 2000, "cao": 1500}, {"bạch"})


def test_hop_le_loai_ban_do_phan_cam_va_lac_de():
    a = lambda t, m="", r=1600, c=1000: {"tieu_de": t, "mo_ta": m, "rong": r, "cao": c}
    cd = {"kadesh", "ramesse"}
    assert hinh.hop_le(a("Ramesses II at Kadesh.jpg"), cd) and not hinh.hop_le(a("Map of Kadesh.png"), cd)
    assert not hinh.hop_le(a("Cave of Kadesh"), {"cave", "lascaux"}, so_tu_can=2)
    assert not hinh.hop_le(a("Kadesh.jpg", r=600, c=400), cd) and not hinh.hop_le(a("Sunset in Paris.jpg"), cd)
    assert not hinh.hop_le(a("Kadesh massacre victims.jpg"), cd) and not hinh.hop_le(a("The Prophet Muhammad at Kadesh.jpg"), cd)


def kb_gia():
    return {"chuong": [{"ten": "Ramesses II and the Battle of Kadesh", "cau": ["A young king rides into a trap.", "The chariots are already moving."]},
                       {"ten": "The Trap", "cau": ["In 1274 BC he marched toward Kadesh with his whole army.", "The king had 2,500 chariots waiting.", "They signed a treaty much later in 1258 BC."]},
                       {"ten": "Why It Still Matters", "cau": ["People still study that treaty.", "Next time, in World History in Order: Drums."]}],
            "short": ["What if a king rode into a trap?", "The chariots were waiting near the river.", "The full story is on our channel."], "so_tu": 60}


def test_ke_hoach_moi_cau_mot_canh(tmp_path, cfg):
    kb = kb_gia()
    ch = dung.ke_hoach(kb["chuong"], anh_gia(tmp_path), tu_lieu()["dia_danh"], "dai", tmp_path / "h", cfg)
    assert [c["cau"][0] for c in ch] == [c for x in kb["chuong"] for c in x["cau"]]
    loai = [c["dong"]["loai"] if "dong" in c else "anh" for c in ch]
    assert loai[0] == loai[2] == loai[5] == "mo_dau" and "so_lieu" in loai and "moc_nam" in loai
    m = next(c["dong"] for c in ch if c.get("dong", {}).get("loai") == "moc_nam")
    assert m["cac"] == ["1274 BC", "1258 BC"] and m["cac"][m["vi_tri"]] == m["nam"]


def test_dung_that_ca_hai_khung(tmp_path, cfg, can_kokoro):
    cfg["video"]["fps"] = 10
    cfg["kich_ban"]["giay_short_toi_thieu"] = 5
    t, kb, a = tap.lay(13), kb_gia(), anh_gia(tmp_path)
    d = dung.dung_dai(cfg, t, kb, a, tu_lieu()["dia_danh"], tmp_path)
    s = dung.dung_short(cfg, t, kb, a, tu_lieu()["dia_danh"], tmp_path)
    for x in (d, s):
        assert kiem_hinh.kiem_video(x["video"])["loi"] == []
    assert [m[1] for m in d["moc"]] == [c["ten"] for c in kb["chuong"]] and d["moc"][0][0] == 0.0
    assert dung.tao_thumbnail(cfg, t, a, tmp_path / "t.jpg").exists() and dung.tao_thumbnail(cfg, t, [], tmp_path / "t2.jpg").exists()


def test_mo_ta(cfg):
    t = tap.lay(13)
    v = mo_ta.mo_ta_dai(cfg, t, kb_gia(), [(0, "A"), (4, "quá sát"), (60, "The Trap"), (700, "Why")])
    assert "0:00 Introduction" in v and "1:00 The Trap" in v and "quá sát" not in v and "Next episode" in v and "wikipedia" not in v.lower()
    assert all(len(mo_ta.tieu_de_dai(cfg, tap.lay(i))) <= 100 for i in tap.danh_sach())
    assert all(2 <= len(dung.chu_thumbnail(x["tieu_de"])) and len(dung.chu_thumbnail(x["tieu_de"]).split()) <= 6 for x in tap.danh_sach().values())


@pytest.fixture
def lam_gia(monkeypatch, cfg):
    goi = []

    def lam(cfg, so, thu_muc, nhuong=None, **k):
        goi.append(so)
        if so in lam.hong:
            raise kich_ban.KhongViet("thử")
        thu_muc.mkdir(parents=True, exist_ok=True)
        for x in ("dai.mp4", "short.mp4", "thumbnail.jpg"):
            (thu_muc / x).write_bytes(b"x")
        return {"tap": tap.lay(so), "kb": kb_gia(), "so_anh": 3, "thumbnail": thu_muc / "thumbnail.jpg",
                "dai": {"video": thu_muc / "dai.mp4", "thoi_luong": 650, "moc": [(0, "A")]},
                **({"short": {"video": thu_muc / "short.mp4", "thoi_luong": 40}} if k.get("co_short", True) else {})}
    lam.hong, lam.goi = set(), goi
    monkeypatch.setattr(kenh, "lam_tap", lam)
    monkeypatch.setattr(kenh.khoa, "ha_uu_tien_tien_trinh", lambda: {})
    cfg["chung"]["dung_luong_toi_thieu_gb"] = 0
    return lam


def test_dung_nen_hai_tap_moi_ngay_dung_gio_new_york(cfg, lam_gia):
    bay = datetime(2026, 12, 17, 21, 0, tzinfo=VN)
    tt = trang_thai.mo(cfg)
    assert kenh.dung_nen(cfg, bay, nhuong=lambda: True) == [1, 2, 3]
    for x in tt.hang_doi():                       # đã tải lên và hẹn giờ vẫn phải tính là có sẵn
        tt.doi_trang_thai(x["id"], "da_dang", video_id="v")
    assert kenh.dung_nen(cfg, bay, nhuong=lambda: True) == [4] and kenh.dung_nen(cfg, bay, nhuong=lambda: True) == []
    h = {x["meta"]["tap"]: x["gio_dang"] for x in tt.hang_doi()}
    # 14:30 New York ngày 17, rồi 08:30 và 14:30 ngày 18, 08:30 ngày 19
    assert h == {1: "2026-12-17T19:30:00Z", 2: "2026-12-18T13:30:00Z", 3: "2026-12-18T19:30:00Z", 4: "2026-12-19T13:30:00Z"}
    assert not any(x["loai"] == "short" for x in tt.hang_doi())


def test_bat_short_van_chay(cfg, lam_gia):
    cfg["youtube"].update(gio_dang=["07:00"], mui_gio="Asia/Ho_Chi_Minh")
    cfg["tap"].update(co_short=True, tap_moi_dem=2)
    bay = datetime(2026, 12, 17, 21, 0, tzinfo=VN)
    assert kenh.dung_nen(cfg, bay, nhuong=lambda: True) == [1, 2]
    h = {(x["loai"], x["meta"]["tap"]): x["gio_dang"] for x in trang_thai.mo(cfg).hang_doi()}
    assert h[("tap_dai", 1)] == "2026-12-18T00:00:00Z" and h[("tap_dai", 2)] == "2026-12-19T00:00:00Z"     # 07:00 giờ VN
    assert h[("short", 1)] == "2026-12-18T12:00:00Z"                                                      # 19:00 cùng ngày
    assert kenh.dung_nen(cfg, bay, nhuong=lambda: True) == [] and lam_gia.goi == [1, 2]                    # đủ rồi thì nghỉ


def test_tap_hong_ba_dem_thi_bo_qua(cfg, lam_gia):
    lam_gia.hong = {1}
    bay = datetime(2026, 12, 17, 21, 0, tzinfo=VN)
    tt = trang_thai.mo(cfg)
    assert kenh.dung_nen(cfg, bay, nhuong=lambda: True) == [] and tt.lay_tien_do("tap")["tap"] == 0
    cfg["tap"]["tap_moi_dem"] = 2
    kenh.dung_nen(cfg, bay, nhuong=lambda: True)
    assert kenh.dung_nen(cfg, bay, nhuong=lambda: True) == [2]
    assert tt.lay_tien_do("tap") == {"tap": 2, "meta": {"bo_qua": [1]}} and lam_gia.goi == [1, 1, 1, 2]


def test_het_danh_sach_thi_dung(cfg, lam_gia):
    trang_thai.mo(cfg).dat_tien_do("tap", len(tap.danh_sach()))
    assert kenh.dung_nen(cfg, nhuong=lambda: True) == []


def test_dang_ky_va_lich():
    assert dang_ky.da_cai("lich_su") and dang_ky.nap("lich_su") is kenh
    dv = lich.sinh_don_vi(cau_hinh.doc("kenh_lich_su"))
    assert not any("san-tin" in x for x in dv) and any("dung-nen.timer" in x for x in dv)
    assert any("21:00" in v for k, v in dv.items() if k.endswith("dung-nen.timer"))
