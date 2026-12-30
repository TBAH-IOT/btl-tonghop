# Video minh chứng Face Anti-Spoofing — 10/12/2026

Bộ trình bày từ video này và báo cáo 80 lượt:
[tám slide, lời dẫn và danh sách file nộp](pad-submission-20261210.md).

**Đã quay bốn clip và ghép thành video 66,333 giây:** người thật kết thúc LIVE;
ảnh in, ảnh điện thoại và video phát lại kết thúc SPOOF. Cả ba lượt giả mạo
không có passive hoặc temporal LIVE. Video lưu cục bộ theo đồng ý trước từng
clip, không có âm thanh và không upload.

Đây là phiên **RECORDED_DEMO_ONLY**, tái dùng nguồn đã thử, không phải test độc
lập mới. Giữ riêng với [bộ test 80 lượt](pad-solo-test-20261210.md) và
[phiên diễn tập không ghi hình](pad-demo-20261210.md). Không gộp ba run thành
một mẫu số accuracy hoặc dùng demo để chọn checkpoint/ngưỡng.

## Các file đã tạo

Thư mục riêng tư: `outputs/pad_video_20261210T152310962358Z/`.

- `PAD_demo_4_tinh_huong.mp4`: ghép nguyên bốn clip theo thứ tự, gồm countdown.
- `PAD_demo_4_tinh_huong_co_chu_thich.mp4`: cùng hình ảnh, thêm track phụ đề
  tiếng Việt có thể bật/tắt. Không vẽ lại hoặc sửa nhãn dự đoán trên hình.
- `PAD_demo_4_tinh_huong.srt`: phụ đề rời, phân biệt GT khai trước với dự đoán
  PAD/Temporal; kết quả cuối chú thích lấy từ log.
- `T01_P01_001.mp4` đến `T04_P01_001.mp4`: bốn clip riêng; bản ghi `.mkv` gốc
  vẫn được giữ. Có consent, metadata, hash, console và công cụ ghi cục bộ.

Video cuối có **995 frame mã hóa ở 15 FPS**, kích thước 960×826. Hình gốc của
bốn clip được stream copy H.264, không cắt, không mã hóa lại. Đã giải mã và
đối chiếu thứ tự MD5 từng frame: video ghép và bản có phụ đề khớp hình của toàn
bộ clip gốc. Phụ đề là track riêng, không làm thay đổi pixel video.

Chỉ ghi cửa sổ PAD bằng tên ngẫu nhiên và window ID tường minh; không ghi desktop
hoặc microphone. XWayland trả PID dùng chung nên không dùng PID làm định danh;
đã kiểm tra phạm vi bằng cửa sổ màu tổng hợp và đối chiếu pixel trước khi quay.
Cửa sổ PAD được đổi tiêu đề; mã hiển thị nội dung và suy luận không đổi. Toàn
bộ video có quyền file 0600, nằm trong `outputs/` được Git bỏ qua.

## Số liệu của phiên có ghi video

Run `pad_pilot_20261210T152311_67933110`, mã đo `a41e9ee`, profile
`temporal_negative_latch`. Chọn bốn ID trong manifest pilot 20 ID, còn **16 ID
chưa đo**; không freeze như pilot đủ 20 lượt. Mỗi clip có countdown tám giây,
sau đó đo tám giây. Countdown và warmup không tính vào FPS PAD dưới đây.

| Lượt | Trình diện | Kết quả cuối | Frame PAD | Thời gian đo | FPS PAD | Độ dài clip gốc |
|---|---|---|---:|---:|---:|---:|
| T01_P01_001 | Người thật | LIVE | 174 | 8,011 s | 21,72 | 16,534 s |
| T02_P01_001 | Ảnh in | SPOOF | 129 | 8,047 s | 16,03 | 16,600 s |
| T03_P01_001 | Ảnh điện thoại | SPOOF | 125 | 8,063 s | 15,50 | 16,600 s |
| T04_P01_001 | Video phát lại | SPOOF | 132 | 8,007 s | 16,49 | 16,600 s |

Tổng **560 frame PAD / 32,128 giây = 17,43 FPS**. FPS mã hóa video 15 khác với
FPS xử lý PAD; video lấy mẫu cửa sổ preview, không có một frame video riêng
cho mọi frame PAD. Log số liệu giữ đủ mọi frame xử lý. Có tải ghi/encode video,
không suy ra cải thiện hay suy giảm thuật toán bằng cách so trực tiếp với FPS
19,10 của bộ 80 lượt hoặc 17,31 của phiên diễn tập trước.

Chỉ số của riêng bốn lượt: APCER PRINT/PHONE_PHOTO/REPLAY_VIDEO mỗi loại 0/1;
BPCER 0/1; APNRR 0/3, BPNRR 0/1; giả mạo từng có temporal LIVE 0/3. Final
UNKNOWN/NO_FACE/ERROR đều 0/4. Mẫu nhỏ và nguồn đã xem không cho phép công bố
accuracy tổng quát. [JSON đầy đủ và mẫu số](evidence/pad-recorded-demo-20261210-summary.json).

| Thời gian xử lý | Số mẫu | p50 | p95 |
|---|---:|---:|---:|
| PAD inference | 449 frame có score | 3,211 ms | 4,076 ms |
| Detection/PAD pipeline | 560 frame | 27,317 ms | 34,962 ms |
| Hàm temporal decision | 560 frame | 0,454 ms | 0,524 ms |
| Cửa sổ trial | 4 trial | 8029,280 ms | N/A |

p95 trial cần ít nhất 20 mẫu. Cửa sổ tám giây không phải độ trễ quyết định đầu
tiên; pipeline không gồm acquisition/UI/I/O và hàm decision. Không đo
camera-to-command latency.

## UNKNOWN vẫn còn trong log và video

| Trình diện | Passive LIVE | Passive SPOOF | Passive UNKNOWN | Temporal LIVE | Temporal SPOOF | Temporal UNKNOWN |
|---|---:|---:|---:|---:|---:|---:|
| Người thật | 174 | 0 | 0 | 168 | 0 | 6 |
| Ảnh in | 0 | 121 | 8 | 0 | 116 | 13 |
| Ảnh điện thoại | 0 | 124 | 1 | 0 | 116 | 9 |
| Video phát lại | 0 | 23 | 109 | 0 | 8 | 124 |

**Video phát lại còn nhiều đoạn chưa đủ chất lượng:** 103 frame LOW_QUALITY,
sáu gray-zone và chỉ 23 frame passive SPOOF. Kết quả cuối SPOOF dùng bằng chứng
negative theo policy đã cố định, không có nghĩa cả lượt đều ổn định. Không
xóa/cắt các đoạn UNKNOWN hoặc đổi chúng thành SPOOF. Chưa có căn cứ quy toàn
bộ lỗi chất lượng cho ánh sáng chói; chưa chỉnh model, crop hay threshold.

## Kiểm tra và phạm vi bàn giao

- Đã có đồng ý lưu video trước từng clip. Sau lượt phát lại, người thử xác
  nhận video chuyển động liên tục và mặt thật luôn ngoài khung. Khoảng cách,
  góc và ánh sáng là khai báo xấp xỉ; detector báo một mặt ở đủ 560 frame.
- `report_run` replay nhân quả đủ frame và kết quả cuối. Hash model, cấu hình,
  nguồn suy luận, log 80 lượt và phiên demo trước giữ nguyên. Cả bốn camera
  session đóng sạch. [Hash và đối chiếu](evidence/pad-recorded-demo-20261210-summary.json).
- Regression gần nhất cùng mã suy luận có [640 PASS](evidence/collection-quality-tests.txt).
  Không chạy lại vì không sửa runtime; kiểm tra mới là ghi cửa sổ tổng hợp,
  phép đo webcam, replay log, giải mã và đối chiếu frame video ghép.
- Đây chỉ là PAD của một người. Danh tính, active challenge, quyền điều khiển,
  cử chỉ, SPI và Jetson/IP camera không được đo trong phiên này.

Log riêng tư tại `reports/pad_video_20261210T152310962358Z/`. Video và các tệp
consent ở thư mục `outputs/` nêu trên. Các ZIP tài liệu chỉ chứa số liệu, không
đính kèm video khuôn mặt. Người dùng có thể dùng file MP4 cục bộ để trình bày;
chưa xuất bản hoặc gửi cho bất kỳ dịch vụ/người nhận nào.
