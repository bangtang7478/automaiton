import json
import subprocess
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import cairocffi as cairo
import pytest

from kenh_chung import ollama, trang_thai
from kenh_tai_chinh import ban_dai, canh, dung, kenh, kich_ban, tin

SO_CAU_THAT, SO_TU_THAT = kich_ban.SO_CAU, kich_ban.SO_TU

NY = ZoneInfo("America/New_York")
CD = {"ma": "pay-first", "nhom": "saving", "cau_hoi": "Why is your paycheck gone by Friday?", "y_chinh": "Save first, then spend the rest.",
      "vi_du": "Paycheck $2,000: save $400 first, spend $1,600.", "kieu_hinh": "chia_phan", "can_than": ""}


def tra_loi(**sua):
    r = {"title": "Why your paycheck is gone by Friday", "title_lines": ["WHY IS YOUR", "PAYCHECK GONE?"], "thumb": "Save first",
         "sentences": [{"say": "Why is your paycheck gone by Friday, every single week?", "show": {}},
                       {"say": "Say you get paid $2,000 and spend first, like most of us do.", "show": {"type": "number", "value": "$2,000", "label": "PAYCHECK"}},
                       {"say": "Rent, food and fun take it all, and nothing is left for you.", "show": {"type": "list", "items": ["RENT", "FOOD", "FUN"]}},
                       {"say": "Now flip it around and move $400 to savings the day you are paid.", "show": {"type": "split", "total": "$2,000", "parts": [{"label": "SAVE", "value": "$400"}, {"label": "SPEND", "value": "$1,600"}]}},
                       {"say": "You still have $1,600 to spend, and the savings are safe.", "show": {"type": "compare", "a_label": "SPEND FIRST", "a_value": "$0", "b_label": "SAVE FIRST", "b_value": "$400"}},
                       {"say": "Today, set an automatic transfer for payday, so saving happens on its own.", "show": {"type": "word", "text": "AUTOMATE IT"}}]}
    r.update(sua)
    return r


def nua_sau():
    return {"sentences": [{"say": "If you spend first, the $400 quietly disappears into small things every single week."},
                          {"say": "Saving first works because money you never see is money you do not miss."},
                          {"say": "Start small if $400 feels like too much, the habit matters more than the amount."},
                          {"say": "Pick one fixed day, right after payday, and make the transfer before anything else."},
                          {"say": "Today, open your banking app and schedule that first transfer for your next paycheck."},
                          {"say": "Pay yourself first, then enjoy the rest without guilt."}]}


def hai_nua():
    return [tra_loi(), nua_sau()]


def phan_gia(i):
    return {"sentences": [{"say": f"Here is point {i} of the lesson, explained in plain and simple words for you.", "key": "PLAIN WORDS"},
                          {"say": "Your paycheck is $2,000, and every dollar needs a clear job before the week starts.", "key": "PAYCHECK"},
                          {"say": "Move $400 into savings first, the moment the money lands in your account.", "key": "SAVE FIRST"},
                          {"say": "That leaves $1,600 for rent, food and the fun things you actually enjoy.", "key": "SPEND REST"},
                          {"say": "Doing it in this order removes the daily decision and the temptation that comes with it.", "key": "NO DECISION"},
                          {"say": "Most people try to save what is left, and usually nothing is left at all.", "key": "NOTHING LEFT"},
                          {"say": "So flip the order, and let the habit do the hard work for you every month.", "key": "FLIP IT"},
                          {"say": "Small, steady and automatic beats big, rare and stressful every single time.", "key": "STEADY"},
                          {"say": "Once it runs on its own, you stop thinking about it and the balance simply grows.", "key": "ON ITS OWN"},
                          {"say": "That calm feeling of having $400 set aside changes how the rest of the month feels.", "key": "CALM"}]}


def test_meo_dat_va_dung_kb(cfg):
    ollama.dat_phan_hoi_gia(hai_nua())
    kb = kich_ban.viet_meo(cfg, CD)
    assert len(kb["cau"]) == 13 and 90 <= sum(len(c.split()) for c in kb["cau"][:-1]) and kb["noi_dung"].startswith("Why is your")
    assert kb["cau"][-1] == kich_ban.CAU_KET["meo"] and len(kb["hinh"]) == len(kb["cau"]) and kb["tieu_de"][-1]["nhan"]


def test_so_bia_bi_bat_va_viet_lai(cfg):
    sai = tra_loi(); sai["sentences"][4]["say"] = "You still have $1,700 to spend, and the savings are safe."
    ollama.dat_phan_hoi_gia([sai, nua_sau(), *hai_nua()])
    assert kich_ban.viet_meo(cfg, CD) is not None
    assert "1700" in kich_ban.kiem(kich_ban._chuan(sai), "meo", set(kich_ban.cac_so(CD["vi_du"])))


@pytest.mark.parametrize("say", ["A study shows most Americans save $400.", "This is a guaranteed way to grow $400.", "Put the $400 into bitcoin instead."])
def test_cam_thong_ke_hua_hen_san_pham(say):
    r = kich_ban._chuan(tra_loi()); r["sentences"][5]["say"] = say
    assert kich_ban.kiem(r, "meo", set(kich_ban.cac_so(CD["vi_du"])))


def test_tang_truong_tinh_dung_va_cho_phep_so_ket_qua():
    h = {"type": "growth", "start": "$300", "rate": "7%", "years": 35, "per": "month"}
    cuoi, gop = kich_ban.tang_truong(h)
    assert round(cuoi, -3) == 540000 and gop == 126000
    r = kich_ban._chuan(tra_loi()); r["sentences"][5] = {"say": "Keep $300 a month going for 35 years and it can reach about $540,000.", "show": h}
    assert kich_ban.kiem(r, "meo", {300.0, 7.0, 35.0} | set(kich_ban.cac_so(CD["vi_du"]))) is None and h["final"] == round(cuoi)


def test_chia_phan_vuot_tong_bi_bat():
    r = kich_ban._chuan(tra_loi()); r["sentences"][3]["show"]["parts"][1]["value"] = "$1,900"
    assert "more than the total" in kich_ban.kiem(r, "meo", {2000.0, 400.0, 1600.0, 1900.0})


def test_tin_so_lieu_phai_co_trong_nguon(monkeypatch):
    monkeypatch.setattr(kich_ban, "SO_CAU", {"meo": (4, 7), "tin": (4, 6)}); monkeypatch.setattr(kich_ban, "SO_TU", (24, 125))
    nguon = "[CBS News] Mortgage rates fall to 6.1%\nThe average 30-year mortgage rate fell to 6.1% this week, Freddie Mac said. A year ago it was 6.9%."
    r = kich_ban._chuan(tra_loi(title="Mortgage rates fall to 6.1% this week", sentences=[
        {"say": "Did mortgage rates just drop again this week?", "show": {}},
        {"say": "The average 30-year mortgage rate fell to 6.1% this week.", "show": {"type": "headline", "text": "Mortgage rates fall to 6.1%", "tag": "MONEY NEWS"}},
        {"say": "A year ago it was 6.9%, so buying a home costs a bit less now.", "show": {"type": "compare", "a_label": "A YEAR AGO", "a_value": "6.9%", "b_label": "NOW", "b_value": "6.1%"}},
        {"say": "If you plan to buy or refinance, your monthly payment could shrink.", "show": {"type": "word", "text": "PAYMENT COULD SHRINK"}},
        {"say": "Watch next week's numbers from Freddie Mac before you lock a rate today.", "show": {"type": "word", "text": "WATCH NEXT WEEK"}}]))
    assert kich_ban.kiem(r, "tin", nguon=nguon) is None
    r["sentences"][2]["say"] = "A year ago it was 7.4%, so buying a home costs a bit less now."
    assert "not in the sources" in kich_ban.kiem(r, "tin", nguon=nguon)


def test_gom_tin_quy_tac_hai_bao():
    def b(ten, td, nhom="bao"):
        return {"tieu_de": td, "tom_tat": "", "url": f"https://{ten}/{td}", "ngay": "2026-12-18T12:00:00Z", "nguon": ten, "nhom": nhom, "doc_duoc": True}
    ds = [b("CBS", "Mortgage rates fall to lowest level in a year"), b("NPR", "Mortgage rates fall to their lowest level this year"),
          b("Kiplinger", "Social Security checks rise next month", "blog"), b("Fed", "Fed holds interest rates steady", "goc"),
          b("WaPo", "Gas prices drop before the holidays", "lon")]
    ten = {t["tieu_de"] for t in tin.ung_vien(ds)}
    assert "Social Security checks rise next month" not in ten and len(ten) == 3
    assert not tin.la_tin(b("x", "My son got a $300,000 settlement. How do I avoid taxes?")) and not tin.la_tin(b("x", "UK interest rates held at 4%"))
    assert tin.la_tin(b("x", "Inflation cools as gas prices drop")) and not tin.la_tin(b("x", "5 best credit cards for travel"))


def test_khung_tin_lam_sat_gio_meo_lam_truoc(cfg):
    tt = trang_thai.mo(cfg)
    k = kenh.khung_can_lam(cfg, tt, datetime(2026, 12, 18, 9, 0, tzinfo=NY))          # 7 giờ trước 16:00: khung tin còn sớm
    assert k[0].astimezone(NY).strftime("%H:%M") == "17:30" and not k[1]
    k = kenh.khung_can_lam(cfg, tt, datetime(2026, 12, 18, 13, 30, tzinfo=NY))
    assert k[0].astimezone(NY).strftime("%H:%M") == "16:00" and k[1]
    tt.them_hang_doi("x.mp4", k[0], loai="short")
    assert kenh.khung_can_lam(cfg, tt, datetime(2026, 12, 18, 13, 30, tzinfo=NY))[0].astimezone(NY).strftime("%H:%M") == "17:30"
    he = kenh.khung_can_lam(cfg, tt, datetime(2027, 7, 1, 13, 30, tzinfo=NY))
    assert he[0].astimezone(timezone.utc).strftime("%H:%M") == "20:00"                  # 16:00 New York mùa hè


def test_chu_de_xoay_vong_xen_nhom(cfg):
    ds = kenh.ds_chu_de()
    assert len(ds) == 240 and len({x["ma"] for x in ds}) == 240
    assert all(a["nhom"] != b["nhom"] for a, b in zip(ds[:200], ds[1:200]))
    tt = trang_thai.mo(cfg); a = kenh.chon_chu_de(cfg, tt); kenh._qua_chu_de(tt)
    assert kenh.chon_chu_de(cfg, tt) != a


def test_canh_ve_moi_kieu_hinh():
    hinh = [{}, {"type": "number", "value": "$400", "label": "SAVE"}, {"type": "compare", "a_label": "A", "a_value": "$0", "b_label": "B", "b_value": "$400"},
            {"type": "list", "items": ["RENT", "FOOD"]}, {"type": "split", "total": "$2,000", "parts": [{"label": "S", "value": "$400"}, {"label": "P", "value": "$1,600"}]},
            {"type": "growth", "start": "$300", "rate": "7%", "years": 35, "per": "month"}, {"type": "word", "text": "AUTOMATE IT"},
            {"type": "headline", "text": "Mortgage rates fall to 6.1% this week", "tag": "MONEY NEWS"}, {}]
    kb = {"kieu": "chung", "loai": "meo", "tieu_de": [{"chu": "WHY", "co": 96}, {"chu": "GONE?", "co": 96, "nhan": True}], "cau": [f"Sentence {i}." for i in range(len(hinh))], "hinh": hinh}
    tg = [{"text": c, "start": i * 2.0, "end": i * 2.0 + 1.8} for i, c in enumerate(kb["cau"])]
    cum = [[(x["text"], x["start"], x["end"])] for x in tg]
    c = canh.CanhChung(kb, tg, cum); c.dat_phu_de([q for d in cum for q in d])
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, dung.RONG, dung.CAO)
    for i in range(int(c.tong * 4)):
        c.ve(cairo.Context(s), i / 4)
    assert dung.KIEU["chung"] is canh.CanhChung and c.su_kien()


def _clip(f, giay=2):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=green:s=1080x1920:d={giay}", "-f", "lavfi", "-i", f"sine=f=440:d={giay}",
                    "-shortest", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(f)], check=True)


def test_ghep_video_dai_tu_ban_dai(cfg, tmp_path):
    d = kenh._kho_dai(cfg) / "2026-12-20"
    for hm, n in (("1600", 3), ("1730", 0), ("1900", 2)):           # 1730: bản dài hỏng, dùng Short
        m = d / hm; m.mkdir(parents=True); _clip(m / "short.mp4", 1)
        for i in range(1, n + 1):
            _clip(m / f"p{i:02d}.mp4", 1)
        (m / "tin.json").write_text(json.dumps({"tieu_de": f"Lesson {hm}", "loai": "meo", "phan": ["THE QUESTION", "THE MATH", "WATCH OUT"][:n]}))
    kq = kenh.ghep_video_dai(cfg, "2026-12-20", tmp_path / "dai")
    assert [b for a, b in kq["chuong"]] == ["Lesson 1600", "Lesson 1730", "Lesson 1900"]
    assert 5.5 < kq["thoi_luong"] < 6.8 and kq["chuong"][1][0] > 2.5          # 3 phần + 1 Short + 2 phần, mỗi clip 1 giây


def test_ban_dai_bo_phan_hong_va_danh_so_lai(cfg):
    sai = phan_gia(9); sai["sentences"][2]["say"] = "Move $900 into savings first, the moment the money lands in your account."
    ollama.dat_phan_hoi_gia([phan_gia(1), phan_gia(2), sai, sai, sai, *[phan_gia(i) for i in range(4, 8)]])
    ds = ban_dai.viet_dai_meo(cfg, CD)
    assert len(ds) == 6 and [k["nhan_tren"] for k in ds][:2] == ["PART 1 OF 6", "PART 2 OF 6"]
    assert ds[2]["cau"][0] == "Part three: the other path." and ds[1]["ket_chu"] == "NEXT: THE OTHER PATH"
    assert ds[-1]["ket_nut"] == "Follow" and all(len(k["hinh"]) == len(k["cau"]) for k in ds)
    assert sum(len(c.split()) for k in ds for c in k["cau"]) > 500             # ~5 phút ở tốc độ 0.95


def test_ghep_video_dai(cfg, tmp_path):
    d = kenh._kho_dai(cfg) / "2026-12-17"; d.mkdir(parents=True)
    for i, hm in enumerate(("1600", "1730", "1900")):
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=green:s=1080x1920:d=2", "-f", "lavfi", "-i", "sine=f=440:d=2",
                        "-shortest", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(d / f"{hm}.mp4")], check=True)
        (d / f"{hm}.json").write_text(json.dumps({"tieu_de": f"Tip number {i}", "loai": "tin" if i == 0 else "meo"}))
    kq = kenh.ghep_video_dai(cfg, "2026-12-17", tmp_path / "dai")
    assert len(kq["chuong"]) == 3 and 5.5 < kq["thoi_luong"] < 6.6 and (tmp_path / "dai" / "thumbnail.jpg").exists()
    assert kenh.ghep_video_dai(cfg, "2026-12-16", tmp_path / "x") is None


def test_san_tin_xep_hang_dung_khung(cfg, monkeypatch, tmp_path):
    ollama.dat_phan_hoi_gia([*hai_nua(), *[phan_gia(i) for i in range(1, 8)]])
    def gia(cfg, kb, thu_muc, ten="short", toc_do=None):
        thu_muc.mkdir(parents=True, exist_ok=True); (thu_muc / f"{ten}.mp4").write_bytes(b"x"); (thu_muc / "thumbnail.jpg").write_bytes(b"x")
        return thu_muc / f"{ten}.mp4"
    monkeypatch.setattr(kenh, "lam_short", gia); monkeypatch.setattr(kenh, "chon_chu_de", lambda cfg, tt: CD)
    bay = datetime(2026, 12, 18, 9, 0, tzinfo=NY)
    monkeypatch.setattr(kenh, "datetime", type("D", (datetime,), {"now": classmethod(lambda cls, tz=None: bay.astimezone(tz) if tz else bay)}))
    kenh.san_tin(cfg)
    h = trang_thai.mo(cfg).hang_doi()
    assert len(h) == 1 and h[0]["gio_dang"] == "2026-12-18T22:30:00Z" and "not financial advice" in h[0]["mo_ta"]
    m = kenh._kho_dai(cfg) / "2026-12-18" / "1730"
    assert (m / "short.mp4").exists() and len(list(m.glob("p*.mp4"))) == 7
    assert json.loads((m / "tin.json").read_text())["phan"][2] == "THE MATH"


def test_gan_hinh_va_sua_chu_hoa():
    r = kich_ban._chuan({"title": "BUILD AN EMERGENCY FUND", "sentences": [
        {"say": "HOW DOES AN EMERGENCY FUND GET BUILT?"}, {"say": "Save $200 a month, every month.", "key": "monthly saving"},
        {"say": "In 12 months, you have $2,400 ready.", "key": "one year"}, {"say": "Small steps add up fast.", "key": "small steps"},
        {"say": "Set up the transfer today.", "key": "automate"}]})
    assert r["sentences"][0]["say"] == "How does an emergency fund get built?" and r["title_lines"] == ["HOW DOES AN", "EMERGENCY FUND GET", "BUILT?"]
    kich_ban.gan_hinh(r, {"type": "number", "value": "$2,400", "label": "IN 12 MONTHS"})
    loai = [c["show"]["type"] for c in r["sentences"][1:]]
    assert loai == ["number", "number", "word", "word"] and r["sentences"][2]["show"]["value"] == "$2,400" and r["sentences"][1]["show"]["value"] == "$200"


def test_tin_khong_bia_so_khong_chinh_tri(monkeypatch):
    monkeypatch.setattr(kich_ban, "SO_CAU", {"meo": (4, 7), "tin": (4, 6)}); monkeypatch.setattr(kich_ban, "SO_TU", (24, 125))
    from kenh_tai_chinh import kich_ban as kb, tin
    nguon = "The minimum wage has been $7.25 since 2009. A bill would raise it to $25 by 2031."
    def r(cau2, hinh2):
        return {"title": "Is it rising?", "title_lines": [], "sentences": [
            {"say": "Is the minimum wage going up to $25?", "key": "", "show": {}},
            {"say": "A bill would raise it from $7.25 for you.", "key": "", "show": {"type": "headline", "text": "Minimum wage bill"}},
            {"say": cau2, "key": "", "show": hinh2},
            {"say": "Watch your paycheck in 2031.", "key": "", "show": {}}]}
    assert "decade" in kb.kiem(r("It would take two decades to phase in.", {}), "tin", nguon=nguon)
    assert "30" in kb.kiem(r("It would take years to phase in.", {"type": "word", "text": "30 YEARS"}), "tin", nguon=nguon)
    assert "politic" in kb.kiem(r("Democrats back the plan.", {}), "tin", nguon=nguon)
    assert kb.kiem(r("It has been flat since 2009.", {"type": "word", "text": "SINCE 2009"}), "tin", nguon=nguon) is None
    assert not tin.la_tin({"tieu_de": "Democrats push $25 minimum wage", "tom_tat": "", "nhom": "lon"})


def test_short_du_dai():
    assert 90 <= SO_TU_THAT[0] <= 110 and SO_TU_THAT[1] >= 200 and SO_CAU_THAT["meo"][0] >= 10   # Short ~1 phút, viết 2 nửa
    assert kich_ban.KHUNG_MEO.count('"say"') + kich_ban.KHUNG_MEO_2.count('"say"') == 12 and kich_ban.KHUNG_TIN.count('"say"') + kich_ban.KHUNG_TIN_2.count('"say"') == 11
