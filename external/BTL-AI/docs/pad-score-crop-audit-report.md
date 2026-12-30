# PAD Score & Crop Audit — kết quả và giới hạn

Đã phân tích đủ 143 frame, bổ sung ghi/xóa input theo consent riêng từng lượt
và bộ thử khoảng cách có phiên bản dữ liệu riêng. **Giữ nguyên MiniFASNetV2,
mọi YAML cấu hình, detector, tracker, crop, preprocessing, quality gate và
Temporal Decision hiện hành.** Trial gốc vẫn UNKNOWN; chưa có bằng chứng để
nới gate, sửa crop hoặc chấp nhận LIVE khi bằng chứng còn mâu thuẫn.

## 1. Score và hình học của lượt đã ghi

Nguồn: `reports/pad_temporal_validation_1`, run
`pad_pilot_20261104T051328_61b1ed77`, trial `T01_P01_001`, ground truth LIVE.
Phân tích chỉ đọc CSV/metadata; bốn hash input trước/sau khớp trong
[provenance](evidence/pad-score-crop-summary.json). Không sửa kết quả hoặc
gắn lại nhãn của pilot/validation lịch sử.

![Score theo thời gian, đánh dấu frame 21/71/139](evidence/pad-score-crop-time.png)

Các số frame là `frame_idx` gốc, bắt đầu từ 0 đến 142. Thời gian tính từ
timestamp quyết định đầu tiên, không phải chính xác thời điểm bắt đầu trial.

| Frame | Thời gian, s | live_score | Bằng chứng raw |
|---|---:|---:|---|
| 21 | 1.226 | 0.110371 | SPOOF đầu tiên, đặt spoof_veto |
| 71 | 3.938 | 0.919358 | LIVE đầu tiên, mâu thuẫn với veto đã ghi |
| 139 | 7.797 | 0.162395 | Chuỗi raw SPOOF đạt điều kiện ≥3 frame/250 ms |

143/143 frame có score: **40 raw LIVE, 27 raw SPOOF, 76 gray UNKNOWN**;
0 LOW_QUALITY/NO_FACE/INSUFFICIENT_CONTEXT. Đây là nhãn raw của model,
không phải 40 lần temporal đã chấp nhận. Temporal gốc UNKNOWN cả lượt, sticky
LIVE=false; reason cuối CONFLICTING_PAD_EVIDENCE, spoof_veto=true. Frame 21
kích hoạt veto đơn lẻ; negative_latch không bật, các counter bị xóa ở nhánh
conflict. Negative muộn vẫn tồn tại. [Chẩn đoán và ablation trước](pad-veto-report.md)
giữ các phương án tạo LIVE chưa an toàn ngoài đường vận hành.

| Feature so với live_score | Pearson trên 143 level | Pearson sai phân 142 cặp |
|---|---:|---:|
| Diện tích bbox mặt | 0.9085 | 0.0530 |
| Chiều cao mặt | 0.8987 | 0.0339 |
| Effective crop scale nhỏ nhất | -0.8992 | -0.0392 |
| Blur, Laplacian variance | -0.7221 | -0.1721 |
| Confidence detector | -0.6375 | 0.0183 |

Các hệ số mạnh ở level giảm nhiều khi xét thay đổi liên tiếp. Mặt/crop/score
cùng trôi theo thời gian có thể tạo tương quan; chưa chứng minh quan hệ nhân
quả hoặc feature nào làm model đổi nhãn. Không tính p-value với giả định các
frame độc lập. [Phân tích 22 feature, Spearman và giới hạn](pad-score-crop-findings.md).

Chiều cao crop hiệu lực luôn 480 px, correlation là N/A. Effective scale nhỏ
nhất 2.065–2.383, vẫn qua gate hiện tại. Theo hình học, bbox mặt chỉ chiếm khoảng
33.50–38.74 × 33.57–38.74 px trong input 80×80. Đây là ước lượng, **không có
pixel input của lượt cũ** để kết luận ảnh bị méo, phản xạ, thiếu nét hoặc sai
màu. Chưa đánh giá được tác động của một crop khác bằng cách đọc lại CSV.

Checkpoint phân tích: `3e4f0d6`; 11/11 test chuyên biệt PASS.

## 2. Input capture có kiểm soát

Sidecar sao chép tensor thật tại `net.setInput`: float32 NCHW `[1,3,80,80]`,
BGR raw 0–255. PNG phải khôi phục tensor đúng từng byte/hash; không tự tạo
crop từ bbox, đổi màu, normalize hoặc lưu full frame. Chỉ bật khi người thử
chọn `--save-input-crops`; lượt sau trở về không lưu ảnh.

Mặc định tối đa 20 crop, cách ≥500 ms, lưu cục bộ 0700/0600 trong `reports/`
bị Git bỏ qua. Chọn theo thời gian, không chọn theo score/nhãn/ground truth;
tuy vậy vẫn chỉ có input của frame đã được model chấm. Quality/context rejects
giữ dữ liệu số, không được ghép crop cũ. Lỗi ghi ảnh thành ERROR và giữ mọi
chấp nhận LIVE trước lỗi trong journal.

Chức năng xóa kiểm tra capture ID/marker/hash, khóa writer, không theo symlink,
không xóa CSV/ground truth/kết quả; giữ dấu vết DELETED và số ảnh lịch sử.
Không tự thu ảnh webcam để trình diễn chức năng. [Báo cáo capture và regression](pad-input-capture-report.md).

| Kiểm tra trước/sau | Kết quả |
|---|---|
| Cùng input, model CPU thật, capture off/on | Score, raw label, mọi temporal prefix và final giống nhau |
| Ba PNG tạm từ fixture công khai | Tensor hash đúng; model CPU mới cho score khớp 12 chữ số thập phân |
| Lỗi writer/cleanup sau từng chấp nhận | Giữ sticky LIVE, final ERROR, lưu journal số |
| Xóa hợp lệ/lặp lại; traversal/symlink/hardlink | Xóa owned PNG hoặc từ chối, không chạm CSV/file ngoài |

Checkpoint capture: `ea64474`; 25/25 test chuyên biệt PASS. Đây là kiểm chứng
implementation, không là 25 lượt PAD thực. Copy/I/O có overhead; chưa đo
overhead webcam P01, Jetson hoặc IP camera. Tap hiện tại được kiểm chứng với
OpenCV CPU; backend khác phải xác minh input contract trước khi dùng.

## 3. Kế hoạch khoảng cách và báo cáo riêng

Dataset version `pad_score_crop_distance_v1`, run ID/manifest/fingerprint riêng.
36 lượt: LIVE/PRINT/PHONE_PHOTO/REPLAY_VIDEO × 60/80/100 cm × 3 lặp;
8 giây/lượt, thứ tự khoảng cách xoay theo lần lặp. Giữ góc 0, ánh sáng normal,
cùng asset/kích thước hiển thị/độ sáng trong từng loại. Chỉ đổi khoảng cách,
không thay đồng thời detection, crop, threshold hoặc Temporal.

Đây là audit trên nguồn đã dùng, `VALIDATION_NOT_OFFICIAL`, không được freeze
thành held-out test. **Chưa có lượt khoảng cách mới: 0/36; NOT_EVALUATED.**
APCER/BPCER/APNRR/BPNRR và FPS/latency mới chưa có mẫu số, phải là N/A/null.
Không lấy 143 frame hoặc regression test làm số lượt kiểm thử PAD.

Báo cáo sau mỗi lượt giữ mọi UNKNOWN/NO_FACE/ERROR/retry, tách all-attempt và
planned-only, outcome distribution, non-response, quality/context reasons,
score/geometry, FPS và latency. Tách nhóm capture enabled/disabled để tránh
quy overhead ghi ảnh cho khoảng cách. Không mở PNG khi sinh thống kê số.
Lượt bị gián đoạn được recover thành ERROR, retry có ID mới liên kết lượt cũ.

[Lệnh Ubuntu: plan/trial/report/recover/delete-crops](pad_score_crop_audit.md).

## 4. Regression, bất biến và lỗi còn mở

Các fixture tổng hợp/công khai dùng kiểm chứng phần mềm, không thay thế thử
người thật/ảnh/video thực. Log regression đầy đủ nằm tại
[pad-score-crop-audit-tests.txt](evidence/pad-score-crop-audit-tests.txt).

**580/580 test PASS**, gồm 516 regression trước và 64 test mới: score 11,
capture 25, distance 17, CLI 11. Log ghi 12.227 giây chạy test, không là FPS
hoặc latency của hệ thống PAD. Báo cáo distance ghi file tạm 0600 và thay thế
nguyên tử qua FD thư mục cố định, từ chối symlink/hardlink; test xác nhận cả
hai CSV gốc giữ nguyên khi output hoặc thư mục bị chuyển hướng. Không sửa
writer chung của bộ pilot lịch sử.

MiniFASNetV2 SHA256 vẫn
`b32929adc2d9c34b9486f8c4c7bc97c1b69bc0ea9befefc380e4faae4e463907`.
So với checkpoint `5e65f7d`, không đổi file cấu hình, passive PAD, detector,
tracker hoặc hai module temporal. Runner chỉ thêm hook capture tùy chọn và
cleanup; CLI riêng, source fingerprint được mở rộng để bao gồm launcher mới.
Thu dữ liệu cần run mới sau checkpoint, không cập nhật fingerprint pilot cũ.

Chưa giảm được BPNRR hoặc chứng minh sửa nhầm raw SPOOF trên người thật. Chưa
có pixel của 143 frame cũ; khoảng cách/ánh sáng do người thử bố trí, không tự
kiểm chứng bằng camera. Replay từng có 104 passive LIVE vẫn là lỗi mở. Giai
đoạn này tạo bằng chứng để quyết định bước sau; chưa thay thuật toán hoặc
công bố accuracy chính thức, khả năng đạt chuẩn hay điểm môn học.
