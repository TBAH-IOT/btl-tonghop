# Giai đoạn 3: tích hợp candidate, audit và validation tiếp theo

Các giai đoạn trước có checkpoint riêng: baseline `73b64cc`, Adaptive Quality
`4729ed6`, Temporal/ablation `d202a5d`. Giai đoạn này thêm profile chọn tường minh
trong `config/pad_optimization.yaml`; **không đổi `config/liveness.yaml`**, model,
crop hoặc ngưỡng PAD. `run.sh liveness` và default đánh giá cũ giữ nguyên trong
khi các candidate chưa được validation đủ.

## Hành vi và phép so sánh được tách riêng

| Profile | Policy | Khác profile trước |
|---|---|---|
| baseline_diagnostics | last_frame_v1 | Thêm quality/crop/track diagnostics, quality retry tắt |
| quality_retry | last_frame_v1 | Chỉ bật retry detector khi NO_FACE/SMALL_FACE |
| temporal_fresh | temporal_v2 | Thêm sustained temporal trên quality baseline, không retry |
| temporal_hold | temporal_v2 | Chỉ bật negative hold |
| temporal_rolling | temporal_v2 | Chỉ giữ LIVE history qua scored gray |
| temporal_negative_latch | temporal_v2 | Chỉ bật negative-only final latch |

Quality retry và Temporal không được gộp thành một phép ablation. Diagnostic
adapter có thể **hạ** metadata GOOD mâu thuẫn pixel gốc; bất kỳ khác biệt raw PAD
so baseline phải được ghi riêng, không coi diagnostics là kết quả đồng nhất đã
chứng minh trên mọi ảnh. Chưa có webcam trial cho các profile mới.

Runner vẫn nhận `VideoSource`/detector/PAD qua interface. Tracking chỉ cung cấp
ID/epoch cho detection **hiện tại**, không lấy crop từ bbox dự đoán hoặc làm
mượt. Sau inference kiểm tra timestamp arrival với clock monotonic; quá hạn,
timestamp tương lai, AMBIGUOUS/REACQUIRED hoặc không gán được track thì bỏ quyền
dùng bằng chứng hiện tại. Raw SPOOF không đủ continuity vẫn veto LIVE, không
trở thành bằng chứng để phân loại SPOOF. Frame quality skip không tự cấp LIVE.
Giới hạn tuổi frame lấy từ tham số `max_gap_ms` đã freeze (hiện 500 ms).

Temporal kiểm tra lại sau cleanup; lỗi camera/model/UI/clock thành ERROR và giữ
sticky acceptance. Không dùng raw LIVE thoáng qua làm acceptance của Temporal.
Hard-kill recovery lấy sticky temporal từ journal số và giữ lượt ERROR/thiếu
timing, không xóa lượt lỗi hoặc ghi đè retry.

CSV cũ giữ nguyên schema. Profile mới thêm raw-vs-decision, track/epoch, bbox,
quality subreasons, confidence/blur, crop thực, thời điểm quyết định và input
Temporal. Không lưu ảnh/embedding. `camera_metadata_json` lưu thời điểm finish
thật và kết quả cuối. Reporter tái dựng từng prefix và finish để phát hiện score,
nhãn, sticky, continuity hoặc thời hạn không nhất quán; không chỉ tin final CSV.

Fingerprint khóa cả YAML profile, effective parameters, source, HEAD, model,
config và môi trường. Run cũ đọc lại được như lịch sử; thay code/profile phải
tạo validation run mới, không cập nhật fingerprint của pilot cũ.

## Số liệu, regression và lỗi chưa giải quyết

[Ablation offline 22 attempt](evidence/pad-optimization-ablation.md) trên cùng
3377 frame: baseline non-response10/22, latch9/22; APCER PRINT/PHONE/REPLAY
baseline0/2,0/4,0/3 và latch0/2,0/4,0/4; BPCER0/3 cả hai; APNRR43.75%→37.5%,
**BPNRR50%→50%**. Raw UNKNOWN và hai ERROR được giữ nguyên. Genuine denial
33.33%→50%, attack acceptance0/16 không đổi. Các tỷ lệ nhãn và planned-only
riêng trong [JSON](evidence/pad-optimization-ablation.json).

Không có phiên trình diện mới; **FPS/latency candidate mới NOT_EVALUABLE**.
Decision-only replay p95 khoảng0.0150–0.0185 ms không gồm model/camera/UI. Pilot
cũ20.143 FPS, PAD p953.245 ms và pipeline p9529.423 ms chỉ là baseline. Trong
validation mới runner đo riêng inference, detection+PAD+tracking pipeline,
decision và cửa sổ trial; FPS thực bao gồm acquisition/UI/journal. Timing
pipeline không gồm decision_ms; report ghi rõ phạm vi và mẫu số.

Bộ regression tích hợp **488/488 PASS**, chạy bằng `bash scripts/test.sh`;
[log giai đoạn3](evidence/pad-optimization-stage3-tests.txt) gồm toàn bộ test
cũ và các module mới; fixture có nhãn EXAMPLE_ONLY. Integration CPU thật dùng
YuNet/MiniFASNetV2 trên minh họa công khai trong RAM, kiểm tra original pixels,
current tracks, raw score, prefix/finish replay; không đo accuracy hoặc thêm
trial PAD. Các kiểm tra config/fingerprint/recovery/report giữ các schema cũ.
Lỗi model/GUI/clock trước khi tạo Temporal engine cũng được giữ trong CSV và
báo cáo ERROR/non-response. Đã kiểm tra link tài liệu và `git diff --check`;
diff của liveness config, detector, cropper, tracker và challenge gốc đều rỗng.

LOW_QUALITY cũ không có subreason/pixel để phục hồi; context thật còn thiếu;
NO_FACE chưa có nhãn recall. Retry người thật có bằng chứng raw LIVE/SPOOF
xung đột vẫn UNKNOWN, không majority thành LIVE. Điểm yếu104 passive LIVE
replay cũ vẫn mở. Chưa chứng minh giảm BPNRR hoặc an toàn latch khi đổi người
ngoài thực tế. Jetson/IP camera chưa được benchmark; phần Temporal không phụ
thuộc nguồn nhưng backend mới phải giữ đúng hợp đồng clock/crop và kiểm thử lại.
Official0/80; không có tuyên bố đạt chuẩn hoặc mốc điểm.

## Chạy validation

Tạo run mới từ commit cuối, không mở camera ở bước plan:

```bash
bash scripts/eval_pad.sh plan --output reports/pad_temporal_validation_1 \
  --phase pilot --seconds 8 --optimization config/pad_optimization.yaml \
  --profile temporal_negative_latch
```

Đây là candidate để kiểm chứng và có thể bị loại, chưa phải policy được chọn
triển khai. Dùng lại asset hiện có cho validation thì giữ đúng source ID; không
đổi tên để giả thành held-out. Lượt đầu chỉ người thật, ánh sáng bình thường,
khoảng60 cm, chính diện, giữ mặt trong khung và nhìn vào camera. Countdown8
giây để chuẩn bị, sau đó đo8 giây; không Ctrl+C khi lượt còn chạy:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/eval_pad.sh" trial --run-dir reports/pad_temporal_validation_1 --trial-id T01_P01_001 --countdown 8
```

Lưu mọi UNKNOWN/ERROR. Thử lại dùng `--repeat-of`, không lặp ID cũ. Sau từng
nhóm tính lại báo cáo, không mở camera:

```bash
bash scripts/eval_pad.sh report --run-dir reports/pad_temporal_validation_1
```

Đối chứng quality phải tạo run riêng `--profile baseline_diagnostics`, sau đó
run khác `--profile quality_retry`, giữ model/policy/điều kiện giống nhau và
ghi khác biệt bố trí thực tế. Chưa bật retry trong Temporal trước khi so sánh
LIVE lẫn ba nhóm tấn công. Không freeze trước review; official chỉ thực hiện
sau validation bằng phiên/asset mới thực sự.
