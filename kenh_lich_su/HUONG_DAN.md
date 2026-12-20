# Kênh Lịch sử thế giới (`lich_su`)

Mỗi ngày hai tập theo dòng thời gian, tiếng Anh, giọng nam `bm_george`, mỗi tập một video 10–12 phút, đăng 08:30 và 14:30 giờ New York (mùa đông là 20:30 và 02:30 giờ VN, mùa hè sớm hơn 1 tiếng). Không có Short.

## Cài lên VPS
```bash
curl -fsSL https://raw.githubusercontent.com/bangtang7478/automaiton/kenh-lich-su/kenh_chung/cai_nhanh.sh | KENH_NHANH=kenh-lich-su KENH_THU_MUC=$HOME/automaiton-lich-su bash
```
Cài ở thư mục riêng nên không đụng các kênh khác. Lệnh `kenh` sẽ trỏ về bản vừa cài; muốn mở kênh ở thư mục khác thì gọi thẳng, ví dụ `~/automaiton/kenh_chung/kenh.sh`.
Cần có Ollama và mô hình `qwen2.5:7b` (RAM trống khoảng 6 GB lúc viết). Sau đó: `kenh` → chọn kênh → 1 đăng nhập YouTube → 2 làm thử → 7 cài lịch.

## Chạy thế nào
- 21:00 mỗi tối (mức ưu tiên thấp nhất, tự dừng khi kênh tin đang chạy): làm tối đa 3 tập cho tới khi có sẵn 4 tập (2 ngày), tải lên và hẹn giờ. Một tập mất khoảng 1,5–2 giờ trên máy 2 nhân.
- Mất điện hoặc lỗi giữa chừng: lần sau viết tiếp từ chương dang dở. Một tập hỏng 3 đêm liền thì bỏ qua, ghi lại trong tiến độ.
- Kịch bản lấy dữ kiện từ bài Wikipedia của tập; từng câu được dò lại năm, con số, tên riêng với bài nguồn, câu lạ, câu lặp, câu sáo rỗng bị bỏ.
  Bộ dò không hiểu nghĩa: câu dùng đúng tên đúng số nhưng ghép sai quan hệ vẫn có thể lọt, nên xem qua `dau_ra/lich_su/tap_NNN/kich_ban.json` trước giờ đăng.
- Ảnh chỉ lấy loại phạm vi công cộng/CC0: Wikimedia Commons, The Met, Cleveland Museum of Art. Nguồn lưu nội bộ ở `du_lieu/lich_su/nguon_noi_bo/`.

## Sửa nội dung
- `danh_sach_tap.txt`: số | tiêu đề | trang Wikipedia; trang phụ. Thêm tập thì nối vào cuối (126 tập đủ khoảng 63 ngày, làm hết kênh sẽ tự nghỉ).
- `hinh_tap.txt`: số | cụm tìm ảnh cho tập đó (tiếng Anh, cụm đầu là hình tiêu biểu nhất).
- `cau_hinh.toml`: độ dài, giờ đăng (`gio_dang`), bật Short (`co_short`), màu.
