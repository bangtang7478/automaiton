# Thiết kế hệ thống đa kênh (đã chốt 11/12/2026)

Mỗi kênh một nhánh Git. Nhánh `kenh-chung` chứa lõi dùng chung `kenh_chung/`; nhánh kênh tách ra từ `kenh-chung` và thêm thư mục kênh của mình. Kênh người que và kênh phốt đã bỏ (17/12/2026). Nhánh `kenh-audio-trung-sinh` giữ nguyên code nhưng tạm dừng (18/12): `kenh cap-nhat` hoặc cài lịch bất kỳ kênh nào sẽ tự tắt timer `kenh-audio` và `kenh-tin_khoa_hoc-*` (danh sách ở `dang_ky.KENH_DA_BO`).

## Các kênh

| Nhánh | Gói | Ngôn ngữ, giọng | Định dạng | Giờ đăng (giờ VN) |
|---|---|---|---|---|
| ~~kenh-tin-khoa-hoc~~ (đã bỏ 17/12, thay bằng kenh-tin-cong-nghe; lịch tự gỡ khi cài/cập nhật) | `kenh_tin_khoa_hoc` | EN, Kokoro `am_michael` | Short 45–60s khi có tin nóng (tối đa 3/ngày) + 1 video dài tổng hợp 8–12 phút/ngày (bỏ nếu < 3 tin) | Short: ngay khi xong; dài: 08:00 |
| kenh-lich-su | `kenh_lich_su` | EN, Kokoro `bm_george` | 1 video dài 10–12 phút + 1 Short 30–45s cùng tập, lịch sử thế giới theo dòng thời gian | 07:00 (Short cùng tập sau đó 12 tiếng, 19:00) |
| kenh-tin-viet | `kenh_tin_viet` | VI, VieNeu "Minh Đức" | Short 45–60s khi có tin (tối đa 4/ngày) + video dài tổng hợp | Short: ngay; dài: 20:00 |
| kenh-sach-kinh-dien | `kenh_sach_kinh_dien` | EN, Kokoro `bm_lewis` | 1 video 10–12 phút/ngày giải thích một cuốn sách kinh điển hết bản quyền, không Short | dựng 05:30, đăng 23:00 (11:00 New York) |
| kenh-lua-dao | `kenh_lua_dao` | EN, Kokoro `am_adam` | 1 video 6–8 phút + 1 Short/ngày cảnh báo lừa đảo (FTC, FBI IC3, CISA...) | dựng 07:30; dài 00:00, Short 09:00 (12:00 và 21:00 New York) |
| kenh-trai-dat | `kenh_trai_dat` | EN, Kokoro `am_onyx` | 1 video 5–8 phút + 1 Short/ngày: động đất, núi lửa, bão (USGS, NASA EONET, NOAA) | dựng 19:00; dài 06:30, Short 01:00 (18:30 và 13:00 New York) |
| (giữ nguyên) | Băng Băng Audio | VI, Ngọc Huyền | ~1 giờ | 11:00 và 19:00 |

Giờ đăng tính theo người xem Mỹ cho kênh tiếng Anh (07:00 VN = 19:00 New York).

## Nguyên tắc nội dung
- Chỉ nguồn chính thống: tin phải có trong danh sách nguồn cho phép của kênh. Tin VN thường cần ≥ 2 nguồn cùng đưa; nguồn cơ quan nhà nước / tổ chức khoa học thì 1 nguồn là đủ.
- Chỉ lấy tin đăng trong 24 giờ qua; không bao giờ làm lại tin đã làm (SQLite: url + tiêu đề gần giống).
- Kịch bản viết bằng Ollama cục bộ (không tốn token API), chỉ dùng dữ kiện trong bài nguồn. Bước tự kiểm (`kiem_dinh`) dò mọi con số, năm, tên riêng trong kịch bản phải có trong văn bản nguồn; sai thì viết lại, quá số lần thì bỏ tin.
- Ảnh/video chỉ lấy loại không cần ghi nguồn: NASA/JPL/NOAA/USGS (phạm vi công cộng của chính phủ Mỹ), Wikimedia Commons chỉ PD/CC0. Không dùng ảnh người thật cho tin nhạy cảm. Không chữ ghi nguồn trên hình; nguồn lưu nội bộ `du_lieu/nguon_noi_bo/`.
- Tránh "nội dung sản xuất hàng loạt": mỗi video có phần giải thích/bối cảnh, đồ hoạ theo tin (thẻ số, bản đồ, mốc thời gian), cấu trúc mở đầu thay đổi, ưu tiên footage động; số lượng vừa phải.

## Lịch máy và ưu tiên
- Săn tin: systemd timer mỗi 30 phút (tin khoa học 24/24, tin Việt 06:00–23:00). Việc săn tin giữ khoá ưu tiên `kenh_chung.khoa`.
- Dựng bản tin dài: tin Việt 18:30–19:45 → đăng 20:00; tin khoa học dựng 06:00–07:45 → đăng 08:00.
- Lịch sử dựng từ 21:00 với `nice -n 19` + `ionice -c3`, luôn làm trước cho 1–2 ngày sau; giữa các bước gọi `khoa.nhuong_uu_tien()` để tạm dừng khi kênh tin đang chạy.
- Băng Băng Audio: 01:00–05:00 như cũ.
- Video đã đăng xong thì xoá bản cục bộ (ổ đĩa ít). Ollama chỉ bật khi viết kịch bản, xong thì tắt.
- Mỗi kênh một project Google Cloud và một token YouTube riêng (hạn mức 10.000 đơn vị/ngày/project). Trước khi project được duyệt kiểm định, video bị khoá riêng tư → agent xuất `dang_tay.txt`.
