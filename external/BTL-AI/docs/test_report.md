# Kết quả bước 0 — 03/11/2026

**Giai đoạn 0 đã nghiệm thu: 49/49 test tự động đạt, baseline và preview 60 giây đã kiểm chứng.** Không có số
liệu nhận diện mặt, PAD, cử chỉ, SPI hoặc bằng chứng đạt mốc điểm. Chưa sang bước 1
trước checkpoint nghiệm thu bước 0 theo mục 13 của [AGENTS.md](../AGENTS.md). Sau checkpoint này có thể bắt đầu bước 1.

## Môi trường thực chạy

- Ubuntu 26.04 LTS x86_64 (đọc `/etc/os-release`); kernel được Python báo `7.0.0-38-generic`; 8 CPU logic.
- `.venv`: Python 3.12.15, OpenCV 4.13.0.92, NumPy 2.4.2, PyYAML 6.0.3.
- Python hệ thống khi bắt đầu: 3.14.4; chưa có OpenCV/NumPy. Thư viện được cài
  trong `.venv`, không sửa Python hệ thống.
- `nvidia-smi` không có trong PATH. Chưa benchmark GPU, không kết luận máy không có GPU.
- Sandbox không thấy `/dev/video*`. Khi cấp khả năng truy cập thiết bị rộng hơn,
  `v4l2-ctl --list-devices` thấy **HP TrueVision HD Camera**: video0 cho Video Capture,
  video1 cho Metadata Capture. Driver báo MJPG 640×360, 30 FPS tại thời điểm chẩn đoán;
  đây là thông tin driver, **không phải kích thước/FPS đã đo bằng frame thực**.

## Baseline thật từ terminal Ubuntu

Người dùng chạy `benchmark --seconds 10` thành công trong phiên
`20261103T002821-8a130d66` ngày 03/11/2026. Đã đọc báo cáo JSON gốc và đối chiếu
ảnh terminal: trạng thái `completed`, không có lỗi, camera đã đóng sau đo.

| Đại lượng | Giá trị thực đo |
|---|---|
| Frame sau warm-up | 301 |
| Warm-up tách riêng | 10 frame |
| Thời gian đo | 10.012682 giây |
| FPS | 30.062 |
| Kích thước frame | 640×480 |
| Backend | V4L2 |
| Thời gian gọi read p50 / p95 | 32.087 / 36.132 ms |
| Quyền / số lệnh | LOCKED, DENY / 0 |

Bằng chứng: [báo cáo baseline](evidence/stage0-webcam-baseline.json), đã đổi đường
dẫn cá nhân thành đường dẫn tương đối. Đây là baseline đọc webcam không có model;
không kết luận chất lượng nhận diện AI, độ trễ sensor hoặc preview đã đạt.

## Kiểm thử đã chạy

| Phép thử | Lệnh/kết quả | Bằng chứng |
|---|---|---|
| Tự động, dùng camera và đồng hồ giả | `bash scripts/test.sh`: 49 test, OK | [stage0-tests.txt](evidence/stage0-tests.txt) |
| CLI và launcher | Doctor chạy từ gốc và từ `/tmp` qua đường dẫn script; `benchmark --seconds nan` trả exit 2; Bash syntax hợp lệ | Đầu ra tiến trình, không bật webcam |
| Benchmark trong sandbox | `python -m tools.benchmark --seconds 5`: exit 1, không mở được device0; 0 frame, FPS/latency null | [Báo cáo các lần mở camera](evidence/stage0-camera-attempts.json) |
| Benchmark có quyền thấy thiết bị | `python -m tools.benchmark --seconds 10`: exit 1, `Cannot open webcam device 0 (auto)`; 0 frame | Cùng báo cáo; context `expanded_device_access` |
| Benchmark từ terminal Ubuntu của người dùng | `benchmark --seconds 10`: completed, 301 frame, 30.062 FPS, 640×480 | [Baseline thật](evidence/stage0-webcam-baseline.json) |
| Thử V4L2 tường minh | `WebcamSource(backend='v4l2')`: `Cannot open webcam device 0 (v4l2)` | Đầu ra tiến trình chẩn đoán, không có frame |
| Chẩn đoán V4L2 | `v4l2-ctl --list-devices`, `--device /dev/video0 --all`, `--device /dev/video1 --all`: đọc được thông tin driver | Mô tả môi trường phía trên; không tính là webcam pass |
| Giữ nguyên ảnh đề | SHA-256 của ảnh gốc và bản sao giống nhau | `9789260e7191901f0c7ab579671a52862fac0109a27d9b1749e5e33083b63389` |
| Preview thứ nhất | 1434 frame / 47.747 giây, 30.033 FPS; Ctrl+C, camera đóng sạch | [Log preview/negative](evidence/stage0-preview-and-negative.json) |
| Preview mở lại | 956 frame / 33.296 giây, 28.713 FPS; dừng từ UI, không lỗi, camera đóng sạch | Cùng log và ảnh người dùng gửi trong chat; không lưu ảnh khuôn mặt vào Git |
| Camera ID không tồn tại | ID 999: exit 1, 0 frame, 0 lệnh, LOCKED/DENY, FPS null | Cùng log |

Các phép thử tự động xác nhận lifecycle camera, Frame/ID/timestamp, không tái dùng
ảnh lỗi, validate cấu hình, tách warm-up, mẫu số FPS, thời gian đọc p50/p95, audit
LOCKED/DENY, đóng tài nguyên khi UI lỗi hoặc Ctrl+C, và không ghi đè thí nghiệm.
GUI preflight kiểm tra tiến trình con, timeout và lỗi native bằng mock; overlay
không sửa ảnh gốc, hỗ trợ Q/ESC. Nguồn giả không chứng minh chất lượng camera thật
hoặc chất lượng AI.

Mỗi lần thử camera thực đã tạo JSON và JSONL gốc dưới `logs/private/`; thư mục
này bị Git bỏ qua. Báo cáo đã bỏ đường dẫn cá nhân tại `docs/evidence/` được giữ
cùng mã nguồn để người khác kiểm tra. Trạng thái `NOT_TESTED` bên trong environment
của các log đầu là nhãn khả dụng do doctor thu thập độc lập; kết quả mở camera thực
nằm ở `status`, `errors`, `frames_read` của chính phiên đo.

## Chưa đạt hoặc chưa chạy

| Ca webcam thật | Trạng thái |
|---|---|
| W00 — doctor/kiểm tra môi trường | Đã chạy kiểm tra môi trường và chẩn đoán thiết bị |
| W01 — mở preview và thấy hình | Đạt: ảnh màn hình người dùng gửi có hình, 640×480, khoảng 29 FPS |
| W02 — hình cập nhật liên tục 60 giây | Đạt: completed, 1786 frame / 60.010386 giây, 29.762 FPS, 640×480, không lỗi |
| W03 — baseline FPS/độ phân giải từ frame | Đạt trong phiên terminal Ubuntu: 30.062 FPS, 640×480, 301 frame |
| W04 — thoát rồi mở lại camera thật | Đã đóng/mở lại thành công và dừng từ UI; log không phân biệt Q/ESC với nút đóng |
| W05 — camera ID không tồn tại | Đạt: thực chạy CLI với ID 999, exit 1 có kiểm soát |
| W06 — ngắt camera lúc đang đọc | Chưa chạy thủ công |
| W07 — headless | Đường benchmark đã chạy, dừng có kiểm soát khi thiếu camera |

## Lỗi đã biết và giới hạn

1. Các lần thử ban đầu trong môi trường trợ lý không mở được camera, kể cả thử
   ngoài sandbox và backend V4L2; từng có lỗi `VIDIOC_G_INPUT: Inappropriate ioctl
   for device` từ FFMPEG. Lần chạy sau từ terminal Ubuntu đã thành công với V4L2.
   Chưa xác định nguyên nhân chênh lệch môi trường; không kết luận camera hỏng.
2. `--seconds` giới hạn khoảng đo giữa các lần đọc, chưa cưỡng bức timeout nếu
   lời gọi native `open()` hoặc `read()` treo. Warm-up và khởi động nằm ngoài khoảng đo.
3. Preview cần GUI OpenCV hoạt động. Kiểm tra GUI không thay thế quan sát hình và
   xác nhận thao tác thoát trên desktop. Benchmark không cần cửa sổ.
4. p50/p95 là thời gian gọi đọc, không đo độ trễ sensor, xử lý AI hoặc tới động cơ.
   Không có target FPS hay kết quả phần cứng tự giả định.

## Sửa cảnh báo font Qt

Người dùng thấy `QFontDatabase: Cannot find font directory .../cv2/qt/fonts` trong
terminal, nhưng vẫn có cửa sổ hình webcam. Đã xác nhận `cv2/config-3.py` của wheel
đang cài gán `QT_QPA_FONTDIR` tới thư mục không tồn tại. Đây cũng là lỗi đã được
ghi nhận trong [OpenCV Python #1205](https://github.com/opencv/opencv-python/issues/1205).

Đã sửa để chọn thư mục DejaVu có thật sau khi cv2 áp dụng cấu hình, cả ở parent và
child GUI probe. Giữ lựa chọn font/platform hợp lệ của người dùng; chỉ chọn xcb
mặc định khi có DISPLAY và plugin tương ứng. Smoke test không mở webcam xác nhận
font chuyển sang `/usr/share/fonts/truetype/dejavu`, platform `xcb`. Unit test gồm
font thiếu/rỗng, font tùy chọn, thứ tự import, child probe, không ép platform khi
plugin thiếu. Còn chờ chạy GUI thực sau sửa để xác nhận cảnh báo đã hết.

## Nghiệm thu và mở cổng bước 1

Phiên `20261103T003853-4a469802` đã hoàn thành preview 60 giây: 1786 frame,
29.762 FPS, 640×480, không lỗi, `camera_after_close.is_open=false`.
Bằng chứng: [log 60 giây](evidence/stage0-preview-60s.json) và ảnh terminal người dùng gửi.
W01–W05 đã có kiểm chứng như bảng trên; W06 chưa thử ngắt thiết bị thật, W07 có
đường benchmark headless. Lưu checkpoint và bắt đầu phát hiện nhiều mặt/tracking.
Chưa có kết quả nhận diện AI hoặc tuyên bố đạt điểm số.
