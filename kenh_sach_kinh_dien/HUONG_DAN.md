# Kênh Sách kinh điển (`sach_kinh_dien`) — Classic Books Explained

Mỗi ngày một tập, tiếng Anh, giọng nam Anh `bm_lewis`: giải thích và phân tích một cuốn sách kinh điển đã hết bản quyền ở Mỹ. Video 10–12 phút, KHÔNG đọc nguyên văn sách; cấu trúc: câu hỏi mở đầu (kiểu mở đầu đổi theo tập), tác giả và thời đại, cốt truyện 3 hồi, 3 chủ đề, vì sao còn đáng đọc hôm nay, câu hỏi kết. Chỉ trích 2–3 câu ngắn nguyên văn. Đăng 11:00 giờ New York (mùa đông là 23:00 giờ VN). Không có Short.

## Cài lên VPS
```bash
curl -fsSL https://raw.githubusercontent.com/bangtang7478/automaiton/kenh-sach-kinh-dien/kenh_chung/cai_nhanh.sh | KENH_NHANH=kenh-sach-kinh-dien KENH_THU_MUC=$HOME/automaiton-sach bash
```
Cài ở thư mục riêng nên không đụng các kênh khác. Cần Ollama và mô hình `qwen2.5:7b` (RAM trống khoảng 6 GB lúc viết). Sau đó: `kenh` → chọn kênh → 1 đăng nhập YouTube → 2 làm thử → 7 cài lịch.

## Làm thử không cần Ollama
`python -m kenh_sach_kinh_dien mau [thư_mục_ra]` dựng video ngắn (~1 phút) từ `kich_ban_mau.json` (Frankenstein, viết tay): đọc giọng thật, lấy ảnh PD/CC0 thật, không đăng.

## Chạy thế nào
- 17:30 giờ New York (05:30 giờ VN mùa đông), mức ưu tiên thấp nhất, tự nhường các kênh tin: dựng tối đa 2 tập mỗi lần cho tới khi có sẵn 2 tập chờ đăng, tải lên và hẹn giờ 11:00. Một tập mất khoảng 1,5–2 giờ trên máy 2 nhân.
- Mất điện hoặc lỗi giữa chừng: lần sau viết tiếp từ chương dang dở. Một tập hỏng 3 lần liền thì bỏ qua, ghi lại trong tiến độ.
- Kịch bản lấy dữ kiện từ bài Wikipedia của sách và của tác giả; từng câu được dò lại năm, con số, tên riêng với bài nguồn, câu lạ, câu lặp, câu sáo rỗng bị bỏ. Bộ dò không hiểu nghĩa nên nên xem qua `dau_ra/sach_kinh_dien/tap_NNN/kich_ban.json` trước giờ đăng.
- Trích dẫn là câu nguyên văn chọn từ văn bản gốc của sách (code lấy, mô hình chỉ chọn số thứ tự), không do mô hình viết. Tên nguồn văn bản không bao giờ lên video, tiêu đề hay mô tả.
- Ảnh chỉ lấy loại phạm vi công cộng/CC0 (Wikimedia Commons, Met); thiếu ảnh thì dùng thẻ chữ, thẻ trích dẫn, sơ đồ tên riêng do code vẽ. Nguồn lưu nội bộ ở `du_lieu/sach_kinh_dien/nguon_noi_bo/`.

## Sửa nội dung
- `danh_sach_tap.txt`: số | ID Gutenberg | tên sách | tác giả | trang Wikipedia sách ; trang tác giả. Chỉ thêm sách xuất bản trước 1929. Hiện có 161 sách (đủ khoảng 5 tháng; làm hết thì kênh tự nghỉ).
- `cau_hinh.toml`: độ dài từng phần, giờ đăng (`gio_dang`), giờ dựng (`dung_nen_luc`), màu, giọng (`voice`).
