# Hướng dẫn dùng hệ thống kênh YouTube tự động (dành cho người không rành lập trình)

Chỉ cần copy từng khối lệnh bên dưới, dán vào cửa sổ dòng lệnh (terminal) rồi bấm Enter. Mọi lệnh chạy trên VPS Ubuntu 24.04 (kết nối bằng `ssh root@<IP-VPS>`).

## 1. Cài đặt (làm 1 lần, mất 15-25 phút)
```bash
curl -fsSL https://raw.githubusercontent.com/bangtang7478/automaiton/kenh-chung/kenh_chung/cai_nhanh.sh | bash
```
Lệnh này tự cài ffmpeg, font có dấu, Python, thư viện, tải model giọng đọc và tạo lệnh tắt `kenh`.
Muốn cập nhật sau này: chạy lại đúng lệnh trên, hoặc gõ `kenh cap-nhat`.

Mỗi kênh nằm ở một nhánh riêng. Để cài kênh nào, chạy lại lệnh với tên nhánh đó, ví dụ:
```bash
curl -fsSL https://raw.githubusercontent.com/bangtang7478/automaiton/kenh-tin-khoa-hoc/kenh_chung/cai_nhanh.sh | KENH_NHANH=kenh-tin-khoa-hoc bash
```

## 2. Dùng hằng ngày
Gõ:
```bash
kenh
```
Menu hiện ra: chọn số kênh, rồi chọn việc cần làm:

| Số | Việc |
|---|---|
| 1 | Đăng nhập YouTube (làm 1 lần cho mỗi kênh) |
| 2 | Làm thử 1 video, KHÔNG đăng (để xem chất lượng) |
| 3 | Xem trạng thái máy, lịch, hàng đợi |
| 4 | Xem video đang chờ đăng |
| 5 | Xem nhật ký đang chạy (Ctrl+C để thoát) |
| 6 | Bật/tắt lịch tự chạy |
| 7 | Cài lại lịch sau khi sửa cấu hình |
| 8 | Kiểm tra YouTube đã duyệt kiểm định chưa |
| 9 | Cập nhật code mới nhất |

Hoặc gõ thẳng, ví dụ `kenh trang-thai tin_khoa_hoc`, `kenh lam-thu tin_viet`, `kenh danh-sach`.

## 3. Đăng nhập YouTube cho từng kênh
Mỗi kênh cần một project Google Cloud riêng (hạn mức 10.000 đơn vị/ngày/project) và một file `client_secret.json` riêng.

1. Vào https://console.cloud.google.com, tạo project mới cho kênh, bật "YouTube Data API v3".
2. Mục "Credentials" tạo "OAuth client ID" loại **Desktop app**, tải file JSON về.
3. Màn hình đồng ý OAuth: bấm **Publish app** (nếu để chế độ Testing, đăng nhập hết hạn sau 7 ngày).
4. Copy file lên VPS, đổi `<ma>` thành mã kênh (ví dụ `tin_khoa_hoc`) và `<IP-VPS>` thành địa chỉ máy (chạy trên laptop):
```bash
scp client_secret.json root@<IP-VPS>:~/automaiton/du_lieu/<ma>/client_secret.json
```
   (nếu thư mục chưa có, trên VPS chạy trước: `mkdir -p ~/automaiton/du_lieu/<ma>`)
5. Gõ `kenh`, chọn kênh, chọn **1) Đăng nhập YouTube**. Màn hình hiện 2 bước:
   - Mở PowerShell mới trên laptop, chạy đúng lệnh `ssh -L <cổng>:localhost:<cổng> root@<IP-VPS>` mà nó in ra, để cửa sổ đó mở.
   - Mở link nó in ra bằng Chrome trên laptop, chọn đúng kênh YouTube, bấm Allow.
6. Thấy "Đã lưu token" là xong. Token riêng của từng kênh nằm ở `du_lieu/<ma>/token.json` (đừng gửi cho ai).

## 4. Vì sao video chưa tự đăng được lúc đầu?
Project Google Cloud chưa qua "kiểm định API" của YouTube thì mọi video tải lên bằng API bị khoá ở chế độ **riêng tư**. Trong lúc chờ:
- Hệ thống vẫn làm video và để sẵn file cùng `dang_tay.txt` (tiêu đề, mô tả, thẻ, giờ đăng) trong thư mục `dau_ra/<ma>/`.
- Anh mở YouTube Studio, tải file lên và dán nội dung từ `dang_tay.txt`. Đăng xong gõ `kenh xac-nhan-dang-tay <ma> <số #>` (xem số # ở mục 4 của menu) để xoá file cho đỡ tốn ổ đĩa.
- Mỗi ngày hệ thống tự thử 1 video 3 giây (tốn khoảng 1.650 đơn vị hạn mức rồi xoá ngay) để biết YouTube đã duyệt chưa; duyệt rồi thì tự đăng. Muốn kiểm tra ngay: menu mục 8.

## 5. Lịch tự chạy
Mỗi kênh có 3 việc, tự chạy theo giờ Việt Nam khi bật lịch (menu mục 6/7):
- **Săn tin**: mỗi 30 phút, trong khung giờ của kênh.
- **Dựng nền**: mỗi tối (thường 21:00), chạy ở mức ưu tiên thấp và tự nhường khi kênh tin đang làm việc.
- **Đăng**: mỗi 15 phút kiểm tra hàng đợi và đăng/hẹn giờ.
Chỉnh giờ: tạo file `du_lieu/<ma>/cau_hinh_rieng.toml` (menu có sẵn lối sửa), ví dụ:
```toml
[lich]
dung_nen_luc = "22:00"
[youtube]
gio_dang = ["07:00"]
```
rồi chọn mục 7 để cài lại lịch. Muốn lịch chạy cả khi tắt SSH, hệ thống đã tự bật `linger`.

## 6. Ollama (viết kịch bản) và dung lượng ổ đĩa
- Các kênh tin dùng Ollama cục bộ để viết kịch bản (không tốn tiền API). Cài một lần:
```bash
curl -fsSL https://ollama.com/install.sh | sh
```
  Hệ thống tự bật Ollama khi cần viết và tắt khi xong để trả RAM.
- Video đăng thành công được xoá bản trên máy. Nếu ổ trống ít hơn 12 GB, hệ thống sẽ không làm video mới (menu mục 3 báo cảnh báo).

## 7. Khi gặp sự cố
- Xem nhật ký: menu mục 5, hoặc `tail -n 100 ~/automaiton/du_lieu/<ma>/nhat_ky.log`.
- "Token hết hạn": đăng nhập lại (mục 1).
- "Hết hạn mức": hệ thống tự dừng và thử lại hôm sau, không cần làm gì.
- Chạy kiểm tra toàn bộ code (cho người viết code): `cd ~/automaiton && .venv/bin/python -m pytest kenh_chung/tests`.
- Quy tắc nội dung (nguồn tin, ảnh không cần ghi nguồn, lịch giờ đăng) xem `THIET_KE_DA_KENH.md`; hàm dành cho người viết kênh mới xem `kenh_chung/API.md`.

## Kiểu dựng hình mới (17/12/2026)

Mỗi câu đọc giờ có một cảnh động khớp nội dung: con số đếm lên, bản đồ phóng tới địa phương, câu lớn sáng dần theo giọng kèm hình vẽ nét, hoặc ảnh/clip thật lia máy. Bật tắt trong `du_lieu/<kênh>/cau_hinh_rieng.toml`:

```toml
[phong_cach]
do_hoa_dong = true       # false = thẻ tĩnh kiểu cũ
chuyen_canh = true
anh_tran = true
phu_de_sang_tu = true
hieu_ung_am = true
tu_kiem = true           # dựng xong tự soi khung đen, câm tiếng; hỏng thì không đăng
```

- Thêm hình vẽ nét: khai nét trong `do_hoa_dong.HINH`, từ khoá trong `bien_tap.TU_HINH`.
- Font Be Vietnam Pro kèm theo gói (giấy phép OFL, xem `phong_chu/OFL.txt`). Nhạc và hiệu ứng do `am_thanh.py` tự tổng hợp, không dùng mẫu có bản quyền.
- Kỹ thuật tham khảo: ClaudeAnimationBase, Lemo-Opuscar, onetake, awesome-opus5-5-videos. Chỉ học cách làm, viết lại từ đầu; không chép code hay tài liệu (onetake và tài liệu Lemo-Opuscar không cho dùng thương mại).
- Cập nhật trên VPS: `kenh cap-nhat`. Giọng VieNeu cần `tokenizers<1` (đã ghim trong `requirements.txt`); nếu cập nhật tay thì chạy `.venv/bin/pip install -r kenh_chung/requirements.txt`.
