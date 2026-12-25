# Kênh tài chính "Money in Order" (`tai_chinh`)

Tiếng Anh, giọng nam `am_michael`, nền giấy kẻ sổ kế toán, hình tự vẽ (không dùng ảnh hay logo). Mọi giờ là giờ New York, tự đổi theo mùa.

| Video | Giờ New York | Giờ VN mùa đông |
|---|---|---|
| Short ~1 phút (5 mỗi ngày: 4 mẹo + 1 tin tiền) | 16:00, 17:30, 19:00, 20:30, 22:00 | 04:00, 05:30, 07:00, 08:30, 10:00 hôm sau |
| Video dài ~25 phút: bản dài ~5 phút của 5 chủ đề hôm trước | 09:00 | 21:00 |

## Cài lên VPS
```bash
curl -fsSL https://raw.githubusercontent.com/bangtang7478/automaiton/kenh-tai-chinh/kenh_chung/cai_nhanh.sh | KENH_NHANH=kenh-tai-chinh KENH_THU_MUC=$HOME/automaiton-tai-chinh bash
```
Cần Ollama và mô hình `qwen2.5:7b`. Sau đó: `kenh` → chọn kênh → 1 đăng nhập YouTube → 2 làm thử → 7 cài lịch.

## Chạy thế nào
- Mỗi 30 phút chạy một lần, làm tối đa một chủ đề cho khung trống gần nhất: Short ~1 phút (viết 2 nửa cho đủ dài) và bản dài ~5 phút cùng chủ đề (7 phần: câu hỏi, ý chính, phép tính, nếu không làm, vì sao hiệu quả, cẩn thận, bước tiếp theo; tin thì 5 phần). Mỗi phần kiểm số liệu như Short; dưới `phan_toi_thieu` = 4 phần đạt thì video dài dùng Short thay (mẹo làm trước tới 20 giờ; khung tin `khung_tin` chỉ làm trong 3 giờ trước giờ đăng để tin còn mới).
- Mẹo: lấy lần lượt từ `chu_de.json` (240 chủ đề, 12 nhóm, xoay vòng). Con số trên hình đã soạn sẵn và tính đúng; mô hình chỉ viết lời theo khung, con số lạ bị loại.
- Tin: Fed, CBS, NPR, Fox Business, Washington Post, NYT, MarketWatch, Kiplinger, NerdWallet, Money Talks News. Tin của báo lớn một nguồn là đủ nếu tiêu đề nói thẳng chuyện tiền; trang mẹo phải có thêm nguồn khác. Bỏ tin chính trị, đảng phái, tin nước ngoài, tâm sự cá nhân. Không có tin đạt thì khung đó làm mẹo.
- Kịch bản tin được dò số với bài nguồn, cấm thêm "decade/double/triple…" nếu nguồn không nói, cấm nêu tên đảng/chính trị gia; sai thì viết lại tối đa 3 lần rồi bỏ.
- 01:00: ghép bản dài của các chủ đề hôm qua (ít nhất `dai_toi_thieu` = 3 chủ đề) thành video ngang 16:9 ~25 phút, mỗi chủ đề một chương, hẹn 09:00.
- Mô tả mọi video có câu miễn trừ (`mien_tru`): chỉ để học, không phải lời khuyên tài chính.
- Thời gian đầu nên xem lại video trong YouTube Studio trước giờ đăng.

## Sửa
`cau_hinh.toml`: giờ đăng (`[youtube] gio_dang`, `gio_short`), khung nào là tin (`[tai_chinh] khung_tin`, đếm từ 0), câu miễn trừ, tên kênh. Thêm chủ đề: thêm dòng vào `chu_de.json` theo đúng mẫu có sẵn.
