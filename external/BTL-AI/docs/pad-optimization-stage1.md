# Giai đoạn 1: Adaptive Quality và hợp đồng crop

Checkpoint trước thay đổi: `73b64cc`, [phân tích baseline](pad-optimization-stage0.md),
380 regression test PASS. Chỉ thêm adapter `AdaptiveQuality` và test của adapter
trong checkpoint này; không thay model, quality gate hoặc `config/liveness.yaml`.

## Thay đổi và ablation

Adapter mặc định giữ nguyên YuNet và MiniFASNetV2, thêm metadata về từng bbox,
confidence, sharpness gốc, quality subreasons, crop yêu cầu/crop hiệu dụng và
hướng dẫn di chuyển/ánh sáng. Metadata được xóa khi đọc frame mới hoặc lỗi;
không dùng mặt/ảnh cũ. Cả `detect(image)` và `check(image, detection)` vẫn độc lập
nguồn video, không chứa camera, danh tính hoặc quyền điều khiển.

Một yếu tố thử nghiệm riêng `multiscale_retry` chỉ chạy khi NO_FACE/SMALL_FACE.
YuNet nhận ảnh resize, rồi bbox và landmarks được chiếu về ảnh gốc; cả bốn
quality gate được đo lại trên pixel gốc. Mọi mặt baseline được giữ; duplicate
khác scale chỉ gộp khi tương ứng duy nhất hai chiều. Trường hợp mơ hồ giữ đủ mặt
và gắn uncertain. Không lựa chọn bbox bằng PAD score, không bỏ người thứ hai để
làm trial có vẻ hợp lệ. Tăng kích thước detector không phục hồi chi tiết ảnh.

Không dùng bbox dự đoán/EMA để lấy crop, không thu nhỏ bbox để vượt context,
không padding/reflection/equalization. `PassivePAD._context_box` và model không
đổi: crop scale 2.7/min 2.0, 80×80 BGR float32 NCHW, raw 0–255, class 1 LIVE,
ngưỡng LIVE ≥0.9/SPOOF ≤0.2. Trên input hợp lệ, baseline và adapter gửi tensor
giống từng phần tử vào engine. Metadata GOOD mâu thuẫn pixel gốc chỉ có thể
bị hạ chất lượng, không được nâng một mặt mờ thành GOOD.

| Chỉ số | Baseline pilot | Adapter quality/retry |
|---|---|---|
| Số lượt đã trình diện | 22, gồm 2 retry | 0 phiên webcam mới |
| APNRR / BPNRR | 7/16 =43.75% / 3/6 =50% | NOT_EVALUABLE |
| APCER PRINT/PHONE/REPLAY | 0/2, 0/4, 0/3 binary | NOT_EVALUABLE |
| BPCER | 0/3 binary | NOT_EVALUABLE |
| FPS thực xử lý | 20.143 từ 3377 frame | NOT_EVALUABLE |
| Frame lỗi quality được phục hồi | Không lưu pixel lỗi | NOT_EVALUABLE |

CSV cũ không có bbox/subreason; 183 ảnh exploratory lưu riêng chỉ lấy những
frame đã có PAD score. Chúng không đại diện các frame bị loại và không đo được
recall chất lượng/detection. Vì vậy retry vẫn tắt trong các profile Temporal;
profile `quality_retry` phải được validation riêng đối chiếu
`baseline_diagnostics`. Chưa có căn cứ nới ngưỡng hoặc chọn retry làm mặc định.

## Regression và lỗi còn lại

[22/22 test PASS](evidence/pad-optimization-stage1-tests.txt), gồm 21 unit và
1 integration chạy YuNet/MiniFASNetV2 thật trên fixture đề bài công khai trong
RAM. Kiểm tra original-pixel blur/size/confidence/edge, ánh xạ landmarks, giới
hạn tài nguyên, không gộp hai người, không bỏ baseline face, không dùng stale
metadata, crop/context và tensor preprocessing không đổi. Đây là kiểm thử phần
mềm, không cộng vào số trial PAD.

Chưa xác định được 1131 LOW_QUALITY cũ thuộc blur/size/confidence/edge bao nhiêu;
111 INSUFFICIENT_CONTEXT chưa thể sửa bằng policy nếu thiếu pixel thật;
218 NO_FACE chưa có nhãn mặt/pixel để đo detector recall. Các lỗi này cần phiên
validation mới với metadata chẩn đoán, không thay nhãn UNKNOWN bằng SPOOF hoặc
LIVE. Mục tiêu giảm BPNRR chưa được chứng minh trong giai đoạn này.
