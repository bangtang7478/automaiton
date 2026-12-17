# API lõi `kenh_chung` (dành cho agent viết gói kênh)

Mọi hàm nhận `cfg` là dict từ `cau_hinh.doc("<goi_kenh>")`. Mô-đun tiếng Việt không dấu, import: `from kenh_chung import giong_doc, dung_video, ...`.
Kiểu: `Path` = `pathlib.Path` hoặc chuỗi đường dẫn.

## Hợp đồng của một gói kênh
Gói `kenh_xxx/` có `cau_hinh.toml` (chỉ ghi mục khác `kenh_chung/mac_dinh.toml`; bắt buộc `[kenh] ma, ten, ngon_ngu`) và, trong `__init__.py` hoặc `kenh.py`:
```
san_tin(cfg)                    # timer "san-tin" gọi (mỗi 30 phút); nếu [lich] giu_khoa_uu_tien=true thì đã nằm trong khoa.uu_tien
dung_nen(cfg)                   # timer "dung-nen" gọi (nice 19, ionice idle); gọi khoa.nhuong_uu_tien() giữa các bước
lam_thu(cfg, thu_muc) -> Path   # "Làm thử 1 video", KHÔNG đăng
```
Đăng ký: thêm dòng vào `KENH` trong `dang_ky.py` (đã có sẵn `tin_khoa_hoc`, `lich_su`, `tin_viet` -> `kenh_tin_khoa_hoc`, `kenh_lich_su`, `kenh_tin_viet`).
Các mục cấu hình chính (xem `mac_dinh.toml`): `[kenh]`, `[chung]`, `[ollama]`, `[giong]` (lang, voice, toc_do, khoang_lang_giay, phat_am), `[video]`, `[mau]` (nhan, the_nen, the_vien, the_chu, hop_am), `[thumbnail]`, `[youtube]` (gio_dang, danh_muc...), `[lich]`.

## cau_hinh
- `doc(goi_kenh: str|Path) -> dict` — gộp mặc định + `<goi>/cau_hinh.toml` + `du_lieu/<ma>/cau_hinh_rieng.toml`. Thêm khoá `_goc`, `_goi`, `_toml`.
- `mac_dinh() -> dict`; `goc() -> Path` (repo; biến `KENH_GOC` để đổi); `ma_kenh(cfg)`.
- `duong_du_lieu(cfg)`, `duong_dau_ra(cfg)` -> `du_lieu/<ma>/`, `dau_ra/<ma>/` (tự tạo). `duong_dan(cfg, tuong_doi)`, `duong_token(cfg)`, `duong_client_secret(cfg)`, `duong_font(cfg)`, `thu_muc_mo_hinh()` (biến `KENH_MODEL_DIR`).

## giong_doc
- `doc(van_ban: str|list[str], lang: "en"|"vi", voice: str|None, out_wav, *, toc_do=1.0, khoang_lang=0.25, phat_am: dict|None=None, muc_lufs=-16.0) -> list[{"text","start","end"}]`
  Chuỗi thì tự tách câu; **danh sách thì mỗi phần tử = đúng một mục thời gian** (khớp 1-1 với `cau` của cảnh). `voice=None`: en `am_michael`, vi `Minh Đức`. `phat_am={"chữ hiển thị": "chữ đọc"}`; `text` trả về giữ chữ hiển thị. Wav mono 24 kHz, -16 LUFS; ghi thêm `<out_wav>.json`. Kokoro tự tải nếu thiếu.
- `doc_theo_cau_hinh(cfg, van_ban, out_wav)`; `tach_cau(van_ban, toi_da=220)`; `ap_dung_phat_am(text, bang)`; `liet_ke_giong(lang)`; `dam_bao_model_kokoro() -> (onnx, voices)`; `chuan_hoa_lufs(vao, ra, muc=-16, toc_do_sau=1.0)`; `bo_dau(s)`.

## dung_video
Cảnh: `{"media": ảnh|clip(.mp4/.mov/.webm...), "cau": [str,...] (bắt buộc ≥1), "the_so": str?, "tieu_de_chuong": str?, "lower_third": "Dòng1|Dòng2" | {"dong1","dong2"}?, "moc_thoi_gian": [{"moc","nhan"},...]?, "bat_dau": giây_trong_clip?}`. Khoá khác (vd `nguon`) bị bỏ qua: **không bao giờ vẽ chữ ghi nguồn**.
- `dung(canh, audio: Path|None, thoi_gian: list[dict], out_mp4, *, khung="short"|"dai", cfg=None, tieu_de=None, nhac_nen=True, nhuong=None, tien_do=None) -> Path`
  `short` 1080x1920, `dai` 1920x1080; mp4 h264 yuv420p + AAC. Tổng số `cau` của mọi cảnh phải bằng `len(thoi_gian)`. Ảnh: Ken Burns; clip: cắt/lặp, phủ kín không méo (khổ không khớp tỉ lệ thì đặt vừa khung trên nền mờ). `nhuong`: hàm gọi mỗi ~2 giây (truyền `khoa.nhuong_uu_tien`). `audio=None`: im lặng (dựng thử).
- `lam_video(canh, out_mp4, *, khung, cfg, tieu_de, lang=None, voice=None, out_wav=None, **kw) -> {"video","audio","thoi_gian","thoi_luong"}` — đọc giọng toàn bộ `cau` rồi dựng.
- `gom_cau(canh) -> list[str]`; `uoc_luong_thoi_gian(cau, lang) -> list[dict]` (không cần giọng); `la_clip(path)`.
Màu theo `cfg["mau"]`; font DejaVuSans-Bold (có dấu) hoặc `cfg["video"]["font"]`; `cfg["video"]["fps"|"crf"|"preset"|"phu_de"|"am_luong_nhac_db"]`.

- Cảnh đồ hoạ động: thay `media` bằng `"dong": {"loai": "mo_dau"|"so_lieu"|"ban_do"|"cau_lon"|"moc_nam", ...}` (trường của từng loại xem đầu `do_hoa_dong.py`). Cấu hình `[phong_cach]` bật/tắt từng kiểu.

## bien_tap (chọn hình theo lời)
- `ke_hoach(cau, tieu_de, nhan, *, tim_so=None, tim_ban_do=None, nen=None, mo_dau=True) -> list[cảnh]` — mỗi câu một cảnh động; `tim_so(cau) -> (số, nhãn)|None`, `tim_ban_do(cau) -> {"anh","diem","ten"}|None`.
- `chon_hinh(cau, da_dung=())` (hình vẽ nét khớp từ khoá, EN + VI); `tim_so_en(cau)`; thêm hình mới: khai nét trong `do_hoa_dong.HINH` và từ khoá trong `bien_tap.TU_HINH`.

## am_thanh, kiem_hinh
- `am_thanh.tao_nen(tong, su_kien, out_wav, goc=98.0, nhac=True, db_nhac=-8, sfx=True)` — nhạc nền + hiệu ứng tự tổng hợp; `dung` tự gọi.
- `kiem_hinh.kiem_video(mp4, toi_thieu=0, toi_da=0) -> {"loi","canh_bao","thoi_luong","lufs","dinh_db"}`; `dung` tự gọi khi `[phong_cach] tu_kiem`.

## thumbnail
- `tao(anh_nen: Path|None, chu: str, out_jpg, cfg=None, *, mau_nhan=None, so_tu_nhan=1) -> Path` — 1280x720 JPEG < 2 MB, chữ in hoa tối đa 5 từ (dư bị cắt), `so_tu_nhan` từ cuối tô màu nhấn.
- `rut_gon_chu(chu, toi_da=5)`.

## youtube
- `dang_nhap(cfg)` (cổng tự chọn 8080/8085/8090/8765/9080, in lệnh `ssh -L`); `lay_dich_vu(cfg)` (ném `ChuaDangNhap`).
- `dang(cfg, video, thumbnail, tieu_de, mo_ta, the, gio_dang: datetime|None=None, *, thu_muc_dang_tay=None, xoa_them=None, kiem_tra_duyet=True) -> {"trang_thai": "da_dang"|"dang_tay", "video_id", "dang_tay_txt"}` — đã duyệt: tải lên (hẹn giờ publishAt nếu có `gio_dang` và `hen_gio`), xoá file cục bộ khi thành công; chưa duyệt: ghi `dang_tay.txt` cạnh video, giữ file. Có thể ném `LoiHanMuc`.
- `tai_len(cfg, video, thumbnail, tieu_de, mo_ta, the, gio_dang=None, *, rieng_tu=None, danh_muc=None, ngon_ngu=None) -> video_id`
- `gio_dang_ke_tiep(cfg, gio=None, bay_gio=None, cach_toi_thieu_phut=20, bo_qua=None) -> datetime|None` (từ `cfg["youtube"]["gio_dang"]` theo `mui_gio`, tự đổi giờ mùa hè; rỗng -> None = đăng ngay); `gio_vn(cfg, "YYYY-MM-DD", "HH:MM") -> datetime`; `rfc3339_utc(dt)`.
- `da_duoc_duyet(cfg, tu_kiem_tra=True) -> bool`; `kiem_tra_da_duyet(cfg) -> bool|None` (tải thử 3 giây rồi xoá); `ghi_nhan_duyet(cfg, kq)`; `doc_kiem_duyet(cfg) -> dict`.
- `dang_hang_doi(cfg, tt=None) -> {"da_dang","dang_tay","loi","dung_vi_han_muc"}`; `xac_nhan_dang_tay(cfg, id_hang_doi)`; `dat_thumbnail(yt, video_id, path)`; `xoa_file_cuc_bo(*paths)`; `tieu_de_da_co_tren_kenh(cfg) -> set[str]`; `thu_lai(ham, ten)`.

## trang_thai (SQLite `du_lieu/<ma>/trang_thai.db`)
`tt = trang_thai.mo(cfg)`, các phương thức:
- Tin: `ghi_tin(url, tieu_de, nguon="") -> bool`; `da_dung_url(url) -> bool`; `da_dung_gan_giong(tieu_de, nguong=0.8, so_ngay=60) -> bool`; `danh_sach_tin(gioi_han=50)`.
- Hàng đợi: `them_hang_doi(duong_dan, gio_dang=None, *, tieu_de, mo_ta, the, thumbnail, loai, meta) -> id`; `cho_dang()`; `hang_doi(trang_thai=None)`; `doi_trang_thai(id, "cho|dang_tai|da_dang|dang_tay|loi", video_id=None, loi=None)`; `dem_hang_doi()`.
- Tiến độ tập: `lay_tien_do(ten="tap") -> {"tap","meta"}`; `dat_tien_do(ten, tap, meta=None)`; `tap_ke_tiep(ten="tap") -> int`.
- Mô-đun: `da_dung_gan_giong(tieu_de, cfg, nguong=0.8)`, `do_giong(a, b)`, `chuan_hoa_tieu_de(s)`, `chuan_hoa_url(url)`.

## khoa
- `with khoa.uu_tien("ten"):` (khoá fcntl; `cho=False` ném `BlockingIOError` nếu bị giữ) — dùng cho săn tin/làm tin.
- `khoa.nhuong_uu_tien(toi_da_cho=None, chu_ky=5.0) -> bool` — việc nền chờ đến khi không còn khoá ưu tiên của tiến trình khác. `ten_dang_giu() -> list[str]`.
- `ha_uu_tien_tien_trinh() -> {"nice","ionice"}` — `os.nice(19)` + `ionice -c3`. Thư mục khoá: biến `KENH_KHOA_DIR` (mặc định `/tmp/kenh_chung_khoa`).

## ollama
- `with ollama.ollama(cfg) as url:` bật `ollama serve` nếu chưa chạy, tắt khi thoát (nếu `tu_bat_tat`); tự `pull` model nếu thiếu.
- `sinh(cfg, prompt, he_thong=None, *, json_mode=False, nhiet_do=None, toi_da_token=None, luoc_do=None) -> str|dict` (`luoc_do`: lược đồ JSON buộc đủ trường/số phần tử); `sinh_json(cfg, prompt, he_thong=None, *, so_lan_thu=3, **kw) -> dict`; `parse_json(txt)`.
- Giả lập: `KENH_LLM_GIA=1` (không cần Ollama). Trả về hàng đợi từ `ollama.dat_phan_hoi_gia([dict|str|hàm])`, hoặc `KENH_LLM_GIA_TRA`, hoặc mặc định `{"gia": True}` / `"(văn bản giả)"`.

## kiem_dinh
- `kiem_tra_du_kien(kich_ban: str|list|dict, van_ban_nguon: str, cho_phep=()) -> list[{"loai": "so"|"ngay"|"ten", "gia_tri", "cau"}]` — rỗng = đạt. Số chuẩn hoá (1,000 = 1000 = 1.000 = "one thousand"; "2 million" = 2.000.000), ngày (10 tháng 12 = 10/12 = December 10), tên riêng viết hoa (EN, VI; không phân biệt dấu). `cho_phep`: chuỗi miễn kiểm (tên kênh, năm hiện tại...). `tom_tat_loi(loi) -> str` để đưa vào prompt viết lại.

## nguon_media (chỉ PD/CC0; nguồn lưu `du_lieu/<ma>/nguon_noi_bo/`)
- `tim_nasa(tu_khoa, loai="image"|"video", so_luong=10, cfg=None) -> list[dict]`; `chon_ban_nasa(kq, cfg)` (video: ~large > ~orig > ~medium; ảnh: ~orig > ~large > ~medium; bỏ bản quá nặng).
- `tim_wikimedia(tu_khoa, so_luong=10, cfg=None, rong_thumb=1920) -> list[dict]` (loại giấy phép khác PD/CC0).
- `tim_met(tu_khoa, so_luong=6, cfg=None)`, `tim_cleveland(...)` -> như trên: hiện vật CC0 của The Met và Cleveland Museum of Art.
- `loc_anh_nho(ds, toi_thieu=800)`; `tai(kq, thu_muc, cfg) -> Path|None` (None nếu ảnh < 800px cạnh dài); `tim_va_tai(cfg, tu_khoa, thu_muc, so_luong=3, loai="image", nguon=("nasa","wikimedia")) -> list[Path]`; `http_get(url, cfg, ...)` (User-Agent có `chung.email_lien_he`, tôn trọng 429 Retry-After).

## rss
- `doc_rss(url, gio=24, nguon="", cfg=None) -> list[{"tieu_de","url","tom_tat","ngay","nguon"}]`; `doc_nhieu_nguon([{"ten","rss"}], gio=24, cfg=None)`; `phan_tich_feed(noi_dung, nguon="", gio=24, bay_gio=None)`; `noi_dung_bai(url, cfg=None, html_san=None) -> str` (trafilatura) — văn bản nguồn cho `kiem_dinh`. Tin không có ngày đăng bị bỏ.

## lich
- `sinh_don_vi(cfg, repo=None, python=None, chi_viec=None) -> {tên_file: nội_dung}`; `cai_dat(cfg, dich=None, chay_systemctl=True) -> list[Path]` (systemd user: `kenh-<ma>-san-tin|dung-nen|dang`); `bat_tat(cfg, bat: bool)`; `xem_lich(cfg)`; `on_calendar(cfg, viec)`; `kiem_tra_cu_phap(cfg)`. Cấu hình ở `[lich]`.

## CLI
`kenh` (menu) hoặc `python -m kenh_chung <danh-sach|dang-nhap|lam-thu|trang-thai|hang-doi|nhat-ky|kiem-tra-duyet|lich|chay|cap-nhat|xac-nhan-dang-tay> [ma_kenh]`.
Chạy test: `python -m pytest kenh_chung/tests` (cần model Kokoro; tự tải nếu có mạng, hoặc đặt `KENH_MODEL_DIR`).
