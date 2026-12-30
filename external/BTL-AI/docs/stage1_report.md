# Kết quả triển khai bước 1 — 03/11/2026

**Bản sửa tracking đã được kiểm tra trực tiếp với hai người và người dùng xác nhận ID ổn định, bám đúng người. Chưa nghiệm thu ba người thật.**
Bước 0 đã được nghiệm thu bằng [phiên 60 giây](evidence/stage0-preview-60s.json)
và checkpoint `5d998bf`. Người dùng yêu cầu chuyển bước 2 với hai người hiện có;
ca ba người được hoãn, không đánh dấu đã đạt.

## Đã triển khai

- `FaceDetector`: YuNet ONNX, CPU, nhận mọi hàng detection, không chọn riêng mặt lớn nhất.
- Model công khai MIT được ghim revision, kích thước 232589 bytes và SHA256;
  [manifest](../models/public_models/manifest.json), [license](../models/public_models/LICENSE.YuNet).
- Cờ `UNCERTAIN`: mặt nhỏ, mờ, confidence thấp hoặc nằm ở mép ảnh.
- `FaceTracker`: ghép IoU một-một, xử lý mơ hồ bảo thủ; phục hồi ID hiển thị ngắn hạn với epoch mới, không kế thừa xác thực.
- Overlay số mặt/bbox/ID, mirror đúng hình học và giữ ảnh gốc; mọi mặt luôn khóa.
- CLI `faces`, tùy chọn `--headless`, log `face_frame` từng frame và summary vision.
- Baseline `preview`/`benchmark` Giai đoạn 0 vẫn dùng cấu hình cũ.

## Bằng chứng đã chạy

| Phép thử | Kết quả thực | Bằng chứng |
|---|---|---|
| Toàn bộ regression + unit/integration | 98 test, OK; camera và GUI giả, có các test chạy model CPU thật trên fixture | [stage1-tests.txt](evidence/stage1-tests.txt) |
| Model thật với ảnh ghép từ ảnh đề bài, bản đầu | 2 detection, ID 1/2; frame lặp giữ 1/2; blank trả 0; bản đầu cấp lại ID 3/4 | [stage1-model-smoke.json](evidence/stage1-model-smoke.json); hành vi gap ngắn đã được sửa bên dưới |
| Kiểm SHA256 tải model | Khớp `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4` | Manifest và kiểm tra khi khởi tạo detector |
| Nguồn tải lỗi/model hỏng/license sai | Từ chối ghi model sai; giữ file đã có, dọn `.part` nếu replace lỗi | Unit tests downloader dùng mạng giả |
| Lỗi inference hoặc khởi tạo model | DENY, không phát lệnh; lỗi init model xảy ra trước mở camera | Integration tests session |
| Webcam thật, headless 3 giây | 88 frame / 3.004848 giây, 29.286 FPS, 640×480; tối đa 1 mặt, track ID 1; không lỗi, camera đóng sạch | [Log webcam](evidence/stage1-webcam-headless.json) |
| Webcam thật, preview 5 giây | 106 frame / 5.015709 giây, 21.134 FPS; tối đa 1 mặt, ID 1; không lỗi và camera đóng sạch | [Log preview](evidence/stage1-webcam-preview.json) |
| Webcam người dùng, preview 60 giây | 1406 frame / 60.012211 giây, 23.429 FPS, 640×480; tối đa 2 mặt; không lỗi và camera đóng sạch | [Log 60 giây](evidence/stage1-webcam-60s.json) |

Fixture ghép hai bản sao của khuôn mặt minh họa đã có trong `image.png`, chỉ tạo
trong RAM. **Không phải hai người thật, không đo recall webcam hoặc tracking ba người.**
Không ghi FPS AI từ phép thử fixture. Phép thử webcam headless riêng bên trên chỉ
có một mặt trong khoảng 3 giây; chưa đại diện tải ba người hoặc phiên chạy dài.
20 tests detector, 13 tests tracker và các test tích hợp nằm trong tổng 98 test.

## Phân tích phiên webcam 60 giây

Phiên `20261103T024217-bce3f50b`: 1306 frame có 2 detections, 100 frame có 1;
không có frame trả về 3 mặt. Tổng 2712 detections, trong đó 595 `UNCERTAIN`
(21.94%) và 2117 `GOOD`. Cờ chất lượng trên các mặt đang quan sát: `BLUR` 451,
`LOW_CONFIDENCE` 154, `FRAME_EDGE` 92; cờ có thể trùng trên cùng detection.
Không có quan sát `AMBIGUOUS` trong phiên này.

Có 8 track ID được tạo; 66 bản ghi `OCCLUDED` trên 59 frame. `max_retained_tracks=4`
gồm cả bản ghi mất dấu, không phải 4 mặt được phát hiện hoặc 4 người thật.
Không suy ra số người thực, recall hay độ chính xác ID từ các số này.
[Phân tích có cấu trúc](evidence/stage1-webcam-60s-analysis.json).

Người dùng xác nhận có **2 người** và **1 người bị đổi ID liên tục**. Chưa có nhãn
ai đang hiện diện ở từng frame, nên không tính recall. **Chưa nghiệm thu bước 1**
vì lỗi ổn định ID đã được báo và chưa có phép thử ba người.

## Sửa ID đổi liên tục sau mất detection ngắn

Đối chiếu log cho thấy các ID mới tại frame 102, 310, 324, 328, 590 và 1284 theo
sau gap 1–5 frame, khoảng 79–260 ms từ lần thấy cuối. Bbox trở lại gần bbox cũ.
Nguyên nhân: bản đầu cấm ghép lại track ngay sau một frame thiếu detection.

Đã thêm phục hồi ID hiển thị trong 300 ms, IoU >=0.5, phải khớp rõ ràng hai chiều.
Xét chung tracks đang thấy và tracks mất ngắn để không che tranh chấp. Khi mơ hồ,
những ID liên quan không được phục hồi lại sau khi tách người.

Mất dấu vẫn tăng `continuity_epoch` ngay lần đầu; phục hồi có `REACQUIRED/UNCERTAIN`,
không phục hồi quyền. Xác thực tương lai phải kiểm `(track_id, continuity_epoch)`.
Không thêm model, không đổi ngưỡng detector hoặc ngưỡng kiểm tra mờ.

| Kiểm chứng bản sửa | Kết quả | Bằng chứng |
|---|---|---|
| Regression + các ca recovery | 118/118 test đạt, gồm gap, biên thời gian/IoU, cạnh tranh active/ghost, giao nhau và log DENY với epoch mới | [Test bản sửa](evidence/stage1-recovery-tests.txt) |
| Replay cùng 1406 frame, 2712 detections | Bản cũ tạo 8 ID, bản sửa dùng 2 ID; phục hồi 6 lần | [Replay](evidence/stage1-tracking-replay.json) |

Replay dùng lại detections cũ, không chạy lại detector hoặc quay video mới. Kết
quả giảm phân mảnh ID trên log này, chưa chứng minh gán đúng danh tính trong mọi
tình huống. Kết quả chạy lại trực tiếp được ghi ở mục tiếp theo.

## Kiểm tra trực tiếp sau sửa — hai người

Phiên `20261103T121152-ff204d1f` hoàn thành **1347 frame / 60.011409 giây,
22.446 FPS**, 640×480, không lỗi, camera đóng sạch. Người dùng xác nhận:
**“Đã ổn định, bám đúng người”** khi được hỏi về hai ID trong cửa sổ webcam.

- Chỉ sinh ID **1 và 2**; 1254 frame phát hiện 2 mặt, 93 frame có 1 mặt.
- ID 1 xuất hiện ở toàn bộ 1347 frame xử lý, epoch 0.
- ID 2 bắt đầu tại frame 99; phục hồi tại frame 1127 và 1132 sau gap **89 ms**
  và **179 ms**. Giữ ID 2, epoch lần lượt tăng 1 và 2.
- Có 2599 quan sát ACTIVE, 2 REACQUIRED, 4 bản ghi OCCLUDED, không AMBIGUOUS.
- Toàn bộ sự kiện vẫn LOCKED/DENY; 0 lệnh.
- 1296/2601 detections bị cờ chất lượng (49.83%), chủ yếu BLUR 1280;
  LOW_CONFIDENCE 282, FRAME_EDGE 1, có thể trùng cờ. Đây là đầu ra kiểm tra ảnh,
  không phải tỷ lệ sai danh tính, cũng không chứng minh chất lượng ảnh đủ cho đăng ký.

Bằng chứng: [log đã bỏ đường dẫn cá nhân](evidence/stage1-recovery-live-retest.json),
[phân tích](evidence/stage1-recovery-live-analysis.json). Đã xác nhận việc sửa lỗi
đổi ID trong phép thử hai người này. Các điều kiện ba người, người phía sau,
ra/vào và giao nhau vẫn cần thử. Theo yêu cầu mới của người dùng, chuyển bước 2
với phạm vi đã kiểm chứng là hai người.

## Giới hạn còn phải kiểm tra

1. IoU chưa dùng appearance: chuyển động nhanh, giao nhau, che khuất có thể đổi ID.
   Hai người đổi chỗ hoàn toàn giữa hai frame có thể không phân biệt từ bbox.
   Không được dùng ID hình học như bằng chứng danh tính khi bổ sung xác thực.
2. Chỉ gap tối đa 300 ms có ghép hình học rõ ràng mới phục hồi ID; gap dài, di
   chuyển xa hoặc mơ hồ vẫn đổi ID. `OCCLUDED` là bản ghi cũ, không phải mặt đang quan sát.
3. Mặt rất nhỏ/che hoàn toàn có thể không có detection. Cờ chất lượng không phải PAD
   và không chứng minh `LIVE`; chưa có bộ phát hiện che khuất chuyên biệt.
4. Ngưỡng trong `config/faces.yaml` là điểm khởi đầu, chưa hiệu chỉnh bằng dữ liệu nhóm.
5. Chưa có thành viên đăng ký: `UNKNOWN` áp dụng cho tất cả, chưa phải phép thử từ chối outsider.
6. Qt vẫn có thể in thông báo GNOME/Wayland khi khởi động. Phiên GUI 5 giây vẫn
   completed và không có lỗi ứng dụng; không còn lặp cảnh báo thư mục font trong phiên này.

## Cổng nghiệm thu còn chờ

Chạy các ca M01–M06 trong [hướng dẫn bước 1](stage1.md): đặc biệt ba người cùng
khung, một người phía sau, ra/vào, chuyển vị trí và che nhau. Ghi log, điều kiện
thử, mất detection/đổi ID, FPS và lỗi. Theo chỉ dẫn mới của người dùng, tiếp tục
bước 2 trên phạm vi hai người; ca ba người vẫn chưa nghiệm thu. Không đánh dấu
đạt mốc 8/9/10 điểm ở bước này.
