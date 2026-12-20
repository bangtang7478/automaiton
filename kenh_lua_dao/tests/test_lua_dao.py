import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from PIL import Image

from kenh_chung import cau_hinh, dang_ky, lich, ollama, trang_thai
from kenh_lua_dao import canh, dung_ban, kenh, kich_ban, nguon

BAY = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
GOC = Path(kenh.__file__).parent
MAU = json.loads((GOC / "kich_ban_mau.json").read_text("utf-8"))

NGUON_TXT = ("Scammers send text messages that claim you owe money for unpaid tolls. The message says to pay quickly to avoid a late fee. "
             "The link is created to impersonate a real toll service, and the page asks for your card details. "
             "Do not click the link. Check your toll account through its official website. Delete the text and report it. "
             "If you shared card details, contact your bank or card company right away. ") * 3


def bai(nguon_, tieu_de, gio=2, nhom="ftc", url=None):
    return {"nguon": nguon_, "nhom": nhom, "tieu_de": tieu_de, "tom_tat": "", "url": url or f"https://x.test/{nhom}/{abs(hash(tieu_de))}",
            "ngay": (BAY - timedelta(hours=gio)).strftime("%Y-%m-%dT%H:%M:%SZ")}


# ------------------------------------------------ chủ đề dự phòng
def test_chu_de_du_150_co_url_chinh_thong():
    ds = json.loads((GOC / "chu_de.json").read_text("utf-8"))
    assert len(ds) >= 150
    assert len({x["id"] for x in ds}) == len(ds)
    assert len({x["ten"].lower() for x in ds}) == len(ds)
    ok = ("consumer.ftc.gov", "www.ftc.gov", "www.ic3.gov", "www.fbi.gov", "www.cisa.gov", "www.consumerfinance.gov")
    for x in ds:
        assert 1 <= len(x["nguon"]) <= 2 and x["kenh"] in kich_ban.KENH_TIN
        for u in x["nguon"]:
            p = urlsplit(u)
            assert p.scheme == "https" and p.netloc in ok and len(p.path) > 5, u
    assert {"texts", "calls", "email", "romance", "investment", "family"} <= {x["nhom"] for x in ds}
    ten = " ".join(x["ten"].lower() for x in ds)
    for tu in ("toll", "job", "grandparent", "tech support", "qr code", "crypto", "romance"):
        assert tu in ten


def test_chu_de_xen_ke_nhom():
    ds = kenh.ds_chu_de()
    assert len(ds) >= 150 and ds[0]["nhom"] != ds[1]["nhom"] and ds[1]["nhom"] != ds[2]["nhom"]


# ------------------------------------------------ nguồn, RSS
FEED_FTC = """<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>
<item><title>That text about an overdue toll is probably a scam</title>
<link>https://consumer.ftc.gov/%3Ca%20href%3D%22https%3A//consumer.ftc.gov/consumer-alerts/2026/12/toll-scam%22%20hreflang%3D%22en%22%3Eview%3C/a%3E</link>
<description>Scammers send fake texts.</description><pubDate>Thu, 17 Dec 2026 12:00:00 +0000</pubDate></item>
<item><title>FTC alleges Klarna made misleading claims</title><link>https://consumer.ftc.gov/consumer-alerts/2026/12/klarna</link>
<description>x</description><pubDate>Thu, 17 Dec 2026 11:00:00 +0000</pubDate></item></channel></rss>"""


class Tra:
    def __init__(self, noi_dung, ma=200):
        self.content, self.status_code, self.text = noi_dung.encode(), ma, noi_dung

    def raise_for_status(self):
        if self.status_code >= 400:
            raise OSError(f"HTTP {self.status_code}")


def test_lam_sach_link_ftc():
    u = "https://consumer.ftc.gov/%3Ca%20href%3D%22https%3A//consumer.ftc.gov/consumer-alerts/2026/12/x%22%20hreflang%3D%22en%22%3Eview%3C/a%3E"
    assert nguon._sach_url(u) == "https://consumer.ftc.gov/consumer-alerts/2026/12/x"
    assert nguon._sach_url("https://www.ic3.gov/PSA/2026/PSA261217") == "https://www.ic3.gov/PSA/2026/PSA261217"


def test_doc_feed_ftc_lam_sach_va_loc(cfg, monkeypatch):
    monkeypatch.setattr(nguon.requests, "get", lambda *a, **k: Tra(FEED_FTC))
    ds = nguon._doc_mot(cfg, nguon.NGUON_RSS[0], 72, datetime(2026, 12, 18, 0, 0, tzinfo=timezone.utc))
    assert [t["url"] for t in ds] == ["https://consumer.ftc.gov/consumer-alerts/2026/12/toll-scam"]      # tin Klarna (vụ kiện) bị loại


@pytest.mark.parametrize("td,loc,dat", [
    ("North Korean TraderTraitor Operated Fictitious Company to Target Blockchain", "ic3", False),
    ("Scammers Impersonating Law Enforcement and Government Officials in Fraud Schemes", "ic3", True),
    ("Critical Vulnerability Alert: PHP Core", "ic3", False),
    ("CISA Adds Three Known Exploited Vulnerabilities to Catalog", "cisa", False),
    ("Stay safe online this holiday shopping season", "cisa", True),
    ("CFPB announces rule on overdraft", "lua_dao", False),
    ("SEC charges men in crypto fraud scheme", "lua_dao", True),
])
def test_loc_nguon(td, loc, dat):
    assert nguon.dat_yeu_cau({"tieu_de": td, "tom_tat": ""}, loc) is dat


def test_nguon_chet_khong_hong_ca_luot(cfg, monkeypatch):
    def doc(cfg, n, gio, bay):
        if n["ten"] == "B":
            raise OSError("chết")
        return [bai("A", "Cùng tiêu đề", url="https://a.test/1?utm=x"), bai("A", "Cùng tiêu đề", url="https://a.test/1")]
    monkeypatch.setattr(nguon, "_doc_mot", doc)
    assert len(nguon.thu_thap(cfg, BAY, [{"ten": "A"}, {"ten": "B"}])) == 1


def test_danh_sach_feed_va_ghi_chu_chet():
    assert len(nguon.NGUON_RSS) >= 6 and any("consumer.ftc.gov" in n["rss"] for n in nguon.NGUON_RSS) and any("ic3.gov" in n["rss"] for n in nguon.NGUON_RSS)
    assert any("fcc.gov" in u for u, _ in nguon.FEED_CHET)


def test_rut_ftc_chon_khoi_noi_dung_chinh():
    html = ('<html><body><div class="views"><div class="node__content"><div class="field--name-body"><p>Tin khác trong khối bài mới</p></div></div></div>'
            '<div class="main-content"><div class="field--name-body"><p>Scammers text you about tolls.</p><ul><li>Do not click the link</li></ul></div></div></body></html>')
    vb = nguon._rut_ftc(html)
    assert "Scammers text you" in vb and "- Do not click the link" in vb and "Tin khác" not in vb


# ------------------------------------------------ kịch bản
def khung_tot(**k):
    f = {"title": "Unpaid toll text: how to spot the scam", "thumb_words": "DON'T PAY THAT TEXT", "channel": "sms", "sender": "Toll Service", "subject": "",
         "message": ["Toll Service: We noticed an unpaid toll balance on your record.", "To avoid a late fee, pay now at [link]."],
         "red_flags": [{"quote": "unpaid toll balance", "label": "Bill out of nowhere", "say": ["The text says you owe money for unpaid tolls."]},
                       {"quote": "To avoid a late fee", "label": "Threat of a fee", "say": ["The message says to pay quickly to avoid a late fee."]},
                       {"quote": "pay now at [link]", "label": "Pay by link", "say": ["The link is created to impersonate a real toll service."]}],
         "hook": ["A text says you owe money for an unpaid toll."]}
    f.update(k)
    return f


def corpo_tot(n=1, **k):
    s = ["Scammers send text messages that claim you owe money for unpaid tolls.", "The message says to pay quickly to avoid a late fee.",
         "The page asks for your card details.", "The link is created to impersonate a real toll service.", "You are asked to pay quickly.",
         "Scammers use the same words in many texts.", "Then they use the card details.", "That is how the loss happens."] * n
    c = {"story": s, "money_flow": ["Text arrives", "Fake page opens", "Card details typed", "Money gone"],
         "why": [{"label": "Urgency", "say": ["The message says to pay quickly. " * 2]}, {"label": "Fear", "say": ["A late fee sounds serious."]}, {"label": "Trust", "say": ["The link is created to impersonate a real toll service."]}],
         "protect": [{"label": lb, "say": ["Do not click the link. Check your toll account through its official website."]} for lb in ("Pause first", "Skip the link", "Check yourself", "Delete the text", "Tell family")],
         "if_hit": [{"label": "Call your bank", "say": ["If you shared card details, contact your bank or card company right away."]}, {"label": "Delete it", "say": ["Delete the text and report it."]}],
         "recap": ["Check on your own before you pay."]}
    c.update(k)
    return c


def cd_mau():
    return {"id": "texts-001", "ten": "Unpaid toll text scam", "nguon": ["https://consumer.ftc.gov/consumer-alerts/2025/01/x"], "kenh": "sms"}


def cfg_ngan(cfg):
    cfg["dai"].update(tu_toi_thieu=100, tu_toi_da=1200)
    return cfg


def test_viet_dai_dat(cfg):
    cfg_ngan(cfg)
    ollama.dat_phan_hoi_gia([khung_tot(), corpo_tot(), {"title": "Toll text? Do this", "thumb_words": "DON'T PAY THAT TEXT", "hook": ["Got a toll text?"],
                                                         "how": ["The message says to pay quickly to avoid a late fee."], "tip": ["Do not click the link."], "tip_labels": ["Do not click"]}])
    kb = kich_ban.viet_dai(cfg, cd_mau(), NGUON_TXT)
    assert kb and len(kb["co_do"]) == 3 and kb["kenh"] == "sms" and kb["dong_tien"][0] == "Text arrives"
    s = kich_ban.viet_short(cfg, cd_mau(), kb, NGUON_TXT)
    assert s and s["co_do"] == kb["co_do"][:2] and s["tin_mau"] == kb["tin_mau"] and s["tip_nhan"] == ["Do not click"]


def test_cam_thuong_hieu_va_viet_lai(cfg):
    cfg_ngan(cfg)
    xau = khung_tot(sender="PayPal Support")
    ollama.dat_phan_hoi_gia([xau, khung_tot(), corpo_tot()])
    kb = kich_ban.viet_dai(cfg, cd_mau(), NGUON_TXT)
    assert kb and kb["nguoi_gui"] == "Toll Service"                      # lần 1 bị từ chối vì tên hãng thật


def test_cum_do_phai_trich_nguyen_van(cfg):
    cfg_ngan(cfg)
    xau = khung_tot()
    xau["red_flags"][0]["quote"] = "balance we invented"
    ollama.dat_phan_hoi_gia([xau] * 3)
    assert kich_ban.viet_dai(cfg, cd_mau(), NGUON_TXT) is None


def test_kiem_dinh_so_bia_dat(cfg):
    cfg_ngan(cfg)
    xau = corpo_tot(story=corpo_tot()["story"] + ["Victims lost 4,321 dollars last year."])
    ollama.dat_phan_hoi_gia([khung_tot(), xau, xau, xau])
    assert kich_ban.viet_dai(cfg, cd_mau(), NGUON_TXT) is None            # số 4,321 không có trong nguồn: bỏ chủ đề sau số lần viết lại


def test_cau_dai_va_giat_gan_bi_tu_choi(cfg):
    f = kich_ban.chuan_khung(khung_tot())
    assert kich_ban.kiem(f, NGUON_TXT, "khung") is None
    f["hook"] = ["This is a shocking and terrifying scam."]
    assert "sensational" in kich_ban.kiem(f, NGUON_TXT, "khung")


def test_khoi_bao_cao_co_dia_chi_dung():
    noi = {b["noi"] for b in kich_ban.BAO_CAO}
    assert {"reportfraud.ftc.gov", "ic3.gov", "identitytheft.gov"} <= noi
    assert any("7726" in b["noi"] for b in kich_ban.BAO_CAO)


# ------------------------------------------------ đồ hoạ
def test_do_hoa_dung_kho_va_co_dau_do():
    kb = MAU["dai"]
    cum = [f["cum"] for f in kb["co_do"]]
    for k, kich in (("dai", (1920, 1080)), ("short", (1080, 1920))):
        ims = [canh.ve_mo_dau(k, "SCAM ALERT", kb["title"]), canh.ve_tin_nhan(k, "sms", kb["nguoi_gui"], kb["tin_mau"]),
               canh.ve_tin_nhan(k, "sms", kb["nguoi_gui"], kb["tin_mau"], cum=cum, noi_bat=1, ghi_chu="x"), canh.ve_co_do(k, 1, 3, "A bill out of nowhere"),
               canh.ve_ly_do(k, "Why it works", ["Urgency", "Fear", "Trust"], 2), canh.ve_checklist(k, "Protect", ["a", "b", "c"], 2),
               canh.ve_dong_tien(k, kb["dong_tien"], "x"), canh.ve_bao_cao(k, "Report", kich_ban.BAO_CAO, 3), canh.ve_ket(k, "Pause.", "x"),
               canh.ve_tin_nhan(k, "email", "Account Support", ["Dear customer, your account is on hold."], cum=["on hold"], tieu_email="Action needed")]
        assert all(im.size == kich for im in ims)
    thuong = canh.ve_tin_nhan("dai", "sms", "Toll Service", kb["tin_mau"])
    co = canh.ve_tin_nhan("dai", "sms", "Toll Service", kb["tin_mau"], cum=cum)

    def do(im):
        return sum(1 for p in im.crop((170, 50, 820, 900)).getdata() if p[0] > 200 and p[1] < 90 and p[2] < 90)
    assert do(co) > do(thuong) + 200                                     # chỗ đáng ngờ được khoanh đỏ, huy hiệu số


def test_thumbnail_toi_da_4_tu_va_nho(cfg, tmp_path):
    kb = dict(MAU["dai"], thumb_words="DON'T PAY THAT TOLL TEXT TODAY")
    out = dung_ban.tao_thumbnail(cfg, kb, tmp_path)
    im = Image.open(out)
    assert im.size == (1280, 720) and out.stat().st_size < 2_000_000


# ------------------------------------------------ cảnh và dựng
def test_ke_hoach_canh_dai_khop_cau(tmp_path):
    canh_, chuong = dung_ban.canh_dai(MAU["dai"], tmp_path)
    cau = [c for x in canh_ for c in x["cau"]]
    assert all(Path(x["media"]).exists() and x["cau"] for x in canh_)
    assert [t for _, t in chuong] == ["Intro", "The message", "Red flags", "Why people fall for it", "How to protect yourself", "If you already responded", "Where to report it"]
    assert any("report fraud dot F T C dot gov" in c for c in cau) and cau[-1].startswith("Stay calm")
    assert sum(1 for x in canh_ if "co_do" in x["media"]) >= 6


def test_ke_hoach_canh_short(cfg, tmp_path):
    canh_ = dung_ban.canh_short(cfg, MAU["short"], tmp_path)
    cau = [c for x in canh_ for c in x["cau"]]
    assert cau[0].startswith("Got a text") and cau[-1] == cfg["short"]["cau_moi"]
    assert len(canh_) == 5


def test_dung_short_im_lang_neu_khong_co_giong(cfg, tmp_path, monkeypatch):
    def hong(*a, **k):
        raise RuntimeError("không có model")
    monkeypatch.setattr(dung_ban.giong_doc, "doc", hong)
    cfg["video"]["preset"] = "ultrafast"
    kq = dung_ban.lam_short(cfg, dict(MAU["short"], hook=["Got a text?"], how=["Maybe."], tip=["Wait."], tip_nhan=["Wait"],
                                      co_do=[]), tmp_path)
    assert kq["im_lang"] and kq["video"].exists() and kq["thoi_luong"] > 3 and kq["tieu_de"].endswith("#Shorts")
    assert kq["thumbnail"].exists()


def test_dung_short_co_giong(cfg, tmp_path, can_kokoro):
    cfg["video"]["preset"] = "ultrafast"
    kb = dict(MAU["short"], hook=["Got a toll text?"], how=["It is a scam."], co_do=[], tip=["Do not click."], tip_nhan=["Do not click"])
    cfg["short"]["cau_moi"] = "Watch the full video."
    kq = dung_ban.lam_short(cfg, kb, tmp_path)
    assert not kq["im_lang"]
    from kenh_chung import kiem_hinh
    r = kiem_hinh.kiem_video(kq["video"])
    assert not r["loi"] and 4 < r["thoi_luong"] < 30


# ------------------------------------------------ kênh: kho, chọn chủ đề, hàng đợi
def test_kho_giu_bai_va_bo_bai_cu(cfg):
    kho = {"bai": []}
    n = kenh.cap_nhat_kho(cfg, kho, BAY, [bai("FTC", "Toll scam", 2), bai("FTC", "Old scam", 200)])
    assert n == 2 and len(kho["bai"]) == 1
    assert kenh.cap_nhat_kho(cfg, kho, BAY, [kho["bai"][0]]) == 0


def test_ung_vien_canh_bao_truoc_roi_chu_de_du_phong(cfg):
    tt = trang_thai.mo(cfg)
    kho = {"bai": [bai("FBI IC3", "IC3 warns about fake invoices", 5, "ic3"), bai("FTC", "Got a text about your parcel? Scam", 10, "ftc"),
                   bai("FTC", "Scam from five days ago", 100, "ftc")]}
    ds = kenh.ung_vien(cfg, tt, kho, BAY)
    assert [c["loai"] for c in ds[:3]] == ["canh_bao", "canh_bao", "chu_de"]
    assert ds[0]["nhom"] == "ftc" and ds[1]["nhom"] == "ic3"               # FTC trước IC3
    assert all(c["nguon"] for c in ds) and "five days" not in " ".join(c["ten"] for c in ds)


def test_khong_lam_lai_chu_de(cfg):
    tt = trang_thai.mo(cfg)
    kho = {"bai": [bai("FTC", "Got a text about your parcel? Scam", 3, "ftc")]}
    c = kenh.ung_vien(cfg, tt, kho, BAY)[0]
    kenh.ghi_da_lam(tt, c)
    assert c["id"] not in [x["id"] for x in kenh.ung_vien(cfg, tt, kho, BAY)]
    kho2 = {"bai": [bai("FBI", "Got a text about your parcel? Scam!", 3, "fbi", url="https://other.test/1")]}         # cùng tiêu đề, url khác
    assert not [x for x in kenh.ung_vien(cfg, tt, kho2, BAY) if x["loai"] == "canh_bao"]
    cd = kenh.ung_vien(cfg, tt, {"bai": []}, BAY)[0]
    kenh.ghi_da_lam(tt, cd)
    assert cd["id"] not in [x["id"] for x in kenh.ung_vien(cfg, tt, {"bai": []}, BAY)]


def test_khong_doc_duoc_nguon_thi_bo(cfg, monkeypatch):
    monkeypatch.setattr(kenh.nguon, "van_ban_nhieu", lambda urls, cfg, **k: "ngắn")
    assert kenh.doc_nguon(cfg, cd_mau()) == ""


def test_gio_dang_dai_12h_short_21h_sau_dai(cfg):
    tt = trang_thai.mo(cfg)
    ny = datetime(2026, 12, 18, 19, 30, tzinfo=cau_hinh_tz(cfg))
    d = {"video": Path("/x/dai.mp4"), "thumbnail": Path("/x/t.jpg"), "tieu_de": "T", "mo_ta": "m", "the": ["a"], "thoi_luong": 400.0, "im_lang": False}
    s = {**d, "video": Path("/x/short.mp4"), "thoi_luong": 45.0}
    g_dai, g_short = kenh.xep_hang_doi(cfg, tt, cd_mau(), {"dai": d, "short": s}, ny)
    assert g_dai.strftime("%Y-%m-%d %H:%M") == "2026-12-19 12:00" and g_short.strftime("%Y-%m-%d %H:%M") == "2026-12-19 21:00"
    assert g_dai < g_short and str(g_dai.tzinfo) == "America/New_York"
    assert sorted(h["loai"] for h in tt.hang_doi()) == ["dai", "short"]
    g2, g2s = kenh.xep_hang_doi(cfg, tt, cd_mau(), {"dai": d, "short": s}, ny)                  # ngày kế tiếp: khung đã bận thì sang ngày sau
    assert g2.strftime("%d %H:%M") == "20 12:00" and g2s.strftime("%d %H:%M") == "20 21:00"


def cau_hinh_tz(cfg):
    from zoneinfo import ZoneInfo
    return ZoneInfo(cfg["youtube"]["mui_gio"])


def test_short_qua_dai_khong_dang(cfg):
    tt = trang_thai.mo(cfg)
    d = {"video": Path("/x/dai.mp4"), "thumbnail": Path("/x/t.jpg"), "tieu_de": "T", "mo_ta": "m", "the": ["a"], "thoi_luong": 400.0, "im_lang": False}
    kenh.xep_hang_doi(cfg, tt, cd_mau(), {"dai": d, "short": {**d, "thoi_luong": 75.0}})
    assert [h["loai"] for h in tt.hang_doi()] == ["dai"]


def test_dung_nen_xep_hang_va_ghi_da_lam(cfg, monkeypatch, tmp_path):
    cfg["chung"]["dung_luong_toi_thieu_gb"] = 0
    monkeypatch.setattr(kenh.nguon, "thu_thap", lambda cfg, bay_gio=None: [bai("FTC", "Got a toll text? It is a scam", 1, "ftc", url="https://consumer.ftc.gov/consumer-alerts/2026/12/toll")])
    monkeypatch.setattr(kenh.nguon, "van_ban_nhieu", lambda urls, cfg, **k: NGUON_TXT)
    kb_d, kb_s = {"title": "T"}, {"title": "S"}
    monkeypatch.setattr(kenh, "viet_chu_de", lambda cfg, cd, vb: (kb_d, kb_s))
    goi = []

    def gia_dung(cfg, dai, short, thu_muc, nhuong=None, tien_do=None):
        goi.append(thu_muc)
        (Path(thu_muc) / "dai").mkdir(parents=True, exist_ok=True)
        v = Path(thu_muc) / "dai" / "dai.mp4"
        v.write_bytes(b"x")
        return {"dai": {"video": v, "thumbnail": v, "tieu_de": "Toll", "mo_ta": "m", "the": ["a"], "thoi_luong": 410.0, "im_lang": False},
                "short": {"video": v, "thumbnail": v, "tieu_de": "Toll #Shorts", "mo_ta": "m", "the": ["a"], "thoi_luong": 40.0, "im_lang": False}}
    monkeypatch.setattr(kenh, "dung_chu_de", gia_dung)
    kenh.dung_nen(cfg)
    tt = trang_thai.mo(cfg)
    assert sorted(h["loai"] for h in tt.hang_doi()) == ["dai", "short"] and len(goi) == 1
    assert tt.da_dung_url("https://consumer.ftc.gov/consumer-alerts/2026/12/toll")
    kenh.dung_nen(cfg)                                                  # lần hai: cảnh báo cũ không làm lại, chuyển sang chủ đề dự phòng
    assert len(goi) == 2 and len(tt.hang_doi()) == 4


def test_kich_ban_hong_thi_bo_chu_de_va_thu_cai_khac(cfg, monkeypatch):
    cfg["chung"]["dung_luong_toi_thieu_gb"] = 0
    cfg["tin"]["so_chu_de_thu"] = 2
    monkeypatch.setattr(kenh.nguon, "thu_thap", lambda cfg, bay_gio=None: [])
    monkeypatch.setattr(kenh.nguon, "van_ban_nhieu", lambda urls, cfg, **k: NGUON_TXT)
    monkeypatch.setattr(kenh, "viet_chu_de", lambda cfg, cd, vb: None)
    kenh.dung_nen(cfg)
    tt = trang_thai.mo(cfg)
    assert not tt.hang_doi() and len(tt.danh_sach_tin(10)) == 2          # 2 chủ đề hỏng đều được ghi để không thử lại mãi


# ------------------------------------------------ đăng ký, lịch
def test_kenh_dang_ky_va_nap_duoc():
    assert dang_ky.lay_goi("lua_dao") == "kenh_lua_dao" and dang_ky.da_cai("lua_dao")
    m = dang_ky.nap("lua_dao")
    assert all(callable(getattr(m, f)) for f in ("san_tin", "dung_nen", "lam_thu"))


def test_cau_hinh_kenh(cfg):
    assert cfg["kenh"]["ma"] == "lua_dao" and cfg["giong"]["voice"] == "am_adam"
    assert cfg["youtube"]["gio_dang"] == ["12:00"] and cfg["youtube"]["gio_short"] == ["21:00"] and cfg["youtube"]["mui_gio"] == "America/New_York"
    assert cfg["youtube"]["danh_muc"] in ("27", "26") and cfg["mau"]["the_vien"] == [232, 56, 56]


def test_voice_co_trong_kokoro():
    from kenh_chung import giong_doc
    assert "am_adam" in giong_doc.GIONG_EN


def test_lich_new_york(cfg):
    dv = lich.sinh_don_vi(cfg, repo="/srv/repo", python="/srv/repo/.venv/bin/python")
    assert set(dv) == {f"kenh-lua_dao-{v}.{e}" for v in lich.VIEC for e in ("service", "timer")}
    assert "OnCalendar=*-*-* 06..22:00:00 America/New_York" in dv["kenh-lua_dao-san-tin.timer"]
    assert "OnCalendar=*-*-* 19:30:00 America/New_York" in dv["kenh-lua_dao-dung-nen.timer"]
    assert "Nice=19" in dv["kenh-lua_dao-dung-nen.service"] and "IOSchedulingClass=idle" in dv["kenh-lua_dao-dung-nen.service"]
    assert "-m kenh_chung chay lua_dao san-tin" in dv["kenh-lua_dao-san-tin.service"]
    assert not cfg["lich"]["giu_khoa_uu_tien"]
