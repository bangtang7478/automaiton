# Kênh audio truyện trùng sinh — thiết kế

Mục tiêu: trên VPS Ubuntu 24.04 (4 CPU, 8 GB RAM, không GPU), mỗi lượt chạy tạo N video ~60 phút:
truyện trùng sinh / sống lại do Ollama viết → giọng đọc nam → ảnh phong cảnh THẬT đổi mỗi ~12 s →
video 1920x1080 → thumbnail → tải lên YouTube hẹn giờ. Không ghi nguồn trong video/mô tả.

Chạy bằng Python 3.12 (venv `.venv`), lệnh gốc từ thư mục repo: `python -m kenh_audio <lệnh>`.

## Cây thư mục

```
kenh_audio/
  __init__.py
  __main__.py        # gọi chay.main()
  chay.py            # điều phối, CLI (EM)
  cau_hinh.py        # đọc cau_hinh.toml -> dict (EM)
  cau_hinh.toml      # cấu hình mặc định (EM)
  ollama_chay.py     # bật/tắt ollama serve quanh việc viết (EM)
  kich_ban.py        # viết truyện (EM)
  giong_doc.py       # TTS (gói A)
  anh_phong_canh.py  # tải/kho ảnh phong cảnh (gói A)
  dung_video.py      # dựng video (gói A)
  thumbnail.py       # ảnh bìa (gói A)
  youtube.py         # đăng nhập + tải lên (gói B)
  lich.py            # tính giờ đăng kế tiếp (gói B)
  requirements.txt   # (gói B)
  cai_dat.sh         # cài đặt trên VPS (gói B)
  he_thong/kenh-audio.service, kenh-audio.timer  # systemd user units (gói B)
  HUONG_DAN.md       # hướng dẫn tiếng Việt cho anh (gói B)
du_lieu/   (không commit) client_secret.json, token.json, lich_su.json, lich_dang.json, kho_anh/
dau_ra/    (không commit) <ma_video>/...
```

`cfg` là dict đọc từ `cau_hinh.toml` (xem file đó cho tên khóa). Đường dẫn trong cfg là tương đối với thư mục repo;
dùng `cau_hinh.duong_dan(cfg, "du_lieu/abc")` để ra Path tuyệt đối.

## Hợp đồng giữa các module

### kich_ban.py (EM)
`tao_kich_ban(cfg, thu_muc: Path) -> dict` ghi `thu_muc/kich_ban.json`:
```json
{"ma": "20261207-xxxx", "tieu_de": "...", "mo_ta": "2-3 câu giới thiệu", "the": ["trùng sinh", ...],
 "chuong": [{"ten": "Chương 1: ...", "doan": ["đoạn văn 1", "đoạn văn 2", ...]}, ...]}
```
Ngoài các khóa trên còn có `thumbnail_chu`, `thumbnail_phu`, `anh_nhan_vat`, `so_chu` (không đổi).

Quy trình dàn ý (`dan_y.json`): code chọn ngẫu nhiên **phôi** (`[kich_ban.phoi]`: mốc quay về, nỗi đau kiếp trước, kẻ phản diện,
lợi thế, bí mật; lưu vào `lich_su.json` trường `phoi`) -> **bước A** model nháp dàn ý theo khung cố định `KHUNG_12`
(12 nhịp, co giãn theo `so_chuong`; mỗi chương có `canh_dinh`, `moc_cuoi`) -> **bước B** model biên tập (lỗi/hỏng thì giữ bản A;
bản nháp lưu ở `dan_y_nhap`). Tiêu đề do code chấm điểm từ `tieu_de_ung_vien` (`_chon_tieu_de`, có tiêu đề dự phòng từ phôi),
chữ thumbnail do code dựng từ mốc quay về (`RUT_GON_MOC`). `dan_y.json` kiểu cũ (không có trường mới) vẫn chạy.

### giong_doc.py (gói A)
`doc_kich_ban(kb: dict, thu_muc: Path, cfg) -> dict` trả về
`{"audio": Path(thu_muc/"giong.m4a"), "thoi_luong": float_giay, "moc_chuong": [giây bắt đầu mỗi chương]}`.
- Câu mở đầu: đọc `kb["tieu_de"]` trước chương 1; mỗi chương đọc `ten` rồi các `doan`.
- Engine mặc định `vieneu` (VieNeu-TTS v3 Turbo, ONNX/CPU, giọng nữ `vieneu_voice`; clone từ `vieneu_ref_audio` nếu có; khúc ≤ 256 ký tự; lỗi hẳn thì dùng edge với `voice_du_phong`).
- Engine `edge` (thư viện `edge-tts`, giọng `cfg["giong"]["voice"]` = vi-VN-NamMinhNeural, `rate`, `pitch`).
  Chia văn bản thành khúc ≤ 2500 ký tự theo ranh giới câu; mỗi khúc thử lại 4 lần (chờ 2,4,8,16 s) khi lỗi mạng.
  Engine dự phòng `piper` (`piper` CLI, model `cfg["giong"]["piper_model"]`) dùng khi edge lỗi hẳn và piper_model khác rỗng.
- Chèn khoảng lặng: 0.6 s giữa đoạn, 1.5 s giữa chương.
- Ghép bằng ffmpeg, chuẩn hóa loudnorm I=-16, xuất AAC 128k mono 44.1 kHz.
- Có thể chạy lại: khúc đã có file thì bỏ qua (cache trong `thu_muc/tts/`).

### anh_phong_canh.py (gói A)
`lay_anh(cfg, so_luong: int) -> list[Path]` — trả về `so_luong` ảnh khác nhau từ kho `du_lieu/kho_anh/`,
ưu tiên ảnh ít được dùng nhất (đếm trong `du_lieu/kho_anh/dung.json`), xáo trộn. Nếu kho thiếu thì tải thêm.
- Nguồn 1 Wikimedia Commons API (không cần key): các category trong `cfg["anh"]["wikimedia_categories"]`
  (vd "Featured pictures of landscapes", "Quality images of landscapes", "Featured pictures of mountains", ...),
  `generator=categorymembers&gcmtype=file` + `prop=imageinfo&iiprop=url|size|mime&iiurlwidth=2400`.
  Lọc: jpeg, ảnh ngang (rộng/cao ≥ 1.3), rộng gốc ≥ 1920. Tải bản thumb 2400 px. Đặt User-Agent riêng có email liên hệ (cfg).
- Nguồn 2 Pexels (nếu `pexels_api_key` khác rỗng): search các từ khóa trong `cfg["anh"]["pexels_tu_khoa"]`, orientation=landscape.
- Mỗi ảnh lưu `kho_anh/<sha1-url>.jpg`, ảnh đã chuẩn hóa sẵn 1920x1080 (scale cover + crop giữa) để dựng nhanh;
  chỉ giữ ảnh thật (không phải bản đồ/sơ đồ: loại tên file chứa map, diagram, svg, logo, chart).
- Kho tối đa `kho_toi_da` ảnh.

### dung_video.py (gói A)
`dung_video(audio: Path, anh: list[Path], ra: Path, cfg, thoi_luong: float) -> Path`
- Mỗi ảnh khác nhau → 1 clip `giay_moi_anh` s (mặc định 12) 1920x1080 30 fps, Ken Burns nhẹ (zoom 1.00→1.08
  hoặc lia ngang, luân phiên), fade in/out 0.6 s từ/đến đen. Clip được cache theo ảnh trong `du_lieu/clip_cache/`
  (tên = sha1 ảnh + tham số) để video sau dùng lại.
- Xếp clip lặp lại cho đủ `thoi_luong` (không 2 clip giống nhau liền nhau), ghép bằng concat demuxer `-c copy`,
  rồi mux audio (`-c:v copy -c:a aac`, `-shortest`, `+faststart`).
- Nhạc nền tùy chọn: nếu thư mục `cfg["video"]["nhac_nen_thu_muc"]` có mp3/m4a thì lặp nhạc, hạ `am_luong_nhac_db`
  (mặc định -24 dB) trộn dưới giọng đọc.
- libx264 preset `cfg["video"]["preset"]` (veryfast), crf 23, yuv420p. Dùng tất cả lõi CPU.
- Mục tiêu tốc độ: video 60 phút dựng < 20 phút trên 4 lõi (vì chỉ encode ~60 clip ngắn, phần còn lại là copy).

### thumbnail.py (gói A)
`tao_thumbnail(anh: Path, tieu_de: str, ra: Path, cfg) -> Path` — 1280x720 JPEG < 2 MB: ảnh nền làm tối nhẹ,
chữ tiêu đề lớn in hoa, màu vàng/trắng viền đen dày, tự xuống dòng tối đa 3 dòng, font hỗ trợ tiếng Việt
(`cfg["thumbnail"]["font"]`, mặc định font Be Vietnam Pro ExtraBold do cai_dat.sh tải về; dự phòng DejaVuSans-Bold).
Nhãn nhỏ góc trên "TRUYỆN AUDIO".

### lich.py (gói B)
`gio_dang_ke_tiep(cfg) -> datetime (aware, UTC)` — đọc `du_lieu/lich_dang.json` (danh sách giờ đã xếp),
lấy khung giờ kế tiếp theo `cfg["youtube"]["gio_dang"]` (vd ["20:00"]) ở múi `mui_gio`, sau thời điểm hiện tại + 2 giờ
và sau slot cuối đã xếp. `ghi_nhan(cfg, dt, video_id, tieu_de)` thêm vào file.

### youtube.py (gói B)
- `dang_nhap(cfg)` — OAuth installed-app (google-auth-oauthlib), scope youtube.upload + youtube (cần cho thumbnail).
  Trên VPS không có trình duyệt: `flow.run_local_server(host="localhost", port=8080, open_browser=False)` và in hướng dẫn
  mở đường hầm `ssh -L 8080:localhost:8080 user@IP` từ laptop. Lưu `token.json`, tự refresh.
- `tai_len(cfg, video: Path, thumbnail: Path, tieu_de, mo_ta, the: list, gio_dang: datetime|None) -> str video_id`
  Resumable upload (chunk 8 MB, thử lại lỗi 5xx/ mạng tối đa 10 lần, backoff), `privacyStatus=private` + `publishAt`
  khi hẹn giờ, `public` khi gio_dang None. `categoryId`, `defaultLanguage`, `defaultAudioLanguage` = vi,
  `selfDeclaredMadeForKids=False`, `containsSyntheticMedia=True` (khai báo nội dung AI theo chính sách YouTube).
  Sau đó `thumbnails().set`. Tiêu đề cắt ≤ 100 ký tự, mô tả ≤ 5000, tổng tag ≤ 480 ký tự.

### cai_dat.sh (gói B)
Idempotent, chạy bằng user thường có sudo: apt (python3-venv ffmpeg fonts-dejavu-core git curl zstd),
tạo `.venv` + pip install -r requirements, tải font Be Vietnam Pro từ GitHub google/fonts vào `kenh_audio/fonts/`,
cài Ollama (`curl -fsSL https://ollama.com/install.sh | sh`) rồi **tắt và disable service ollama** (agent tự bật khi cần),
`ollama pull` model trong cấu hình (bật serve tạm để pull), tạo du_lieu/ dau_ra/, cài systemd **user** timer
(`loginctl enable-linger $USER`) chạy `python -m kenh_audio lam` theo `OnCalendar` (mặc định 01:00 hằng ngày).

### chay.py (EM) — CLI
- `python -m kenh_audio dang-nhap` — đăng nhập YouTube lần đầu.
- `python -m kenh_audio lam [--so-video N] [--khong-dang]` — làm N video (mặc định cfg) rồi đăng hẹn giờ.
- `python -m kenh_audio thu` — chạy thử nhanh: truyện 2 chương ngắn, không đăng, để kiểm tra máy.
- Mỗi video: thư mục `dau_ra/<ma>/`, có `trang_thai.json` để chạy lại tiếp từ bước dở. Sau khi đăng thành công và
  `xoa_sau_khi_dang` = true thì xóa file video lớn (giữ kich_ban.json, thumbnail).
- Ghi log ra `du_lieu/nhat_ky.log`.
