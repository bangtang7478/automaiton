import json
from datetime import datetime, timedelta, timezone

import cv2
import pytest

from kenh_chung import cau_hinh, dang_ky, do_hoa_dong, kiem_hinh, lich, ollama, trang_thai
from kenh_tin_cong_nghe import canh, dung_ban, kenh, kich_ban, loc_tin, nguon

BAY = datetime(2026, 12, 17, 10, 0, tzinfo=timezone.utc)


def bai(nguon_, tieu_de, gio=2, nhom="bao", tom_tat="", url=None):
    return {"nguon": nguon_, "nhom": nhom, "tieu_de": tieu_de, "tom_tat": tom_tat, "url": url or f"https://x.test/{nguon_}/{abs(hash(tieu_de))}",
            "ngay": (BAY - timedelta(hours=gio)).strftime("%Y-%m-%dT%H:%M:%SZ")}


TIKTOK = [bai("Engadget", "TikTok fined $2 billion by the EU over its 'addictive design'", 5), bai("The Verge", "TikTok hit with record $1.6 billion EU fine over ‘addictive’ design", 4),
          bai("BBC", "TikTok fined €1.9bn and told to stop 'addictive features'", 3), bai("TechCrunch", "TikTok fined $2B by EU over harmful impact of its ‘addictive design’", 2)]
GOOGLE = [bai("BleepingComputer", "FTC seeks $1 billion Google settlement over children’s Gemini privacy", 6), bai("The Register", "Google coughs up $1B payout after switching Gemini on for kids", 3)]
LE = [bai("TechCrunch", "Cognition acquires Zellic, its second cyber acquisition in as many months", 1), bai("OpenAI", "Introducing a new voice model for ChatGPT", 1, "hang")]


# ------------------------------------------------ lọc, gom, quy tắc nguồn
@pytest.mark.parametrize("td,bo", [("Home Depot Promo Codes: 30% Off in December 2026", True), ("Honor Magic9 Pro Max review: A powerful flagship phone", True),
                                   ("The best laptops for students you can buy", True), ("Nvidia CEO admitted to more affairs involving women", True),
                                   ("GTA VI had the biggest game launch in US history", True), ("Google is limiting Search results for users who aren’t signed in", False),
                                   ("Hostelworld data breach exposes guest bookings, contact details", False), ("Why is the world so worried about rare earth chips?", True)])
def test_loc_tin(td, bo):
    assert bool(loc_tin.ly_do_bo(bai("X", td))) is bo


def test_gom_cung_chuyen_du_tieu_de_khac_nhau():
    cum = loc_tin.gom_cum(TIKTOK + GOOGLE + LE)
    assert sorted(len(c) for c in cum) == [1, 1, 2, 4]


def test_bao_phai_co_hai_nguon_hang_thi_mot():
    assert loc_tin.dat_quy_tac_nguon(TIKTOK) and loc_tin.dat_quy_tac_nguon(LE[1:]) and not loc_tin.dat_quy_tac_nguon(LE[:1])
    assert not loc_tin.dat_quy_tac_nguon([bai("Wired", "TikTok a"), bai("Wired", "TikTok b")])            # hai bài cùng một báo không tính là hai nguồn


def test_chuyen_nhieu_bao_dua_diem_cao_hon_lo_hong_may_chu():
    loi = [bai("SecurityWeek", "Code Execution Flaw in Cisco Firewalls Exploited in Attacks"), bai("The Hacker News", "Cisco firewalls RCE flaw exploited")]
    assert loc_tin.cham_diem(TIKTOK, BAY)[0] > 9 > loc_tin.cham_diem(loi, BAY)[0]


def test_da_dang_hang_va_mang():
    ds = [{"tieu_de": f"Google thing {i}", "mang": "AI"} for i in range(4)] + [{"tieu_de": f"Hackers {i}", "mang": "SECURITY"} for i in range(4)] + [{"tieu_de": "Tesla", "mang": "TECH"}]
    r = loc_tin.chon_da_dang(ds, 5)
    assert [x["tieu_de"] for x in r[:5]] == ["Google thing 0", "Google thing 1", "Hackers 0", "Hackers 1", "Tesla"]


def test_nguon_chet_khong_hong_ca_luot(cfg, monkeypatch):
    def doc(cfg, n, gio, bay):
        if n["ten"] == "B":
            raise OSError("chết")
        return [bai(n["ten"], "Cùng tiêu đề", url="https://a.test/1?utm=x"), bai(n["ten"], "Cùng tiêu đề", url="https://a.test/1")]
    monkeypatch.setattr(nguon, "_doc_mot", doc)
    assert len(nguon.thu_thap(cfg, BAY, [{"ten": "A"}, {"ten": "B"}])) == 1


# ------------------------------------------------ kịch bản
VB = ("The European Commission fined TikTok 2 billion dollars on Thursday over design features that it says keep young users scrolling. "
      "The company has 60 days to change autoplay and notifications. TikTok said it disagrees with the decision and plans to appeal. ") * 4


def kb_tot(**k):
    return {"title": "TikTok fined $2 billion over addictive design", "thumb_words": "TikTok fined", "key_number": "$2 billion", "hook": ["Europe just handed TikTok a very large bill."],
            "what_happened": ["The European Commission says the app was built to keep young people hooked.", "The penalty is 2 billion dollars.", "TikTok says it will appeal.", "It now has 60 days to act."],
            "context": ["Autoplay means the next clip starts without a tap.", "Notifications pull people back during the day.", "Regulators looked at how those two work together."],
            "why_it_matters": ["If you use the app in Europe, your feed may soon pause more often.", "You can already turn off notifications in your settings.", "If you have kids, you might want to look at those options tonight."],
            "what_next": ["The appeal could take a long time.", "Until then, the deadline still stands for the company."], **k}


def test_kich_ban_dat_ngay(cfg):
    ollama.dat_phan_hoi_gia([kb_tot()])
    kb = kich_ban.viet_muc(cfg, TIKTOK[0], VB, 125, kich_ban.MO_DAU[0], "short")
    assert kb and [c for m in kich_ban.MUC for c in kb[m]][-1].startswith("Until then")


def test_chi_sua_cau_bi_chep_va_bo_cau_sai_so(cfg):
    chep = "The European Commission fined TikTok 2 billion dollars on Thursday over design."
    kb = kb_tot(what_happened=["The European Commission says the app was built to keep young people hooked.", chep, "It also paid 77 million users."])
    ollama.dat_phan_hoi_gia([kb, {"sentences": ["TikTok now gets 60 days for a redesign of both tools."]}])
    ra = kich_ban.viet_muc(cfg, TIKTOK[0], VB, 125, kich_ban.MO_DAU[0], "short")
    assert ra["what_happened"] == [kb["what_happened"][0], "TikTok now gets 60 days for a redesign of both tools."]


def test_don_tieu_de_khong_bo_oan(cfg):
    vb = "Police recovered more than $200 million worth of Nvidia chips. Quest headsets show 3D movies from Peacock. The exploit allowed code execution."
    kb = kich_ban._chuan(kb_tot(title="Cops Recovered Nvidia Chips Worth $200M", thumb_words="Spy Games", key_number="$200M", hook=["Police found $200M worth of chips."],
                                what_happened=["Quest headsets get 3D movies."]))
    kb = kich_ban.don_tieu_de(kb, vb)
    assert kb["title"] == "Cops recovered Nvidia chips worth $200 million" and kb["hook"] == ["Police found $200 million worth of chips."]
    assert not kich_ban._do_du_kien([kb["title"], kb["hook"][0], kb["what_happened"][0]], vb)
    assert kich_ban._do_du_kien(["Police found $300 million worth of chips."], vb) and kich_ban._do_du_kien(["Samsung joined."], vb)
    assert kich_ban.don_tieu_de({**kb, "title": "Samsung chips recovered"}, vb)["title"] == "Quest headsets get 3D movies"


def test_cao_buoc_khong_thanh_ket_toi(cfg):
    tin = {"tieu_de": "FTC seeks $1 billion Google settlement over children's Gemini privacy"}
    vb = "The FTC is seeking a $1 billion settlement with Google over charges that it violated COPPA. The FTC alleges Google ignored warnings. "
    assert kich_ban.chua_phan_xu(tin, vb) and not kich_ban.chua_phan_xu({"tieu_de": "TikTok fined $2B by EU"}, VB)
    for xau in ("Google's chatbot got a big fine.", "Google ignored this and faced a huge penalty.", "It was on by default, breaking COPPA rules."):
        assert kich_ban.cau_ket_toi(xau)
    for tot in ("The FTC alleges Google ignored warnings.", "The FTC wants a 1 billion dollar penalty.", "Parents would get a switch."):
        assert not kich_ban.cau_ket_toi(tot)
    kb = kich_ban._chuan(kb_tot(context=["COPPA says parents must agree. Google ignored this."], thumb_words="Google, FTC, children"))
    assert kb["context"] == ["COPPA says parents must agree.", "Google ignored this."] and kb["thumb_words"] == ""
    ollama.dat_phan_hoi_gia([{"sentences": ["The FTC alleges that Google ignored this."]}])
    assert kich_ban.sua_tung_cau(cfg, {**kb_tot(), "hook": ["Google ignored this."]}, vb, (), True)["hook"] == ["The FTC alleges that Google ignored this."]


@pytest.mark.parametrize("sua,loi", [
    ({"hook": ["The European Commission fined TikTok 2 billion dollars on Thursday over design."]}, "word for word"),
    ({"hook": ["This is a game-changing fine for TikTok."]}, "hype"),
    ({"hook": ["TechCrunch has the story of a very large bill."]}, "Do not mention"),
    ({"why_it_matters": ["Users may see more pauses."]}, "word you")])
def test_loi_van_bi_tra_lai(sua, loi):
    assert loi in kich_ban.loi_van(kb_tot(**sua), TIKTOK[0], VB)


def test_tin_chua_chac_phai_giu_muc_do():
    t = bai("X", "Apple reportedly plans a foldable iPhone")
    kb = kb_tot(title="Apple makes a foldable iPhone", hook=["Apple has a folding phone."], what_happened=["It has a big screen."])
    assert "settled fact" in kich_ban.loi_van(kb, t, VB)


def test_hai_lan_sai_du_kien_thi_bo(cfg):
    ollama.dat_phan_hoi_gia([kb_tot(what_happened=["Elon Musk paid 900 million dollars."])] * 5)
    assert kich_ban.viet_muc(cfg, TIKTOK[0], VB, 125, "", "short") is None


# ------------------------------------------------ cảnh
@pytest.mark.parametrize("cau,loai", [("The share rose from 20% to 35% in a year.", "so_sanh"), ("Hackers moved from one server to the next.", "mang"),
                                      ("The new chips go into large data centers.", "chip"), ("Ask the chatbot a question and it answers.", "cua_so"), ("It paid $2 billion to settle.", "so_lieu"),
                                      ("Nobody expected that.", "cau_lon")])
def test_canh_khop_cau(cau, loai):
    assert canh.canh_cho_cau(cau, [], [])["loai"] == loai


def test_so_sanh_khong_bia():
    assert canh.tim_so_sanh("It ran from 2019 to 2024.") is None and canh.tim_so_sanh("It grew from 5 users to 3 countries.") is None
    assert canh.tim_so_sanh("Revenue hit $3 billion, up from $900 million.")[0][1:] == ["$900 million", 9e8]


@pytest.mark.parametrize("khung", ["dai", "short"])
@pytest.mark.parametrize("spec", [{"loai": "cua_so", "kieu": "chat"}, {"loai": "cua_so", "kieu": "ma"}, {"loai": "cua_so", "kieu": "web"}, {"loai": "tac_dong", "hinh": "khoa"}, {"loai": "chip"},
                                  {"loai": "mang", "canh_bao": True}, {"loai": "so_sanh", "cot": [["Before", "20%", 20], ["Now", "35%", 35]]}])
def test_ve_du_moi_thoi_diem(cfg, khung, spec):
    tg = [{"text": "If your child has an account, check the settings tonight.", "start": 0.1, "end": 3.5}]
    x = do_hoa_dong.tao_canh({**spec, "nen": "luoi"}, 0.0, 4.0, khung, cfg, tg, {}, str(cau_hinh.duong_font(cfg)))
    nen = x.nen.khung(2.0).copy()
    for t in (0.0, 0.3, 2.0, 3.9, 4.0):
        f = x.khung_hinh(t)
        assert f.shape == ((1080, 1920, 3) if khung == "dai" else (1920, 1080, 3))
    assert cv2.absdiff(x.khung_hinh(2.0), nen).mean() > 1


def test_hinh_net_moi_deu_ton_tai():
    assert all(h in do_hoa_dong.HINH for h, _ in canh.TU_HINH)


def test_canh_cua_tin_moi_cau_mot_canh_va_co_phan_cho_nguoi_xem():
    kb = kb_tot()
    cs = dung_ban.canh_cua_tin(kb, "TECH", "TECH NEWS", them_cau=["Follow."])
    assert [c["cau"][0] for c in cs] == kich_ban.cau_cua(kb) + ["Follow."]
    loai = [c["dong"]["loai"] for c in cs]
    assert loai[0] == "mo_dau" and "tac_dong" in loai and loai.count("mo_dau") == 1


# ------------------------------------------------ luồng
@pytest.fixture
def luong(cfg, tmp_path, monkeypatch):
    cfg["chung"]["dung_luong_toi_thieu_gb"] = 0
    f = tmp_path / "v.mp4"
    f.write_bytes(b"x")
    gia = {"video": f, "tieu_de": "T", "mo_ta": "M", "the": ["a"], "thumbnail": f, "thoi_luong": 50.0}
    goi = []
    monkeypatch.setattr(kenh, "tao_short", lambda cfg, t, *a, **k: goi.append(t["tieu_de"]) or (None if t["tieu_de"] in goi_loi else dict(gia)))
    goi_loi = set()
    return goi, goi_loi, gia


def kho_mau():
    return {"bai": TIKTOK + GOOGLE + LE, "chuyen": []}


GIO = datetime(2026, 12, 17, 19, 0, tzinfo=timezone.utc)          # 14:00 New York


def test_short_hen_dung_khung_gio_new_york(cfg, luong):
    tt = trang_thai.mo(cfg)
    assert kenh.khung_short(cfg, tt, datetime(2026, 12, 17, 15, 0, tzinfo=timezone.utc)) is None      # 10:00: còn sớm, chưa làm
    ra = []
    for phut in (0, 80, 170, 260):
        g = kenh.khung_short(cfg, tt, GIO + timedelta(minutes=phut))
        ra.append(g and g.strftime("%d %H:%M"))
        if g:
            tt.them_hang_doi("x.mp4", g, loai="short")
    assert ra == ["17 16:45", "17 18:15", "17 19:45", None]
    he = kenh.khung_short(cfg, tt, datetime(2027, 7, 1, 18, 0, tzinfo=timezone.utc))
    assert he.astimezone(timezone.utc).strftime("%H:%M") == "20:45"                                  # mùa hè vẫn 16:45 New York


def test_short_moi_luot_mot_cai_khong_ke_lai(cfg, luong):
    goi, _, _ = luong
    tt, kho = trang_thai.mo(cfg), kho_mau()
    for _ in range(4):
        kenh.lam_short_nong(cfg, tt, kho, kenh.ung_vien(cfg, kho, BAY), bay_gio=GIO)
    assert len(goi) == len(set(goi)) and len(tt.hang_doi()) == len(goi) >= 1
    kho["bai"].append(bai("Wired", "TikTok Hit With Record $2 Billion Fine for Addictive Design", 1))          # báo khác đăng lại, tiêu đề khác
    truoc = len(goi)
    kenh.lam_short_nong(cfg, tt, kho, kenh.ung_vien(cfg, kho, BAY), bay_gio=GIO)
    assert len(goi) == truoc


def test_short_hong_thi_chuyen_tin_ke(cfg, luong):
    goi, loi, _ = luong
    cfg["tin"]["diem_short"] = 1
    tt, kho = trang_thai.mo(cfg), kho_mau()
    dau = kenh.ung_vien(cfg, kho, BAY)[0]["tieu_de"]
    loi.add(dau)
    assert kenh.lam_short_nong(cfg, tt, kho, kenh.ung_vien(cfg, kho, BAY), bay_gio=GIO) == 1 and goi[0] == dau and len(goi) == 2


def test_toi_da_3_short_moi_ngay(cfg, luong):
    tt, kho = trang_thai.mo(cfg), kho_mau()
    tt.dat_tien_do("short_ngay", 3, {"ngay": kenh._ngay(cfg, GIO)})
    assert kenh.lam_short_nong(cfg, tt, kho, kenh.ung_vien(cfg, kho, BAY), bay_gio=GIO) == 0


def test_tin_da_lam_short_van_vao_ban_tong_hop_nhung_chi_mot_lan(cfg):
    kho = kho_mau()
    t = kenh.ung_vien(cfg, kho, BAY)[0]
    kenh.danh_dau(kho, t, "short")
    assert t["tieu_de"] in [x["tieu_de"] for x in kenh.chon_ban_tin(cfg, kenh.ung_vien(cfg, kho, BAY))]
    kenh.danh_dau(kho, t, "ban_tin")
    assert len(kho["chuyen"]) == 1 and t["tieu_de"] not in [x["tieu_de"] for x in kenh.chon_ban_tin(cfg, kenh.ung_vien(cfg, kho, BAY))]


def test_it_tin_thi_moi_tin_sau_hon(cfg):
    assert kenh.so_tu_moi_tin(cfg, 5) == 215 < kenh.so_tu_moi_tin(cfg, 3) < kenh.so_tu_moi_tin(cfg, 2) == 420


def test_kho_don_bai_cu_va_chuyen_qua_7_ngay(cfg):
    kho = {"bai": [bai("A", "Google old thing goes here", 50)], "chuyen": [{"tieu_de": "x", "ngay": "2026-12-01T00:00:00Z", "url": []}]}
    assert kenh.cap_nhat_kho(cfg, kho, BAY, TIKTOK + TIKTOK[:1]) >= 4 and len(kho["chuyen"]) == 0 and all("old thing" not in b["tieu_de"] for b in kho["bai"])
    kenh.ghi_kho(cfg, kho)
    assert kenh.doc_kho(cfg)["bai"] == json.loads(json.dumps(kho["bai"]))


def test_khong_doc_duoc_hai_bao_thi_bo(cfg, monkeypatch):
    t = kenh.ung_vien(cfg, {"bai": TIKTOK, "chuyen": []}, BAY)[0]
    monkeypatch.setattr(nguon, "lay_van_ban", lambda x, cfg: "Dài. " * 900 if x["nguon"] == "BBC" else "ngắn")
    assert not kenh.doc_bai(cfg, t)


def test_ban_tong_hop_hen_08h15_new_york_va_thay_tin_hong(cfg, luong, monkeypatch, tmp_path):
    _, _, gia = luong
    monkeypatch.setattr(kenh, "doc_bai", lambda cfg, t: t.setdefault("van_ban", VB) and True)
    monkeypatch.setattr(kenh.khoa, "ha_uu_tien_tien_trinh", lambda: {})
    monkeypatch.setattr(kenh.khoa, "nhuong_uu_tien", lambda: True)
    monkeypatch.setattr(kenh, "cap_nhat_kho", lambda cfg, kho, *a: 0)
    monkeypatch.setattr(kenh, "ung_vien", lambda cfg, kho, *a, g=kenh.ung_vien: g(cfg, kho, BAY))
    viet = []
    monkeypatch.setattr(kich_ban, "viet_muc", lambda cfg, t, *a, **k: viet.append(t["tieu_de"]) or (None if len(viet) == 1 else kb_tot()))
    monkeypatch.setattr(kich_ban, "viet_khung_ban_tin", lambda *a: None)                # mô hình viết hỏng lời chào: dùng bản dự phòng
    monkeypatch.setattr(dung_ban, "lam_ban_tin", lambda cfg, muc, khung, *a: {**gia, "so": len(muc), "khung": khung})
    kho = kho_mau()
    kho["bai"].append(bai("Google", "Gemini Live gets a faster voice model today", 1, "hang"))
    cfg["tin"]["diem_ban_tin"] = -5
    kenh.ghi_kho(cfg, kho)
    kenh.dung_nen(cfg)
    h = trang_thai.mo(cfg).hang_doi()
    assert len(h) == 1 and h[0]["loai"] == "ban_tin" and h[0]["gio_dang"][10:] in ("T13:15:00Z", "T12:15:00Z")      # 08:15 New York, đông hoặc hè
    assert h[0]["meta"]["so_tin"] == len(viet) - 1 >= 2
    assert sum(1 for c in kenh.doc_kho(cfg)["chuyen"] if c.get("ban_tin")) == len(viet) - 1


def test_dung_that_short_va_ban_tong_hop(cfg, tmp_path, can_kokoro):
    cfg["video"]["fps"] = 10
    t = {**TIKTOK[0], "mang": "TECH", "diem": 9, "cum": TIKTOK}
    s = dung_ban.lam_short(cfg, t, kb_tot(), tmp_path)
    assert kiem_hinh.kiem_video(s["video"])["loi"] == [] and 20 < s["thoi_luong"] <= 60
    d = dung_ban.lam_ban_tin(cfg, [{"tin": t, "kb": kb_tot()}, {"tin": t, "kb": kb_tot(title="Second story about chips")}], kich_ban.khung_du_phong(cfg, "December 17", 2), tmp_path, BAY)
    assert kiem_hinh.kiem_video(d["video"])["loi"] == [] and len(d["moc"]) == 3 and "Tech News" in d["tieu_de"] and "CHAPTERS" in d["mo_ta"]


def test_dang_ky_lich():
    assert dang_ky.nap("tin_cong_nghe") is kenh
    dv = lich.sinh_don_vi(cau_hinh.doc("kenh_tin_cong_nghe"))
    assert any("san-tin.timer" in k for k in dv) and any("03:00:00 America/New_York" in v for k, v in dv.items() if k.endswith("dung-nen.timer"))


def test_dang_ngay_trong_gio_nguoi_xem_va_gian_cach(cfg, luong):
    goi, _, _ = luong
    cfg["tin"]["dang_ngay"] = True
    tt, kho = trang_thai.mo(cfg), kho_mau()
    dem = datetime(2026, 12, 17, 8, 0, tzinfo=timezone.utc)                        # 03:00 New York: không đăng
    assert kenh.lam_short_nong(cfg, tt, kho, kenh.ung_vien(cfg, kho, BAY), bay_gio=dem) == 0
    assert kenh.lam_short_nong(cfg, tt, kho, kenh.ung_vien(cfg, kho, BAY), bay_gio=GIO) == 1
    h = tt.hang_doi()[-1]
    assert h["gio_dang"] in (None, "")                                              # đăng công khai ngay
    assert kenh.lam_short_nong(cfg, tt, kho, kenh.ung_vien(cfg, kho, BAY), bay_gio=GIO + timedelta(minutes=30)) == 0


def test_cho_tin_mot_bao():
    from kenh_tin_cong_nghe import loc_tin
    cum = [{"nguon": "Wired", "nhom": "bao", "tieu_de": "x", "url": "u", "ngay": "2026-12-21T10:00:00Z"}]
    assert not loc_tin.dat_quy_tac_nguon(cum)
    assert loc_tin.dat_quy_tac_nguon(cum, True)


def test_short_khoang_90_giay():
    c = cau_hinh.doc("kenh_tin_cong_nghe")["short"]
    assert c["tu_toi_thieu"] <= c["tu_muc_tieu"] <= c["tu_toi_da"] and 85 <= c["giay_toi_da"] <= 120
