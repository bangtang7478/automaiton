# Kênh cảnh báo lừa đảo (`lua_dao`)

Tiếng Anh, giọng nam Mỹ Kokoro `am_adam`, người xem ở Mỹ. Mỗi ngày 1 chủ đề: video dài 6-8 phút + 1 Short cùng chủ đề. Đồ hoạ do code vẽ (điện thoại giả lập có khoanh đỏ, thẻ Red flag, checklist, sơ đồ dòng tiền), tin lừa giả lập chỉ dùng tên chung ("Your Bank", "Package Delivery").

| Việc | Giờ New York | Giờ VN mùa đông |
|---|---|---|
| Săn tin (chỉ tải RSS, mỗi giờ) | 06:00-22:00 | 18:00-10:00 |
| Dựng 1 chủ đề (ưu tiên thấp) | 19:30 | 07:30 |
| Đăng video dài | 12:00 hôm sau | 00:00 |
| Đăng Short | 21:00 hôm sau | 09:00 |

## Cài và thử
```bash
kenh   # chọn kênh lua_dao: 1 đăng nhập YouTube, 2 làm thử, 7 cài lịch
```
Cần Ollama + `qwen2.5:7b` (chỉ bật lúc viết kịch bản). Video mẫu không cần Ollama: `python -m kenh_lua_dao.mau <thu_muc_ra>` (kịch bản viết tay `kich_ban_mau.json`).
Kiểm nguồn còn sống: `python -m kenh_lua_dao.kiem_feed`.

## Chọn chủ đề
1. Cảnh báo mới trong 72 giờ: FTC Consumer Alerts, FBI IC3, FTC báo chí, FBI, CISA (bài cho người dùng phổ thông), CFPB, SEC.
2. Không có thì lấy `chu_de.json` (225 chủ đề, mỗi chủ đề 1-2 trang FTC/FBI IC3/CISA làm nguồn dữ kiện), xoay vòng nhóm. Không làm lại chủ đề đã làm.
Kịch bản chỉ dùng dữ kiện trong trang nguồn; con số, ngày, tên riêng được dò (kiem_dinh), sai thì viết lại tối đa 2 lần rồi bỏ chủ đề. Khối "báo cáo ở đâu" (reportfraud.ftc.gov, ic3.gov, identitytheft.gov, 7726) là văn bản cố định trong code.

## Lưu ý
- FTC chặn (403) mọi User-Agent chứa "github". `[chung] email_lien_he` đang là địa chỉ noreply của GitHub nên feed FTC sẽ lỗi; đổi sang email liên hệ thật không chứa "github" (trong `du_lieu/lua_dao/cau_hinh_rieng.toml` hoặc cau_hinh.toml).
- Feed chết/chặn: FCC (403), SEC Investor Alerts (404/403), consumer.ftc.gov/consumer-alerts/feed (404, đúng là /blog/rss). Chi tiết ở đầu `nguon.py`.
- Hiện chưa có người xem lại video trước giờ đăng: nên xem tay vài video đầu.
