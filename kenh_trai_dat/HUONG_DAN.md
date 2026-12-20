# Kênh Earth Today (`kenh_trai_dat`, mã `trai_dat`)

Mỗi ngày 1 video dài 5-8 phút (3-5 sự kiện tự nhiên trong 48 giờ qua: bản đồ, thẻ số liệu, giải thích khoa học, mục "Earth explained")
và 1 Short 30-50 giây về sự kiện lớn nhất. Dưới 3 sự kiện đáng kể thì làm video giải thích một chủ đề trong `chu_de.json` (160 chủ đề, mỗi chủ đề có URL nguồn USGS/NOAA/NASA).

## Cài đặt
1. Cần lõi `kenh_chung` (nhánh `kenh-chung`), Ollama với `qwen2.5:7b`, model Kokoro (tự tải lần đầu), ffmpeg.
2. Đặt email thật trong `du_lieu/trai_dat/cau_hinh_rieng.toml`:
   ```
   [chung]
   email_lien_he = "ban@example.com"
   ```
3. Đăng nhập YouTube một lần: `python -m kenh_chung dang-nhap trai_dat` (project Google Cloud và token riêng của kênh).
4. Cài lịch: `python -m kenh_chung lich trai_dat` (hoặc `kenh cap-nhat`).

## Làm thử (không đăng)
- Có Ollama: `python -m kenh_chung lam-thu trai_dat` -> 1 Short từ sự kiện lớn nhất hiện có.
- Không cần Ollama: `python -m kenh_trai_dat.lam_mau /duong/dan/ra` dựng video mẫu từ `kich_ban_mau.json` (dữ liệu USGS thật + kịch bản viết tay).

## Lịch (giờ New York; mùa đông 07:00 NY = 19:00 VN)
| Việc | Khi nào | Ghi chú |
|---|---|---|
| san-tin | mỗi giờ, 24/24 | chỉ tải dữ liệu vào `du_lieu/trai_dat/kho.json`, nhẹ |
| dung-nen | 07:00 | nice 19, nhường kênh ưu tiên cao hơn; dựng video dài + Short, xếp hàng đăng |
| đăng | video dài 18:30, Short 13:00 | danh mục 28 (Science & Technology) |

## Nguồn dữ liệu (chỉ chính phủ Mỹ, phạm vi công cộng)
USGS GeoJSON (`4.5_day`, `significant_week`), NASA EONET v3, NOAA NHC RSS (khi có bão). Một nguồn lỗi thì bỏ qua nguồn đó, các nguồn còn lại vẫn chạy.
Trang `www.usgs.gov` có thể bị chặn từ một số máy nên các chủ đề dùng `pubs.usgs.gov`, `earthquake.usgs.gov`, `volcanoes.usgs.gov`.

## Quy tắc nội dung
- Câu số liệu (vị trí, độ lớn, độ sâu, thẻ số) sinh từ dữ liệu bằng mẫu câu, không do mô hình viết. Mô hình chỉ viết hook, giải thích khoa học, bối cảnh;
  mọi số, ngày, tên riêng phải có trong dữ liệu + tóm tắt kiến tạo (`kien_thuc.json`) + trang nền USGS/NASA/NOAA, nếu không thì viết lại hoặc bỏ sự kiện.
- Giọng bình tĩnh; cấm từ thương vong, giật gân nếu nguồn không có, tối đa một câu; không dùng ảnh người bị nạn.
- Không làm lại sự kiện đã làm (SQLite theo URL sự kiện) và chủ đề đã làm. Giọng: Kokoro `am_onyx`.
- Không ghi nguồn lên hình; hình do code vẽ từ Natural Earth (phạm vi công cộng). Ảnh NASA tuỳ chọn: `[su_kien] dung_anh_nasa = true`.

## Kiểm tra
`python -m pytest -q kenh_trai_dat/tests kenh_chung/tests`
