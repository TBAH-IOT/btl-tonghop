# Bộ đánh giá Face Anti-Spoofing

Thực hiện [TEST.md](../TEST.md), dùng lại YuNet + `PassivePAD` thật, không qua
SFace/đăng ký member. Không train/tune hay thay ngưỡng inference. Protocol chính
5–10 giây là passive-only; thử thách tương tác của demo được báo cáo riêng.

- `pad_metrics.py`: validator 18 cột CSV, mẫu số, non-response, sticky acceptance.
- `pad_runner.py`: nguồn camera tách inference, countdown/reset, đo thời gian.
- `pad_protocol.py`: kế hoạch, fingerprint, validation, trial ID và CSV bất biến.
- `pad_report.py`: tính lại CSV, phân biệt pilot/test, biểu đồ từ dữ liệu thật.
- `cli.py`: launcher riêng `bash scripts/eval_pad.sh --help`.

Hướng dẫn thao tác và giới hạn tại [docs/pad_evaluation.md](../docs/pad_evaluation.md).
Báo cáo hiện trạng tại [REPORT.md](../REPORT.md). Chưa chạy các trial mới với P01.
`last_frame_v1` là policy cần xem xét trên pilot trước official; không chọn lại
frame hoặc sửa nhãn sau khi thấy kết quả. Cờ ever-live chỉ đo passive classifier,
không chứng minh cấp quyền điều khiển của toàn hệ thống.

`reports/` bị Git bỏ qua. Run directory 0700, CSV/JSON 0600; không lưu pixel.
Mỗi frame có journal số để giữ sticky LIVE khi process bị ngắt. `recover` phục
hồi lượt bị ngắt thành ERROR (hoặc kết quả đã ghi bền vững), không xóa lần lỗi.
Ghi file tạm rồi rename chống file bị ghi dở khi process dừng; không cam kết
khôi phục đầy đủ khi ổ đĩa hỏng hoặc mất điện trước khi hệ điều hành flush metadata.

Chạy test phần mềm bằng `bash scripts/test.sh`; các fixture mang nhãn
`EXAMPLE_ONLY`, không là bằng chứng accuracy. Thư viện biểu đồ tùy chọn:
`uv pip install --python .venv/bin/python -r requirements-evaluation.txt`.
