# Kênh tin AI và công nghệ (`tin_cong_nghe`)

Tiếng Anh, giọng nam `am_michael`, hình đồ hoạ tự vẽ (không dùng ảnh hay logo của báo và hãng). Mọi giờ là giờ New York, tự đổi theo mùa.

| Video | Giờ New York | Giờ VN mùa đông |
|---|---|---|
| Bản tổng hợp 5 tin | 08:15 | 20:15 |
| Short (tối đa 3, chỉ khi có tin đủ nóng) | 16:45, 18:15, 19:45 | 04:45, 06:15, 07:45 hôm sau |

## Cài lên VPS
```bash
curl -fsSL https://raw.githubusercontent.com/bangtang7478/automaiton/kenh-tin-cong-nghe/kenh_chung/cai_nhanh.sh | KENH_NHANH=kenh-tin-cong-nghe KENH_THU_MUC=$HOME/automaiton-tin-ai bash
```
Cần Ollama và mô hình `qwen2.5:7b` (RAM trống khoảng 6 GB lúc viết). Sau đó: `kenh` → chọn kênh → 1 đăng nhập YouTube → 2 làm thử → 7 cài lịch.
Kênh này thay cho Tin khoa học: nếu VPS đang chạy `tin_khoa_hoc` thì tắt lịch của nó trước.

## Chạy thế nào
- Mỗi 30 phút gom bài mới, gộp các bài cùng một chuyện. Tin của chính hãng chỉ cần một nguồn; tin chỉ có trên báo phải có ít nhất 2 báo cùng đưa.
- Trước mỗi khung Short 3 giờ, lấy tin nóng nhất lúc đó, viết, dựng, tải lên và hẹn đúng khung. Không có tin đủ điểm thì bỏ khung đó.
- `[lich] dung_nen_luc`: chọn 5 tin lớn nhất, dựng bản tổng hợp, hẹn 08:15.
- Con số, tên riêng trong kịch bản được dò lại với bài nguồn; sai thì viết lại tối đa 2 lần rồi bỏ tin. Bộ dò không hiểu nghĩa, nên thời gian đầu cần người xem lại video trước giờ đăng.
- Kiểm nguồn tin còn sống: `.venv/bin/python -m kenh_tin_cong_nghe.kiem_feed`

## Sửa
`cau_hinh.toml`: giờ đăng (`gio_dang`, `gio_short`), độ nóng để làm Short (`diem_short`), tên kênh (`ten`, `dong_ten`), màu.
