# Mã nguồn đầy đủ của phiên ghi demo cục bộ

Hai file Python trong thư mục này là bản sao nguyên vẹn của helper đã dùng
trong phiên ghi demo 10/12/2026. Trước đây chúng chỉ nằm dưới `outputs/` nên
Git bỏ qua. Bản snapshot này giữ nguyên mã để có thể xem xét đầy đủ trong repo;
không ghi lại hoặc thay đổi video/lượt đo cũ.

- `record_trial.py`: chạy một trial chưa đo, kiểm metadata đồng ý ghi video,
  tìm cửa sổ PAD bằng tên ngẫu nhiên/window ID tường minh, ghi bằng ffmpeg,
  không ghi desktop/microphone, có watchdog và kiểm ffprobe/hash.
- `trial_with_unique_window.py`: chỉ đổi tiêu đề cửa sổ, giữ nguyên suy luận
  và nội dung nhãn hiển thị, sau đó gọi CLI đánh giá đã có trong `evaluation/`.

Đây là snapshot lịch sử, **không tự chạy từ thư mục này**: script đọc các file
metadata riêng tư nằm cạnh nó (`active.json`, `<trial_id>_operator_setup.json`)
và tạo clip/console tại cùng thư mục. Để tái sử dụng, sao chép hai script sang
`outputs/<recording_session>/`, chuẩn bị run/metadata hợp lệ và xác nhận đồng
ý ghi cục bộ của người tham gia. Giữ bố cục sâu hai cấp dưới gốc repo như mã
gốc để tính đúng project root. Không tạo đồng ý hoặc nhãn model giả để chạy.

Môi trường gốc cần desktop X11/XWayland, `xwininfo`, `ffmpeg`, `ffprobe` và
`.venv` của dự án. Không bảo đảm snapshot này chạy trên desktop khác khi chưa
kiểm tra phạm vi cửa sổ và môi trường. Dữ liệu consent, gallery, video và
metadata cá nhân không đi kèm mã nguồn trên GitHub.
