# Giai đoạn 2: quyết định Temporal độc lập và ablation offline

Sau [baseline](pad-optimization-stage0.md) và [Adaptive Quality](pad-optimization-stage1.md),
thêm `src/vision/temporal_decision.py`, không phụ thuộc OpenCV, nguồn camera,
danh tính hoặc ground truth. Không đổi checkpoint/ngưỡng PAD. Engine nhận
timestamp, nhãn/score đã qua quality gate, số mặt và `(track_id, continuity_epoch)`.

LIVE cần current raw LIVE có chất lượng và bằng chứng ổn định. Một SPOOF hợp lệ
veto LIVE cả trial; có cả LIVE/SPOOF thì UNKNOWN. Gray không thành LIVE bằng
majority; unscored/mất mặt/đổi epoch/gap hủy ổn định dương. ERROR và multi-face
contamination giữ suốt trial. Sticky acceptance được tính từng prefix nhân quả,
không suy từ final. Kết thúc kiểm tra lại thời hạn; không cho tua clock lùi để
khôi phục bằng chứng hết hạn. Reset bắt đầu lượt mới.

## Số liệu validation offline

Replay đủ **22 attempt / 3377 frame** của pilot, riêng planned-only 20; CSV gốc
không đổi. Snapshot đầy đủ và mẫu số:
[bảng ablation](evidence/pad-optimization-ablation.md),
[JSON số liệu và tỷ lệ nhãn](evidence/pad-optimization-ablation.json).

| Policy, thay một yếu tố mỗi bước | LIVE/SPOOF/UNKNOWN/ERROR | Non-response | APNRR | BPNRR | Chưa từng LIVE ở người thật |
|---|---|---|---|---|---|
| last_frame_v1 | 3/9/8/2 | 10/22 =45.45% | 7/16 =43.75% | 3/6 =50% | 2/6 =33.33% |
| strict_fresh: ổn định 3 frame/250 ms, window 1 s | 2/5/13/2 | 15/22 =68.18% | 11/16 =68.75% | 4/6 =66.67% | 3/6 =50% |
| strict_hold: chỉ giữ negative 500 ms | 2/5/13/2 | 15/22 =68.18% | 11/16 =68.75% | 4/6 =66.67% | 3/6 =50% |
| rolling_hold: giữ lịch sử qua scored gray | 3/5/12/2 | 14/22 =63.64% | 11/16 =68.75% | 3/6 =50% | 3/6 =50% |
| rolling_negative_latch: final negative-only evidence | 3/10/7/2 | 9/22 =40.91% | 6/16 =37.5% | 3/6 =50% | 3/6 =50% |

Tỷ lệ NO_FACE final là 0/22 ở mọi policy; 218 frame NO_FACE vẫn giữ nguyên,
không bỏ lỗi ERROR sau 210 frame NO_FACE. Các tỷ lệ nhãn còn lại đều có trong
JSON, ví dụ latch: LIVE13.64%, SPOOF45.45%, UNKNOWN31.82%, ERROR9.09%.

APCER PRINT/PHONE/REPLAY baseline lần lượt 0/2, 0/4, 0/3; latch 0/2, 0/4,
0/4. BPCER 0/3 ở cả hai. Sticky attack accept **0/16** ở tất cả policy, không
phải bằng chứng zero risk. Strict/hold/rolling chỉ còn 0/1,0/3,0/1 binary cho
APCER; planned-only thiếu replay binary nên metric liên quan N/A. Không coi
binary accuracy 100% là thành công khi bỏ nhiều non-response.

Planned-only: baseline non-response9/20, APNRR7/15=46.67%, BPNRR2/5=40%;
latch non-response8/20, APNRR6/15=40%, BPNRR2/5=40%. Hai ERROR giữ nguyên.
`T04_P01_004` là lượt duy nhất chuyển final UNKNOWN→SPOOF nhờ từng có negative
ổn định; **raw frame cuối vẫn UNKNOWN**, không tạo score hoặc đổi CSV nguồn.

Prototype đầu làm availability kém hơn và được giữ trong chuỗi so sánh. Latch
không giảm BPNRR; all22 genuine denial tăng 33.33%→50% vì retry
`T01_P01_002_R001` có 7 LIVE/52 SPOOF không còn được chấp nhận. Không bỏ bằng
chứng SPOOF để làm đẹp tỷ lệ. Không tự thay default ứng dụng hoặc chọn policy
thắng bằng nhãn test; các biến thể là candidate validation.

## Timing, giới hạn và regression

Trong snapshot v5, decision-only update có 3377 mẫu mỗi candidate: mean
0.0094–0.0118 ms, p95 0.0150–0.0185 ms, p99 0.0247–0.0304 ms. Đây là phép đo
cục bộ quanh `update`, không gồm camera/detector/PAD/UI/I/O; **FPS và latency
pipeline mới NOT_EVALUABLE**. Baseline webcam 20.143 FPS, PAD p95 3.245 ms,
pipeline p95 29.423 ms chỉ thuộc phép đo cũ.

Old CSV thiếu bbox/track/epoch và clock sau inference, nên replay dùng proxy
solo continuity chưa kiểm chứng và finish ở timestamp quan sát cuối. Chưa thể
đo phục hồi quality hoặc an toàn latch khi đổi người ngoài thực tế. Lỗi
LOW_QUALITY/context/NO_FACE và ca 104 passive LIVE replay cũ vẫn mở; cần log
chẩn đoán/validation webcam mới. Official vẫn 0/80.

[40/40 regression PASS](evidence/pad-optimization-stage2-tests.txt): 26 Temporal
và 14 ablation, gồm các prefix nhân quả, scored-gray khác unscored, veto SPOOF,
gap/epoch/clock/expiry, sticky ERROR, negative latch không tạo LIVE, exact
baseline replay, nguồn CSV bất biến, giữ retry/non-response và N/A. Đây là kiểm
thử phần mềm tổng hợp, không cộng số trial PAD.
