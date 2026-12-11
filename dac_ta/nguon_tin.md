# Nguồn tin cho phép (agent kênh phải kiểm từng feed còn chạy; feed chết thì thay bằng trang tin chính thức cùng cơ quan)

## kenh_tin_khoa_hoc (Space, Earth & Science News — EN)
Nguồn "cơ quan" (1 nguồn là đủ):
- NASA news releases: https://www.nasa.gov/news-release/feed/ ; NASA chung: https://www.nasa.gov/feed/
- NASA Science: https://science.nasa.gov/feed/
- JPL: https://www.jpl.nasa.gov/feeds/news
- NOAA: https://www.noaa.gov/news-releases (trang) ; NOAA NESDIS ảnh vệ tinh
- USGS động đất M≥6 trong 24h: https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/significant_day.geojson
- USGS tin: https://www.usgs.gov/news
- ESA (chỉ làm nguồn chữ, KHÔNG lấy ảnh): https://www.esa.int/rssfeed/Our_Activities/Space_Science
- NSF: https://www.nsf.gov/rss/rss_www_news.xml
- EurekAlert (thông cáo của trường/viện; chỉ nhận khi bài gốc là của trường/viện/tạp chí): https://www.eurekalert.org/rss/space_planetary.xml , .../earth_science.xml , .../technology_engineering.xml
Hình/video: NASA images-api (image + video), NOAA/USGS (phạm vi công cộng), Commons PD/CC0. Ưu tiên video động.
Chấm điểm tin nóng (để quyết làm Short): phóng tên lửa/có người lái, ảnh đầu tiên/kỷ lục, động đất ≥ M6.5/bão cấp ≥ 3/núi lửa phun, phát hiện công bố trên Nature/Science.

## kenh_tin_viet (Tin tức Việt Nam — VI)
Nguồn "cơ quan" (1 nguồn là đủ): baochinhphu.vn (Báo Điện tử Chính phủ), vietnamplus.vn (TTXVN), vtv.vn, vov.vn, nhandan.vn.
Nguồn báo lớn (cần ≥ 2 nguồn cùng đưa một sự việc): vnexpress.net/rss, tuoitre.vn/rss, thanhnien.vn/rss, dantri.com.vn/rss.
Bỏ qua: tin đồn, tin chỉ có trên mạng xã hội, tin hình sự chưa kết luận, tin giật gân về người nổi tiếng.
Hình: ảnh báo có bản quyền → KHÔNG dùng. Dùng thẻ chữ, bản đồ (vẽ từ dữ liệu Natural Earth phạm vi công cộng), ảnh Commons PD/CC0 đúng địa danh; không lấy ảnh nơi khác giả làm địa danh trong tin.
Trích dẫn bằng lời ("Theo Báo Chính phủ, ...") được phép trong lời đọc; không có chữ ghi nguồn trên hình.

### Kiểm tra feed kenh_tin_viet (11/12/2026, từ sandbox; mã nguồn: `kenh_tin_viet/nguon.py`)
Chạy: Báo Chính phủ (`baochinhphu.vn/rss`, `/chinh-tri.rss`, `/kinh-te.rss`, `/xa-hoi.rss`, `/thoi-su.rss`, `/quoc-te.rss`; `/tin-noi-bat.rss` rỗng nên bỏ), VietnamPlus/TTXVN (`/rss/home.rss`, `/rss/chinhtri.rss`, `/rss/kinhte.rss`, `/rss/xahoi.rss`), VTV (`/rss/home.rss`, `/rss/chinh-tri.rss`, `/rss/kinh-te.rss`, `/rss/xa-hoi.rss`), Nhân Dân (`/rss/home.rss`), Tuổi Trẻ (`/rss/tin-moi-nhat.rss`), Thanh Niên (`/rss/home.rss`), Dân Trí (`/rss/home.rss`).
Lưu ý định dạng: Báo Chính phủ và Tuổi Trẻ ghi ngày dạng `MM/DD/YYYY h:mm:ss PM` (giờ VN, không múi giờ); VTV ghi múi giờ `+07` rút gọn. `feedparser` không đọc được hai kiểu này nên gói kênh có bộ đọc ngày riêng.
Chết (đã tắt, `bat = False`):
- VOV: `vov.vn` trả HTTP 403 cho máy chủ này (với User-Agent bot trung thực), `vovworld.vn` là dịch vụ đối ngoại tiếng Anh, `vov.gov.vn` không có feed. Chưa có trang tương đương dùng được; bù bằng thêm chuyên mục Báo Chính phủ. Có thể bật lại bằng `cau_hinh_rieng.toml` trên VPS ở Việt Nam nếu feed trả được.
- VnExpress: `vnexpress.net/rss/*.rss` trả 404 từ máy chủ này. Nhóm báo lớn còn Tuổi Trẻ, Thanh Niên, Dân Trí.
Quy tắc nguồn trong code (`loc_tin.py`): nguồn cơ quan 1 nguồn là đủ; báo lớn cần >= 2 báo khác nhau đưa cùng sự việc (so tiêu đề trực tiếp với nhau, ngưỡng 0,65).
