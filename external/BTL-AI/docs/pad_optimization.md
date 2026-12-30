# Tối ưu Face Anti-Spoofing: chất lượng và quyết định theo thời gian

Giai đoạn chẩn đoán tiếp theo: [PAD Score & Crop Audit](pad-score-crop-audit-report.md).
Đã xuất đủ 143 score và correlation geometry/blur; không sửa crop/gate từ
tương quan. Có exact-input capture theo opt-in mỗi lượt và kế hoạch khoảng
cách 60/80/100 cm riêng (0/36), không là test accuracy chính thức. Model,
YAML và policy giữ nguyên; [lệnh thử mới](pad_score_crop_audit.md).

Cập nhật sau trial143 frame: [báo cáo chẩn đoán và confirmation offline](pad-veto-report.md).
Firstveto do một frame, negative latch không bật; bỏ chặn pending negative
tạo37 prefix LIVE trước khi negative muộn được xác nhận nên bị loại. Không
thay policy vận hành hoặc sửa kết quả gốc;516/516 regression PASS.

Bản triển khai hiện tại gồm các checkpoint riêng, có số liệu và regression:
[0 — phân tích baseline](pad-optimization-stage0.md),
[1 — Adaptive Quality](pad-optimization-stage1.md),
[2 — Temporal và ablation](pad-optimization-stage2.md),
[3 — tích hợp, log và validation](pad-optimization-stage3.md).
[Snapshot số liệu v5](evidence/pad-optimization-ablation.md) giữ cả prototype
kém hơn; [JSON](evidence/pad-optimization-ablation.json) có tỷ lệ mọi nhãn,
APCER/BPCER/APNRR/BPNRR, mẫu số all-attempt và planned-only, timing và SHA256.
Các snapshot v2/v3 mô tả bên dưới là lịch sử thử nghiệm, không phải phiên webcam
mới; v5 xác nhận lại cùng kết quả trên bản Temporal đã sửa biên clock/expiry.

**Kết luận hiện tại:** chưa giảm được BPNRR. Negative latch giảm một attack
non-response, nhưng all22 genuine denial xấu hơn baseline. Retry detection cần
validation riêng; không bật đồng thời quality retry và Temporal để che yếu tố
nào tạo ra thay đổi. Không thay checkpoint, train lại hoặc nới ngưỡng.

Đây là **phiên bản phát triển/validation mới**, được người dùng yêu cầu sau khi
review pilot. Giữ [REPORT.md](../REPORT.md), CSV pilot và cấu hình baseline làm
bằng chứng lịch sử. Official vẫn **0/80**; kết quả ablation trên dữ liệu đã xem
không là test độc lập hoặc chứng minh đã sửa điểm yếu replay.

## Vì sao cần hai phần tách biệt

Pilot `pad_pilot_20261104T005607_7abe7672` có 20 planned ID và hai retry:
10/22 non-response, APNRR 43.75%, BPNRR 50%. Có 3377 frame nhưng chỉ 1917 có PAD
score; 1131 LOW_QUALITY, 111 INSUFFICIENT_CONTEXT, 218 NO_FACE. BPCER chỉ binary
0/3 không thể mô tả đầy đủ các lần người thật bị từ chối.

- **AdaptiveQuality**: đo và ghi rõ confidence/blur/kích thước/vùng biên, vùng
  context còn dùng được và bbox gốc; chỉ chạy PAD khi đủ bằng chứng.
  Không tự biến frame mờ, mất mặt hoặc thiếu context thành LIVE.
- **TemporalDecision**: tổng hợp bằng chứng đã xử lý theo thời gian, reset khi
  mất/đổi đối tượng hoặc lỗi, xuất nhãn hiện tại và lý do. Cần đủ bằng chứng LIVE
  ổn định; không giữ LIVE vô hạn qua UNKNOWN hoặc nhảy người.

Phạm vi chỉ PAD; không nhận diện thành viên, không retrain, không gọi
AuthorizationPolicy, cử chỉ hoặc SPI. Ngưỡng score của model và trọng số giữ
nguyên; mọi thay đổi chất lượng/temporal là policy mới cần validation riêng.

Adapter hiện có tại [adaptive_quality.py](../src/vision/adaptive_quality.py):
`detect(image)`, `check(original_image, face)`, `diagnostics()`. Retry đa tỉ lệ
1.5/2.0 là tùy chọn và mặc định tắt; chỉ cân nhắc khi NO_FACE/SMALL_FACE. Mọi box
và quality được tính lại ở ảnh gốc; PAD dùng ảnh gốc, không lấy kích thước ảnh
upscale để hợp thức hóa mặt nhỏ. Diagnostics có quality subreasons, crop yêu
cầu/có hiệu lực, guidance và trạng thái retry. Chưa có nới quality, padding,
crop EMA hay tự tăng score. Adapter không tự chứng minh người/track liên tục;
đó là dữ liệu caller/tracker phải cung cấp cho quyết định temporal.

## Offline pilot có thể và không thể đo gì

| Hạng mục | Tình trạng trên pilot cũ | Giới hạn |
|---|---|---|
| Baseline `last_frame_v1` | Có thể tái tính | Giữ final/sticky và ERROR gốc, đủ 22 attempt + planned-only 20 |
| Temporal trên chuỗi score/nhãn cũ | Có thể mô phỏng theo prefix | Chỉ các score baseline đã tính; không rerun model/camera |
| Nới/chỉnh quality gate | `NOT_EVALUABLE` | Không raw frame, confidence/blur hoặc quality subreason chi tiết |
| Đổi crop/padding/scale | `NOT_EVALUABLE` | Không pixel/bbox/context geometry để tạo crop mới |
| Theo dõi người/epoch | `NOT_EVALUABLE` | Frame CSV không có bbox/track ID/epoch; một mặt không chứng minh cùng người |
| FPS/latency pipeline mới | `NOT_EVALUABLE` | Tái đọc CSV không đo chi phí inference/tracker mới |

Không suy ra LOW_QUALITY là LOW_CONFIDENCE: baseline đã gộp nhiều lý do. Không
điền score giả cho frame bị skip, dùng score lân cận thay pixel thiếu, hoặc chọn
policy riêng cho ground truth LIVE/SPOOF. Trường hợp `T01_P01_002_R001` có 7 LIVE,
52 SPOOF, 91 UNKNOWN phải được giữ; không đổi thành SPOOF chỉ vì đa số frame có
nhãn đó. Policy bảo thủ đang thử trả UNKNOWN khi từng có cả LIVE và SPOOF.
`T04_P01_004` có
137 SPOOF rồi kết thúc UNKNOWN cũng phải giữ lịch sử và lý do cuối.

## Capture stage3 có selection bias

Năm bộ index trong `logs/private/*-frames/index.jsonl` có tổng 183 PNG: 1, 2, 60,
60, 60. Tất cả được chọn khi baseline có PAD score hữu hạn, detection GOOD;
không có pixel của quality/context rejects. [Bộ ghi](../src/private_capture.py)
giới hạn tối đa 60 PNG/phiên, cách ≥500 ms, nên các bộ 60 ảnh cũng chỉ phủ phần
đầu phiên. Đây là dữ liệu chẩn đoán có điều kiện theo baseline, không là tập đo
quality recovery hoặc trial temporal đầy đủ.

Replay được xác nhận chỉ có capture từ 0.480–43.902 giây của phiên 90 giây;
đối chứng đầu 0.404–39.771 giây, retry 2.253–33.825 giây. Ca 104 passive LIVE
trước capture vẫn mở, chưa có pixel để tái hiện trọn vẹn. Không lấy 183 ảnh làm
183 trial hoặc dùng các frame LIVE đã được chọn để chứng minh BPCER mới thấp.

`VID20261104010614.mp4` là video người thật gốc. Đọc trực tiếp file đó là đầu vào
bona fide, không tự gắn SPOOF; replay attack cần webcam thu màn hình đang phát
video. Không đổi nhãn để phù hợp mục tiêu ablation.

## Quy tắc ablation bất biến và nhân quả

`evaluation.pad_ablation` chỉ đọc config/manifest/trial/frame CSV pilot, kiểm tra
hash và tính nhất quán trước khi mô phỏng. Không ghi vào run gốc, không mở camera
hoặc tải model. Ground truth chỉ được dùng **sau** khi đã có quyết định để tính
metric; engine chỉ nhận dự đoán và thời điểm đã quan sát, không nhìn frame tương
lai, tên trial, loại tấn công hoặc nhãn người thật/giả.

Mỗi trial có engine mới. Trạng thái LIVE hiện tại có thể bị thu hồi;
`ever_accepted_live` giữ true nếu policy temporal từng xuất LIVE tại bất kỳ
prefix hợp lệ nào. Sticky mới này không được sao chép từ baseline any-frame
LIVE. ERROR gốc vẫn ERROR và không xóa lịch sử chấp nhận trước lỗi; multi-face
vẫn contamination. Các frame không score giữ UNKNOWN/NO_FACE, không là score 0.

Không có geometry cũ nên chuỗi solo chỉ là proxy; phải ghi giả định một đối
tượng liên tục giữa các quan sát hợp lệ và giới hạn không kiểm chứng đổi người.
Không trình bày proxy này như đã kiểm thử per-track/epoch của adapter mới.

Đầu ra gồm baseline riêng, các cấu hình temporal cố định, quyết định từng trial,
lịch sử theo prefix và metric **mọi 22 attempt** cùng **planned-only 20**. Giữ
APCER từng loại, BPCER, sticky attack accept, bona-fide denial, APNRR/BPNRR và
mẫu số; không chọn một policy thắng bằng accuracy binary hoặc tự loại retry.
Ảnh hưởng quality/crop luôn ghi `NOT_EVALUABLE` với dữ liệu pilot này.

```bash
.venv/bin/python -m evaluation.pad_ablation \
  --run-dir reports/pad_pilot_2 \
  --output reports/pad_ablation_v3
```

Thư mục kết quả riêng tư, Git bỏ qua; không chứa ảnh hoặc embedding. Lệnh trên
đã chạy thành công; bốn input SHA256 trước/sau giống nhau. Không ghi đè CSV hay
báo cáo pilot gốc. Thư mục output phải mới; chạy lại cần đổi tên output để giữ
nguyên lần phân tích trước. Đây không là phiên webcam mới.

## Prototype bảo thủ ban đầu: availability kém hơn

Snapshot `reports/pad_ablation_v2` giữ nguyên baseline và hai candidate đầu,
dùng ngưỡng PAD cũ LIVE ≥0.9/SPOOF ≤0.2. Candidate có
ít nhất 3 frame cùng nhãn, kéo dài ≥250 ms, cửa sổ 1000 ms, max gap 500 ms;
khác nhau **chỉ** `hold_spoof=false/true`. Khi bật, chỉ giữ SPOOF tối đa 500 ms;
không giữ LIVE qua frame gray-zone/không score. Bất kỳ SPOOF hợp lệ nào veto LIVE
trong phần còn lại của trial; từng có cả raw LIVE và SPOOF thì UNKNOWN. Không
chọn tham số bằng ground truth hoặc chạy grid search.

| Policy | All22 binary / non-response | APNRR | BPNRR | Bona fide chưa từng LIVE | Sticky attack accept |
|---|---|---|---|---|---|
| Baseline last_frame_v1 | 12 / 10 | 7/16 =43.75% | 3/6 =50% | 2/6 =33.33% | 0/16 |
| Temporal không hold | 7 / 15 | 11/16 =68.75% | 4/6 =66.67% | 3/6 =50% | 0/16 |
| Temporal hold SPOOF | 7 / 15 | 11/16 =68.75% | 4/6 =66.67% | 3/6 =50% | 0/16 |

**Cả hai candidate hiện làm availability kém hơn baseline trên pilot này.**
All22: candidate có 2 LIVE, 5 SPOOF, 13 UNKNOWN, 2 ERROR. APCER binary lần lượt
0/1 PRINT, 0/3 PHONE_PHOTO, 0/1 REPLAY_VIDEO; BPCER 0/2, không mô tả 15 lượt
non-response. Không dùng accuracy binary 7/7 làm bằng chứng cải thiện.

Planned-only20: baseline 11 binary/9 non-response; candidate 6/14, APNRR
11/15 =73.33% so với 7/15 =46.67%, BPNRR 3/5 =60% so với 2/5 =40%.
Candidate không còn replay final binary nên APCER_REPLAY_VIDEO/APCER_worst/ACER
đều N/A trong tập planned-only, không được điền 0. Retry không bù planned ID.

Flag negative hold không đổi final trial nào: ở `T04_P01_004`, đoạn UNKNOWN cuối
đủ dài để hết hạn hold 500 ms. Một số final binary khác không còn đủ nhãn liên
tiếp ở cuối để qua stability; bằng chứng LIVE thoáng qua cũ không tự trở thành
temporal LIVE. Không nới tham số để che kết quả bất lợi này. Sticky của baseline
và temporal có ý nghĩa khác nhau và đều được lưu trong `trial_decisions.csv`;
`prefix_decisions.csv` giữ mọi thời điểm quyết định nhân quả.

Microbenchmark trong lần replay: 3377 lệnh `update`/candidate, mean khoảng
0.011–0.013 ms, p95 0.016–0.018 ms, đo bằng `perf_counter_ns` chỉ quanh decision
call. Các số chính xác ở `reports/pad_ablation_v2/ablation.json`; không gồm tạo
engine, camera, detector, PAD, CSV/UI/I/O. Đây không là FPS/latency pipeline mới;
không dùng lại 20.143 FPS baseline để tuyên bố hiệu năng adapter mới.

Đã chạy **12/12 unit test ablation PASS**: prefix nhân quả/không phụ thuộc GT,
reset mỗi trial, lỗi giữ sticky, missing/multi-face/gap, không tạo score giả,
planned-only/retry riêng, từ chối official/corrupt CSV, file gốc bất biến và
quyền private 0700/0600. Đây là test phần mềm tổng hợp, không thêm 12 trial PAD.

## Chuỗi ablation bổ sung, mỗi bước thay một yếu tố

Sau khi thấy prototype làm xấu availability, thêm hai yếu tố riêng, không đổi
ngưỡng, số frame hoặc thời gian ổn định:

- `keep_scored_gray=true`: giữ lịch sử LIVE qua frame gray-zone **có score và
  đã qua quality gate**. Frame hiện tại gray vẫn UNKNOWN; chỉ current raw LIVE
  mới có thể thành temporal LIVE. Unscored/NO_FACE/gap/epoch vẫn reset.
- `final_negative_latch=true`: tại `finish`, có thể kết luận SPOOF từ bằng chứng
  âm đã ổn định trong cùng continuity nếu vẫn có mặt hiện tại và quan sát mới
  còn hạn. Không latch LIVE; mixed raw LIVE/SPOOF vẫn UNKNOWN, lỗi/mất mặt/đổi
  người/gap/multi-face hủy latch. Nhãn frame UNKNOWN ban đầu vẫn được giữ trong
  prefix CSV, không tạo lại score giả.

Snapshot mới `reports/pad_ablation_v3` giữ đủ cả năm policy; không xóa hai policy
kém hơn và không tự chọn policy thắng:

| Policy | All22 binary / non-response | APNRR | BPNRR | Bona fide chưa từng LIVE | Sticky attack accept |
|---|---|---|---|---|---|
| last_frame_v1 | 12 / 10 | 7/16 =43.75% | 3/6 =50% | 2/6 =33.33% | 0/16 |
| strict_fresh | 7 / 15 | 11/16 =68.75% | 4/6 =66.67% | 3/6 =50% | 0/16 |
| strict_hold | 7 / 15 | 11/16 =68.75% | 4/6 =66.67% | 3/6 =50% | 0/16 |
| rolling_hold | 8 / 14 | 11/16 =68.75% | 3/6 =50% | 3/6 =50% | 0/16 |
| rolling_negative_latch | 13 / 9 | 6/16 =37.5% | 3/6 =50% | 3/6 =50% | 0/16 |

Planned-only20: baseline 11 binary/9 non-response; strict 6/14; rolling_hold
7/13; rolling_negative_latch 12/8. Latch có APNRR6/15 =40% so với baseline
7/15 =46.67%; BPNRR2/5 =40% và denial2/5 =40% không đổi. Strict và rolling_hold
không có replay binary trong planned-only nên APCER_REPLAY/ACER N/A; latch có
đủ nhóm nhưng mẫu số vẫn rất nhỏ.

**Chỉ cải thiện một attack non-response trên pilot đã xem**, không phải phục
hồi pixel/chất lượng. `T04_P01_004` được final SPOOF nhờ negative latch trong
proxy continuity; per-frame tail vẫn UNKNOWN. All22 denial tăng 33.33%→50% vì
retry người thật có raw LIVE/SPOOF xung đột không còn được temporal chấp nhận;
không che đánh đổi này bằng APNRR giảm. BPNRR all22 vẫn 50%. Bằng chứng thiếu
track/epoch và clock arrival thực chưa đủ để khẳng định latch an toàn khi đổi
người hoặc triển khai webcam. Ca 104 passive LIVE replay cũ vẫn mở.

V3 đo 3377 update/candidate, mean decision-only khoảng 0.010–0.013 ms,
p95 0.016–0.021 ms trong lần chạy này; đây là microbenchmark cục bộ, không phải
FPS hoặc latency AI mới. **14/14 unit test ablation PASS**, thêm kiểm tra chuỗi
thay một yếu tố, gray có score so với unscored, negative latch chỉ thay finish
và không tạo LIVE. Số test tổng hợp không được cộng vào trial PAD.

## Validation tiếp theo

1. Kiểm tra unit test về prefix nhân quả, reset/mất mặt/gap, lỗi và sticky LIVE;
   tái tính baseline để đối chiếu với snapshot pilot gốc.
2. Review các biến thể temporal trên pilot, gồm cả trường hợp BPCER/denial tăng;
   ghi rõ đây là chọn policy bằng validation, không phải kết quả official.
3. Với adapter quality mới, thu phiên validation mới và log đủ bbox/epoch,
   quality subreasons, confidence/blur, crop hiệu dụng và reason không score.
   Chỉ lưu raw ảnh khi người dùng chọn chẩn đoán riêng tư, không tự bật lưu ảnh.
4. Thử cùng model/policy trên LIVE, PRINT, PHONE_PHOTO, REPLAY_VIDEO, giữ mọi
   non-response; đo lại inference và pipeline mới thay vì mượn FPS baseline.
5. Freeze sau validation; official dùng phiên và asset held-out thật. Hiện chỉ
   có asset đã dùng, không đổi ID cũ để giả thành nguồn mới. Nếu thiếu loại tấn
   công, ghi NOT_TESTED/N/A, không yêu cầu mua thiết bị hay bịa số liệu.

Chưa có cơ sở nói AdaptiveQuality đã khôi phục bao nhiêu frame, temporal đã sửa
replay hoặc hệ thống đạt chuẩn ISO/điểm số. Kết quả phải nêu cả cải thiện lẫn
đánh đổi sau khi có phép thử tương ứng.
