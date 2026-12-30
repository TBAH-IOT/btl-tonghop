# Phân tích T01_P01_001: veto một frame và bằng chứng xung đột

Run `pad_pilot_20261104T051328_61b1ed77`, nguồn
`reports/pad_temporal_validation_1`, commit chạy `90fac9b`. Nhãn do người thử
xác nhận: LIVE. Một lượt đo 8.040122 giây, 143 frame, 17.786 FPS. Kết quả đã
ghi **UNKNOWN, ever_accepted_live=false** vẫn giữ nguyên. Đây là một lượt
non-response của người thật, không là một lượt SPOOF đúng.

Đã đọc và xác thực cả trial/frame CSV với manifest/fingerprint lịch sử; tái
dựng đúng từng prefix, thời điểm finish và `temporal_final`. Bốn SHA256 input
trước/sau giống nhau. [JSON chẩn đoán](evidence/pad-veto-step1.json),
[toàn bộ 143 frame theo thứ tự](evidence/pad-veto-step1-all-frames.csv).

## 1. Nguyên nhân và bằng chứng

| Trạng thái raw PAD | Frame | Tỷ lệ |
|---|---:|---:|
| LIVE | 40 | 27.97% |
| SPOOF | 27 | 18.88% |
| UNKNOWN, INCONCLUSIVE_SCORE | 76 | 53.15% |
| LOW_QUALITY / INSUFFICIENT_CONTEXT | 0 / 0 | 0% / 0% |
| NO_FACE / ERROR | 0 / 0 | 0% / 0% |
| Có score hợp lệ | 143 | 100% |

Temporal UNKNOWN ở đủ 143 frame: 60 INCONCLUSIVE_SCORE, 11 SPOOF_STABILIZING,
72 CONFLICTING_PAD_EVIDENCE. Có cả hai lỗi cần tách: model đưa ra raw SPOOF cho
người thật, và policy cố ý biến mọi raw SPOOF đủ quality thành veto cả trial
**trước khi** xác nhận chuỗi negative ổn định. Chưa biết nguyên nhân hình ảnh
của model-score vì không có pixel gốc; không quy kết do kính/ánh sáng/góc đầu.

![143 raw scores và hai cờ khác nhau](evidence/pad-veto-step1-timeline.png)

`frame_idx` đánh số từ 0. Tại **frame 21** (frame thứ 22), timestamp arrival
11894369 ms, decision 11894401 ms, khoảng1.225 giây từ frame đầu:
score 0.110371 ≤0.2, mặt GOOD/current/ACTIVE, track1/epoch0, không invalidation.
Code cũ đặt `_spoof_veto=True` ngay cho **một** frame. Frame22/23 trở lại
gray UNKNOWN. Ngưỡng3 frame/250 ms **chưa được kiểm tra** ở nhánh đặt veto.

Trước raw LIVE đầu tiên ở **frame 71**, có 8 burst SPOOF: bảy burst đơn frame
và burst34–37 có 4 frame nhưng chỉ 161 ms, không đủ 250 ms. Như vậy veto ban
đầu không được xác nhận bằng một chuỗi negative đạt tiêu chí Temporal.
Điều đó không chứng minh mọi SPOOF trong cả trial chỉ là nhiễu vô hại.

| Burst raw SPOOF | Frame | Span decision, ms | Đủ ≥3 frame/≥250 ms? |
|---|---:|---:|---|
| 21;24;30;40;45;48;62 (bảy burst riêng) | 1 mỗi burst | 0 | Không |
| 34–37 | 4 | 161 | Không |
| 123–127 | 5 | 232 | Không |
| 129–131 | 3 | 114 | Không |
| **134–140** | **7** | **336** | **Có, lần đầu tại frame 139** |
| 142 | 1 | 0 | Không |

Chuỗi134–140 xuất hiện sau đoạn LIVE kéo dài. Do đó bỏ hoàn toàn bằng chứng
negative đầu lượt và nhận LIVE giữa lượt có thể che một tín hiệu SPOOF đáng
tin cậy xuất hiện muộn. Phải kiểm tra cả `ever_accepted_live` của phương án
offline, không chỉ final UNKNOWN.

## 2. Vì sao hai bộ đếm bằng 0, negative_latch có bật không?

Frame71 làm `_raw_live_seen=True` trong khi veto từ frame 21 vẫn true. Nhánh
`CONFLICTING_PAD_EVIDENCE` gọi `_clear_stability()` rồi return: xóa live deque,
spoof deque, dấu negative gần nhất và negative latch **trước** khi tích lũy
score hiện tại. Mọi frame sau tiếp tục vào nhánh này, nên final
`stable_live_frames=0`, `stable_spoof_frames=0`.

Hai số0 là độ dài deque **sau reset**, không phải tổng frame LIVE/SPOOF của
trial. Trước conflict, spoof deque từng đạt 4 nhưng span161 ms; live deque
chưa tích lũy được frame nào vì raw LIVE đầu tiên đã conflict.

**Negative latch không bật ở bất kỳ prefix nào trong 143 frame.** Nó chỉ bật
sau negative ổn định; không bị kích hoạt bởi frame 21. Chuỗi134–140 đủ điều
kiện theo raw timeline, nhưng code đã return vì conflict nên không bật latch.
Nguyên nhân khóa ban đầu là single-frame `spoof_veto`, không phải latch.

## 3. Quality và crop

143/143 mặt GOOD, context AVAILABLE, track1/epoch0 ACTIVE; tuổi frame 21–39 ms.
Confidence 0.928595–0.938572 (>0.9), blur variance 113.944–148.950 (>40), kích
thước mặt 146.53–171.35 ×201.41–232.45 px (>48). Không có score bị loại, không
có retry detector hoặc mất continuity. Hạ quality threshold không giải quyết
nguyên nhân được ghi trong lượt này.

Ảnh640×480; requested crop 2.7 nhưng crop thực khoảng2.065–2.388 do giới hạn
chiều cao, vẫn đạt minimum 2.0. Không phải INSUFFICIENT_CONTEXT. Hợp đồng
MiniFASNetV2 vẫn 80×80 BGR float32 NCHW raw0–255; không normalize/RGB/padding
hoặc thu nhỏ bbox để lách context. Không còn ảnh nên không thể xem lại chính
xác 80×80, độ chói hoặc phản xạ; kích thước/tensor contract dựa trên mã nguồn
và regression, không thay cho kiểm tra pixel của lượt này.

Đề xuất quality/crop: giữ các gate, log đủ trước/sau; khi có dữ liệu pixel
được người thử cho phép, đối chiếu ảnh gốc và crop. Có thể validation riêng
việc lùi camera để có đủ crop 2.7, giữ góc/ánh sáng còn lại; chưa có dữ liệu để
khẳng định crop là nguyên nhân hay thay crop/preprocessing.

## 4. Regression và bước tiếp theo

[7/7 test chẩn đoán PASS](evidence/pad-veto-step1-tests.txt): tách veto đơn lẻ
với burst negative muộn, nhận đúng latch thật, giữ quality non-response,
phát hiện CSV sai, không ghi đè input, đủ mọi prefix, quyền private và giới
hạn gap/thời gian. Test tổng hợp không cộng vào số trial PAD.

Tiếp theo chỉ thử counterfactual offline: (a) policy cũ; (b) chỉ veto sau
negative đã xác nhận — probe rủi ro, không triển khai; (c) xác nhận negative
nhưng mọi nghi ngờ chưa giải quyết vẫn UNKNOWN. Giữ nguyên model/score/gate,
không dùng ground truth trong engine, không xóa lỗi/UNKNOWN. Candidate từng
nhận LIVE trước khi negative muộn xác nhận phải được công bố và đánh giá nguy
cơ trên replay, kể cả khi final không đổi.
