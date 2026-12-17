from kenh_chung.dung_video import chia_doan_phu_de

do = lambda s: len(s) * 10  # 10px mỗi ký tự


def test_khong_ket_thuc_tu_yeu():
    s = "It lived around 500,000 years ago and was the likely ancestor of Denisovans, of Neanderthals, and of modern humans."
    doan = chia_doan_phu_de(s, do, 300)
    for d in doan:
        cuoi = " ".join(d).split(" ")[-1].lower().strip(",.")
        assert cuoi not in {"of", "the", "and", "a"}
    assert " ".join(" ".join(d) for d in doan) == s


def test_ngat_tai_dau_phay():
    s = "Bertrand should stay over open ocean, away from land, while Kaani weakens."
    doan = [" ".join(d) for d in chia_doan_phu_de(s, do, 260)]
    assert any(x.endswith(",") for x in doan[:-1])


def test_tieng_viet():
    s = "Mưa lũ không gây thiệt hại về người nhưng khiến 3.327 ngôi nhà của người dân bị ngập."
    doan = chia_doan_phu_de(s, do, 250)
    for d in doan:
        assert " ".join(d).split(" ")[-1] not in {"của", "và", "các"}
    assert all(len(d) <= 2 for d in doan)


def test_khong_de_duoi_mot_hai_tu_va_khong_tach_so_khoi_don_vi():
    from kenh_chung.dung_video import chia_doan_phu_de
    for cau in ("Ba trạm đã vận hành và ghi nhận hơn 800 lượt người đến sử dụng.",
                "Năm nay, tỉnh đã phê duyệt hỗ trợ cho 1.085 hộ gia đình, cá nhân.",
                "Hộ tự tìm đất ở để tái định cư xen ghép được hỗ trợ 250 triệu đồng."):
        doan = [" ".join(d) for d in chia_doan_phu_de(cau, lambda s: len(s) * 33, 900)]
        assert " ".join(doan) == cau
        assert all(len(d.split()) >= 3 for d in doan) and not any(d[-1].isdigit() for d in doan), doan
