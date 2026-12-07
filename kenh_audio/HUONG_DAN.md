# Hướng dẫn cài và chạy kênh audio

Tất cả lệnh chạy trên VPS (Ubuntu 24.04) trừ khi có ghi "trên laptop".

## 1. Cài đặt trên VPS (một lệnh)

Dán dòng này vào Terminal đang SSH vào VPS:

```bash
curl -fsSL https://raw.githubusercontent.com/bangtang7478/automaiton/kenh-audio-trung-sinh/kenh_audio/cai_nhanh.sh | bash
```

Lệnh tự tải code về `~/automaiton`, cài ffmpeg, Python, font, Ollama, model AI, giọng đọc, thêm swap, bật lịch chạy 01:00 hằng đêm
và tạo lệnh tắt `kenh`. Lần đầu mất 15-25 phút. Chạy lại lệnh này bất cứ lúc nào để cập nhật.

Sau đó chỉ cần gõ `kenh` để hiện menu:

```
  1) Nghe thử các giọng nữ để chọn giọng
  2) Làm 1 video ngắn để xem thử (không đăng)
  3) Đăng nhập YouTube (làm 1 lần)
  4) Làm video thật và hẹn giờ đăng (chạy nền, tắt SSH vẫn chạy)
  5) Xem nhật ký đang chạy
  6) Xem trạng thái máy, lịch, video
  7) Sửa cấu hình (giọng, giờ đăng, số video/ngày)
  8) Cập nhật code mới nhất
  9) Bật / tắt tự làm video mỗi đêm
```

Quy trình agent mỗi video: viết truyện bằng Ollama (tự tắt khi xong) → đọc bằng giọng nữ VieNeu → tải ảnh phong cảnh
Việt Nam thật → dựng video ~60 phút → thumbnail ảnh phong cảnh + chữ ngắn → tải lên YouTube hẹn giờ → xóa file video lớn.

## 2. Tạo OAuth client trên Google Cloud Console

1. Vào https://console.cloud.google.com, tạo project mới.
2. APIs & Services > Library > tìm **YouTube Data API v3** > Enable.
3. APIs & Services > OAuth consent screen > chọn **External** > điền tên app, email > ở mục **Test users** thêm email Google của anh (email chủ kênh YouTube).
4. APIs & Services > Credentials > Create credentials > OAuth client ID > loại **Desktop app** > Create > **Download JSON**.
5. Copy file lên VPS (chạy trên laptop):

```bash
scp ~/Downloads/client_secret_*.json user@IP:~/automaiton/du_lieu/client_secret.json
```

## 3. Đăng nhập YouTube

Trên laptop mở đường hầm và giữ cửa sổ này:

```bash
ssh -L 8080:localhost:8080 user@IP
```

Trong phiên ssh đó chạy:

```bash
cd ~/automaiton
.venv/bin/python -m kenh_audio dang-nhap
```

Mở link hiện ra bằng trình duyệt trên laptop, chọn kênh, cho phép. Xong sẽ có `du_lieu/token.json`.

Lưu ý: app ở chế độ **Testing** thì token hết hạn sau **7 ngày**. Anh vào OAuth consent screen bấm **Publish app** để hết hạn chế này (chỉ mình anh dùng nên không cần Google xác minh; sẽ hiện cảnh báo "chưa xác minh", anh chọn Advanced > tiếp tục).

## 4. Chạy thử

```bash
cd ~/automaiton
.venv/bin/python -m kenh_audio thu
```

Truyện 2 chương ngắn, không đăng, để kiểm tra máy.

## 4b. Chọn giọng đọc

Mặc định đọc bằng VieNeu-TTS (offline, chạy CPU), giọng nữ "Ngọc Linh" (Bắc, kể chuyện).

```bash
.venv/bin/python -m kenh_audio nghe-thu
```

Lệnh tạo file nghe thử mọi giọng nữ trong `dau_ra/nghe_thu/`. Tải về laptop bằng `scp`
(chạy trên laptop): `scp -r user@IP_VPS:~/automaiton/dau_ra/nghe_thu .`. Nghe rồi sửa `vieneu_voice` trong `kenh_audio/cau_hinh.toml`
(tên file chính là tên giọng, dấu `_` là khoảng trắng).

Muốn giọng riêng: thu 5-10 giây giọng của chính mình (hoặc người đã đồng ý cho dùng) vào `du_lieu/giong_mau.wav`,
rồi đặt `vieneu_ref_audio = "du_lieu/giong_mau.wav"`. Không dùng giọng sao chép từ kênh khác.

## 5. Làm thật

```bash
.venv/bin/python -m kenh_audio lam --so-video 3
```

Làm 3 video rồi đăng hẹn giờ. Thêm `--khong-dang` nếu chỉ muốn làm video mà chưa đăng.

## 6. Xem nhật ký và timer

```bash
tail -f du_lieu/nhat_ky.log
systemctl --user list-timers
```

## 7. Đổi cấu hình

Sửa `kenh_audio/cau_hinh.toml`:

- Giờ đăng: `[youtube] gio_dang = ["20:00"]` (thêm `"11:00"` nếu muốn 2 video/ngày).
- Giọng đọc: `[giong] voice`, `rate`, `pitch`.
- Số video mỗi đêm: `[chung] so_video_moi_lan`.

Không cần sửa code, lần chạy sau tự áp dụng.

## 8. Hạn mức YouTube API

Mỗi project Google Cloud có 10.000 đơn vị/ngày, mỗi lần tải lên tốn khoảng 1.600 đơn vị, nên tối đa khoảng **6 video/ngày**. Hết hạn mức thì agent dừng đăng và để lại lần sau.

## 9. Thời gian ước tính (VPS 4 CPU)

- Viết truyện: khoảng 1 đến 1,5 giờ mỗi video.
- Giọng đọc: khoảng 10 phút.
- Dựng video: khoảng 15 phút.
