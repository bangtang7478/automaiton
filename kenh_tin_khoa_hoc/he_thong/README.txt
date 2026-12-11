Đơn vị systemd mẫu sinh bởi kenh_chung.lich.sinh_don_vi (đường dẫn /root/automaiton là ví dụ).
Cài thật: `kenh` -> chọn kênh -> mục 7 (hoặc `python -m kenh_chung lich cai tin_khoa_hoc`).
  san-tin  : mỗi 30 phút, 24/24, giữ khoá ưu tiên; làm Short khi có tin nóng (tối đa 3/ngày, đăng ngay).
  dung-nen : 06:00 giờ VN (nice 19, ionice idle); dựng bản tin dài, hẹn đăng 08:00 giờ VN.
  dang     : mỗi 15 phút xử lý hàng đợi đăng YouTube.
