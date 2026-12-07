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

## 2. Liên kết YouTube (làm một lần, trên laptop)

**Quan trọng:** video tải lên bằng API từ project Google Cloud *chưa qua kiểm duyệt* của YouTube sẽ bị khóa ở chế độ
riêng tư vĩnh viễn. Vì vậy cấu hình để `da_qua_kiem_duyet = false`: agent vẫn làm video nhưng không tự đăng, anh đăng tay
cho tới khi YouTube duyệt project (bước 2.6); khi đó agent tự phát hiện và tự đăng, không cần đổi cấu hình.

2.1. Vào https://console.cloud.google.com → chọn project → **New Project**, đặt tên `kenh-audio` → Create.

2.2. Menu **APIs & Services → Library** → tìm **YouTube Data API v3** → **Enable**.

2.3. Menu **Google Auth Platform** (cũ gọi là OAuth consent screen) → **Get started**:
  - App name: `Kenh Audio Uploader`, User support email: email của anh.
  - Audience: **External**. Contact email: email của anh → Create.
  - **Branding**: Application home page `https://github.com/bangtang7478/automaiton`,
    Privacy policy `https://github.com/bangtang7478/automaiton/blob/privacy-policy/PRIVACY.md` → Save.
  - **Audience → Test users → Add users**: thêm đúng email Google đang sở hữu kênh YouTube.
  - **Data Access → Add or remove scopes**: tick `.../auth/youtube.upload` và `.../auth/youtube` → Update → Save.
  - **Audience → Publish app** (nếu nút bấm được). Còn ở chế độ Testing thì đăng nhập hết hạn sau 7 ngày,
    phải chạy lại `kenh dang-nhap` mỗi tuần.

2.4. **Google Auth Platform → Clients → Create client** → Application type **Desktop app** → Create →
**Download JSON**. Đổi tên file thành `client_secret.json`.

2.5. Copy lên VPS (chạy trong PowerShell trên laptop, ở thư mục chứa file):

```powershell
scp client_secret.json root@<IP-VPS>:~/automaiton/du_lieu/
```

2.6. Xin kiểm duyệt để video được công khai: mở form **YouTube API Services - Audit and Quota Extension**
(https://support.google.com/youtube/contact/yt_api_form), chọn yêu cầu kiểm duyệt, điền số project (Project number ở
trang chủ Cloud Console), mô tả: công cụ cá nhân tự đăng video lên kênh của chính mình, không thu thập dữ liệu người khác.
Duyệt có thể mất vài tuần. Được duyệt thì anh không cần làm gì: agent tự phát hiện (mỗi ngày tự thử tải 1 video 3 giây
rồi xóa ngay) và tự chuyển sang đăng hẹn giờ 11:00/19:00. Mỗi lần thử tốn ~1.650 đơn vị hạn mức (tải lên 1.600 + xóa 50),
chỉ 1 lần/ngày. Muốn kiểm tra ngay: `kenh kiem-tra-duyet`. Tắt tự kiểm tra: `tu_kiem_tra_duyet = false`.

## 3. Đăng nhập YouTube trên VPS

Cần đường hầm để link đăng nhập mở được trên laptop:

1. Trên laptop mở PowerShell **mới**: `ssh -L 8080:localhost:8080 root@<IP-VPS>` (giữ cửa sổ này).
2. Trong cửa sổ đó gõ `kenh` → chọn **3**.
3. Copy đường link hiện ra, dán vào Chrome trên laptop, chọn đúng tài khoản/kênh YouTube → Continue
   (màn hình "Google hasn't verified this app" thì bấm **Advanced → Go to Kenh Audio Uploader**) → Allow.
4. Thấy báo đăng nhập thành công là xong; token lưu ở `du_lieu/token.json`.

## 3b. Đăng tay trong lúc chờ kiểm duyệt

`kenh trang-thai` liệt kê video "XONG, chờ đăng tay". Tải về laptop (PowerShell):

```powershell
scp -r root@<IP-VPS>:~/automaiton/dau_ra/<mã-video> .
```

Mở YouTube Studio → Tạo → Tải video lên `video.mp4`, dán tiêu đề/mô tả/thẻ từ `dang_tay.txt`, ảnh bìa `thumbnail.jpg`,
mục "Nội dung bị thay đổi/tổng hợp" chọn **Có**, rồi Lên lịch.
Đăng xong xóa thư mục đó trên VPS để đỡ tốn ổ: `rm -r ~/automaiton/dau_ra/<mã-video>`.

Khi YouTube duyệt project, agent tự chuyển sang tự đăng, kể cả các video đang chờ đăng tay: video nào đã có trên kênh
(trùng tiêu đề) thì bỏ qua, chưa có thì tải lên hẹn giờ (giữ giờ đã giữ chỗ nếu còn hạn, không thì lấy khung 11:00/19:00 kế tiếp).
`kenh trang-thai` hiện dòng "Đăng tự động" cho biết đã bật chưa.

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

- Giờ đăng: `[youtube] gio_dang = ["11:00", "19:00"]` (mặc định 11h trưa và 7h tối; `so_video_moi_lan = 2` để mỗi đêm làm đủ 2 video).
- Giọng đọc: `[giong] voice`, `rate`, `pitch`.
- Số video mỗi đêm: `[chung] so_video_moi_lan`.

Không cần sửa code, lần chạy sau tự áp dụng.

## 8. Hạn mức YouTube API

Mỗi project Google Cloud có 10.000 đơn vị/ngày, mỗi lần tải lên tốn khoảng 1.600 đơn vị, nên tối đa khoảng **6 video/ngày**. Hết hạn mức thì agent dừng đăng và để lại lần sau.

## 9. Thời gian ước tính (VPS 4 CPU)

- Viết truyện: khoảng 2 đến 4 giờ mỗi video.
- Giọng đọc: khoảng 1 đến 2 giờ mỗi video.
- Dựng video: khoảng 15 phút.
- 2 video mỗi đêm: khoảng 6 đến 12 giờ tính từ 01:00, video đầu thường xong trước 09:00 nên kịp 11:00; nếu xong muộn hơn thì tự dời sang khung 19:00 kế tiếp.
- Dung lượng: khoảng 1,5 đến 2,6 GB mỗi video khi đang chờ đăng tay (chưa bị xóa). Xóa thư mục đã đăng tay trong `dau_ra/` để lấy lại chỗ; dưới 12 GB trống thì agent không tạo video mới.
