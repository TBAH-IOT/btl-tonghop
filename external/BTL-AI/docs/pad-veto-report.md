# Báo cáo lỗi T01_P01_001 và ablation xác nhận bằng chứng SPOOF

Run **pad_pilot_20261104T051328_61b1ed77**, trial **T01_P01_001**,
ground truth **LIVE**, chạy tại commit 90fac9b. Kết quả gốc vẫn **UNKNOWN**,
`ever_accepted_live=false`, reason `CONFLICTING_PAD_EVIDENCE`. Không sửa
ground truth, không xóa UNKNOWN/ERROR, không ghi đè các CSV đã đo.

**Kết luận:** `spoof_veto` đầu tiên được đặt bởi một raw SPOOF đơn lẻ ở
frame 21; `negative_latch` chưa từng bật. Tuy nhiên cuối lượt có chuỗi SPOOF
đủ điều kiện thời gian. Chỉ trì hoãn veto sẽ sinh 37 prefix LIVE khi negative
chưa được giải quyết, rồi final vẫn UNKNOWN. Phương án đó **bị loại**, không
được bật trong live runner. Giữ nguyên MiniFASNetV2 và checkpoint; chưa chứng
minh cải thiện BPNRR an toàn.

## Bước1 — Phân tích đủ 143 frame

| Dữ liệu | Kết quả |
|---|---|
| Frame có PAD score hữu hạn | 143/143 |
| Raw LIVE / SPOOF / UNKNOWN | 40 / 27 / 76 |
| Raw UNKNOWN reason | 76 INCONCLUSIVE_SCORE, không phải lỗi quality |
| LOW_QUALITY / INSUFFICIENT_CONTEXT / NO_FACE / ERROR | 0 / 0 / 0 / 0 |
| Temporal | 143 UNKNOWN; 72 frame cuối CONFLICTING_PAD_EVIDENCE |
| Track và continuity | 1 / epoch0 ACTIVE toàn lượt |
| First veto | frame_idx21, score 0.110371≤0.2, decision 11894401 ms |
| Khoảng từ frame đầu đến first veto | 1.225 giây theo arrival clock |
| First raw LIVE | frame 71 |
| Negative latch từng bật | Không |

Các frame dùng index0: frame 21 là frame thứ 22. Veto đặt trước kiểm tra ổn
định; frame 22/23 trở lại gray. Trước frame 71 có 7 burst SPOOF đơn lẻ và một
burst34–37 dài 161 ms, chưa burst nào đạt 3 frame/250 ms. Cuối lượt, burst
134–140 dài 336 ms theo decision clock, lần đầu đủ điều kiện tại frame 139.
Không được suy từ veto ban đầu đơn lẻ rằng mọi negative về sau đều vô hại.

Khi first raw LIVE xuất hiện, `_raw_live_seen` và `_spoof_veto` cùng true.
Nhánh conflict gọi `_clear_stability()` rồi return trước khi append frame
hiện tại: live deque/spoof deque/latch bị xóa. Vì thế final hai bộ đếm bằng 0;
chúng không phải tổng 40 LIVE / 27 SPOOF. Trước conflict, spoof deque từng đạt 4
frame nhưng thiếu thời gian; negative latch không bật. Chuỗi muộn đủ tiêu chí
ở raw timeline cũng không được tích lũy bởi nhánh đã return vì conflict.

Nguyên nhân gồm model-score xung đột trên lượt người thật và chính sách
single-frame veto bảo thủ. Chưa xác định nguyên nhân pixel khiến model chấm
SPOOF. [Báo cáo chi tiết](pad-veto-step1.md),
[từng frame](evidence/pad-veto-step1-all-frames.csv),
[số liệu và hash input](evidence/pad-veto-step1.json).

## Bước2 — So sánh trên cùng dữ liệu, gồm replay

Không đổi score/threshold, bbox, quality, positive stability hoặc thời gian
cửa sổ. Confirmation sử dụng chính negative 3 frame/250 ms đã có.

| Phương án offline | First veto | First LIVE | Final | Ever LIVE |
|---|---:|---:|---|---|
| Policy cũ | 21 | Không | UNKNOWN | false |
| Chỉ tắt negative_latch | 21 | Không | UNKNOWN | false |
| Veto sau confirmation, bỏ chặn pending negative | 139 | **76** | UNKNOWN | **true — bị loại** |
| Confirmation, pending negative vẫn UNKNOWN | 139 | Không | UNKNOWN | false |

Probe có 37 frame LIVE sau nghi ngờ đầu tiên chưa giải quyết, trước confirmation
muộn. Việc first LIVE có đủ stable score không tự chứng minh negative trước đó
là nhiễu. Guarded bảo toàn giới hạn này và không tạo sticky LIVE ẩn. Cả bốn
phương án vẫn BPNRR1/1=100% trên run mới; APCER/BPCER binary N/A. Không dùng
genuine denial0% của probe để tuyên bố cải thiện vì cách chấp nhận đó bị cấm.

Pilot cũ 22 attempt có 16 attack, gồm 6 replay attempt; giữ hai retry và hai
ERROR. Temporal cũ/probe/guarded cùng 13 binary/9 non-response, APNRR6/16=37.5%,
BPNRR3/6=50%; APCER PRINT/PHONE/REPLAY0/2,0/4,0/4 và BPCER0/3. Attack
acceptance0/16, chưa đủ chứng minh an toàn. Latch-off làm 14 non-response,
APNRR11/16=68.75%, không sửa lỗi của trial 143. Planned-only20 tính riêng.

Exploratory replay `20261103T180952-9f7819f4`: đọc đầy đủ 1146 event, có 104
raw LIVE. Nhãn replay lấy từ `test_case` đã ghi, không suy từ model hoặc tên
file. **Mọi engine offline đều từng nhận LIVE** trong chuỗi passive; không
có negative để veto. Đây không phải kết quả active challenge/cấp quyền gốc.
Nguồn đã qua identity gate và chỉ có arrival clock; không có bằng chứng PLAY
độc lập suốt phiên, nên không trộn vào metric trial chuẩn hoặc khẳng định đã
tái hiện tấn công bằng video mới.

[Phương pháp, before/after và quyết định loại probe](pad-veto-step2.md),
[JSON đủ metric/mẫu số](evidence/pad-veto-step2-comparison.json),
[counterfactual trial](evidence/pad-veto-step2-trials.csv),
[572 counterfactual prefix của trial 143](evidence/pad-veto-step2-target-prefixes.csv).
Không đầu ra counterfactual nào thay thế kết quả pilot gốc.

## Bước3 — Quality và Face Crop

Tất cả 143 frame đã có score; không thuộc trường hợp nhiều frame bị quality
gate loại. Confidence 0.9286–0.9386, blur variance 113.94–148.95, mặt khoảng
146.53–171.35 ×201.41–232.45 px; tuổi frame 21–39 ms, không stale/reacquire.
143 GOOD và143 AVAILABLE không bảo đảm model phân loại đúng.

Requested crop 2.7 bị giới hạn bởi ảnh640×480, effective scale 2.065–2.388,
vẫn ≥minimum 2.0. Không đủ bằng chứng kết luận crop gây sai; chưa thể xem ảnh
80×80 thực tế vì không lưu pixel. Giữ hợp đồng BGR float32 NCHW raw0–255,
80×80, không padding/normalize/đổi RGB hoặc co bbox để vượt gate.

Phương án tiếp theo có thể kiểm chứng: log hoặc thu crop riêng tư khi người
thử chủ động cho phép; đối chiếu một yếu tố mỗi lần, ví dụ đủ vùng crop 2.7 ở
khoảng cách xa hơn trong cùng ánh sáng/góc. Cần thử cả LIVE lẫn PRINT/PHONE/
REPLAY. Không hạ quality/PAD threshold hoặc coi hypothesis về ánh sáng, kính,
background là nguyên nhân đã chứng minh. Chưa train/thay checkpoint.

## Bước4 — Định nghĩa và đo latency đúng phạm vi

Thời gian từ valid face đầu đến causal LIVE của old/guarded là **N/A — chưa
có quyết định chấp nhận**, không phải0 ms hay toàn cửa sổ8.040122 giây. Probe
từng LIVE sau4.258 giây từ valid face đầu/289 ms từ raw LIVE đầu, nhưng đó là
lần chấp nhận bị loại. Không giảm thời gian ổn định để làm latency đẹp hơn khi
classification còn mâu thuẫn.

| Đo webcam gốc | Số mẫu | Mean | p95 |
|---|---:|---:|---:|
| PAD inference, ms | 143 | 2.987 | 3.745 |
| Detection/PAD/tracking pipeline, ms | 143 | 26.459 | 32.208 |
| Decision/diagnostics, ms | 143 | 0.440 | 0.500 |

FPS143/8.040122=17.786. Offline engine-only p95 khoảng 0.012–0.020 ms ở
snapshot2 không có model/camera/UI/JSON/I/O, không phải pipeline nhanh hơn.
Các run và exploratory có clock/denominator khác nhau, được báo cáo riêng.
Chưa có thay đổi tối ưu runtime hoặc khẳng định tốc độ xác nhận an toàn hơn.

## Regression, tái lập và việc còn lại

**516/516 test PASS**, [log đầy đủ](evidence/pad-veto-regression-tests.txt).
Có regression đủ 143 frame thực đã ghi, stable counters/latch/veto, confirmation
theo cả số frame lẫn thời gian, quality/gap/epoch/clock, late negative giữ
sticky, synthetic attack probe, không dùng GT trong engine, ERROR/N/A, input
hash, output private và preprocessing/model CPU thật trong bộ test chung.
Test phần mềm không là 516 lượt trình diện PAD mới.

Checkpoints: `fece88f` cho phân tích trước thay đổi, `ef8c113` cho ablation
và probe bị loại. Mô hình/cấu hình detector/PAD/cropper/tracker/challenge và
YAML profile giữ nguyên byte so với 90fac9b. Legacy Temporal chỉ thêm hook
nội bộ giữ nguyên hành vi, không thay policy vận hành. Không thêm profile
cho probe; không cập nhật fingerprint của run đang phân tích. Sau thay code,
nếu thu validation tiếp phải tạo run mới; run143 giữ làm bằng chứng lịch sử.

Tái lập offline, dùng thư mục output **mới** và không mở camera:

```bash
.venv/bin/python -m evaluation.pad_trial_diagnosis \
  --run-dir reports/pad_temporal_validation_1 --trial-id T01_P01_001 \
  --output reports/pad_veto_diagnosis_recheck

.venv/bin/python -m evaluation.pad_confirmation_ablation \
  --run-dir reports/pad_temporal_validation_1 --run-dir reports/pad_pilot_2 \
  --exploratory-log logs/private/20261103T180952-9f7819f4.jsonl \
  --output reports/pad_confirmation_recheck
```

Điểm còn mở: model mâu thuẫn trên người thật, replay 104 raw LIVE, thiếu raw
pixel để phân tích nguyên nhân hình ảnh và thiếu tập held-out. Muốn giảm BPNRR
cần bằng chứng phân biệt mạnh hơn đã validation hoặc cải thiện input có kiểm
soát; không tự coi negative đã giải quyết chỉ bằng majority LIVE. Official
vẫn 0/80, chưa có cơ sở tuyên bố đạt chuẩn hoặc chống giả mạo hoàn chỉnh.
