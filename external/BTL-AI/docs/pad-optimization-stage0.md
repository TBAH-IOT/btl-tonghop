# Giai đoạn 0 — giữ baseline và xác định giới hạn dữ liệu

Ngày 04/11/2026, phạm vi chỉ Face Anti-Spoofing. Đã đọc REPORT.md, TEST.md,
config/liveness.yaml và detector, tracker, crop/PAD, liveness, runner, validator,
reporter trước thay đổi. Mốc inference gốc: `f4840f0`, `last_frame_v1`.

Pilot có 20 lượt dự kiến và hai retry, một người P01. Giữ nguyên trial/frame CSV
trong reports/pad_pilot_2; [tóm tắt baseline](evidence/pad-pilot-summary.json)
ghi SHA256 dữ liệu và model. Không đưa các phiên stage3 cũ vào mẫu số pilot.

| Lý do frame | Số frame | Kết luận được phép |
|---|---:|---|
| LOW_QUALITY | 1131 | Bị một hoặc nhiều gate size/blur/confidence/edge loại; CSV cũ không có subreason nên chưa xác định gate nào chiếm đa số |
| INSUFFICIENT_CONTEXT | 111 | Không có vùng ảnh gốc đủ crop tối thiểu 2x; thiếu bbox gốc nên không tách được lỗi kích thước/biên/làm tròn ở từng frame |
| NO_FACE | 218 | Detector không trả mặt; 210 frame thuộc lượt bị ngắt, không có ảnh để xác minh nguyên nhân vật lý |
| INCONCLUSIVE_SCORE | 178 | Có điểm PAD trong khoảng (0.2,0.9), không phải quality skip |

Tổng 3377 frame, 1917 có PAD score, 1460 chưa chấm. Ba non-response người thật
là một KeyboardInterrupt, một trial hoàn toàn thiếu context/chất lượng, và một
trial retry có 7 LIVE/52 SPOOF/91 UNKNOWN. Không thể an toàn dùng majority vote
để biến cả ba thành LIVE. Lượt replay T04_P01_004 có 137 SPOOF/16 UNKNOWN nhưng
frame cuối LOW_QUALITY, cho thấy tính nhạy của last_frame_v1.

Baseline all-attempt: APCER PRINT 0/2, PHONE_PHOTO 0/4, REPLAY_VIDEO 0/3;
BPCER 0/3. APNRR 7/16=43.75%, BPNRR 3/6=50%, non-response 10/22=45.45%.
Từng có LIVE ở 0/16 attack; đây là passive classifier proxy, không đo motor auth.
FPS 20.143; PAD p95 3.245 ms/1917 mẫu; pipeline p95 29.423 ms/3377 mẫu.

Crop checkpoint giữ nguyên 2.7/min2.0, 80x80 BGR float32 NCHW 0..255, softmax
class1. Không padding/reflection, equalize/gamma, thay màu/normalization, thu nhỏ
bbox để ép crop hợp lệ, hoặc hạ model/quality threshold. Tracking không được dùng
ảnh/bbox cũ để chứng minh LIVE của quan sát hiện tại.

183 PNG stage3 cũ đều được chọn khi baseline đã có score hữu hạn; chúng không
có mẫu quality/context reject và không đại diện denominator phục hồi. Pilot
không lưu ảnh/bbox/subreason/track epoch. Vì vậy multiscale/tracking/crop recovery
trên pilot phải là NOT_EVALUABLE, cần validation mới với diagnostics đầy đủ.

Regression baseline: [380/380 PASS](evidence/pad-optimization-stage0-tests.txt),
chạy lại đúng danh sách test đã theo dõi tại baseline trước tích hợp module mới.
Không có phép thử webcam mới, không thay model/checkpoint/ngưỡng.
