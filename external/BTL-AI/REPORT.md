# Báo cáo Face Anti-Spoofing

[Hồ sơ nộp: tám slide, lời dẫn, video và câu hỏi bảo vệ](docs/pad-submission-20261210.md)
đã được chuẩn bị từ các snapshot bên dưới; không tạo mẫu test mới.

**Test P01 ngày 10/12/2026: bảng phân loại sau lọc có 74 lượt, 19 LIVE/55 SPOOF.**
Tách sáu UNKNOWN khỏi bảng phân loại theo yêu cầu sau đo, lưu riêng lý do loại;
bộ nguồn đủ 80/80 ID, không retry, tỷ lệ có kết quả binary 92,5%. Không có lượt
mang nhãn giả mạo từng passive/temporal LIVE; APNRR bộ nguồn 5/60 = 8,33%,
BPNRR 1/20 = 5%, FPS trên đủ 80 lượt là 19,10. T03_P01_018 có điều kiện chưa
xác minh; log gốc giữ nguyên. Chưa đủ bằng chứng quy tất cả UNKNOWN cho chói.
Không train hoặc đổi
model/ngưỡng, không đo danh tính/challenge/cấp quyền, không tuyên bố đạt chuẩn
hay điểm số. [Báo cáo, mẫu số, lỗi và đối chiếu 12.267 frame](docs/pad-solo-test-20261210.md).
[Kịch bản demo và bộ bàn giao PAD](docs/pad-handoff-20261210.md).
[Đã diễn tập bốn lượt riêng](docs/pad-demo-20261210.md): một LIVE, ba SPOOF;
không cộng vào test 80 lượt. Đã [quay thêm phiên demo riêng bốn clip](docs/pad-recorded-demo-20261210.md)
và ghép MP4 66 giây, một LIVE/ba SPOOF; không cộng vào số liệu test.

Các phần dưới là snapshot lịch sử của những run riêng. Những mốc `0/80` và
metric pilot cũ được giữ nguyên theo thời điểm báo cáo, không phải trạng thái
của run test P01 mới; không gộp các run hoặc suy thành ablation trước/sau.

**Nguồn nhóm ngày 10/12/2026:** đã audit 85 file E/V, giữ bộ nguồn chất lượng
cao của Huấn/Hào/Hoàng và tạm loại Nhật Trung; 120 template ứng viên, 48 file
nguồn. 45 file test giữ riêng. [Báo cáo và 640 regression PASS](docs/collection-quality-report.md).
Chưa train PAD, chưa publish gallery hoặc thêm kết quả camera/PAD mới; không
thay đổi metric pilot lịch sử bên dưới.

**Đợt phần mềm 09/12/2026:** [bàn giao từng giai đoạn](docs/team-delivery-report.md),
[thu từ xa](docs/remote-data-collection.md). Baseline580, regression cuối620
PASS; không thêm kết quả camera/PAD thực hoặc cập nhật các metric pilot lịch sử
bên dưới. Thiếu source ba người, model tay/cử chỉ nhóm, giao thức và phần cứng
đích được ghi rõ, không dùng unit test thay bằng chứng nghiệm thu.

**PAD Score & Crop Audit:** đã phân tích đủ 143 score với đồ thị frame 21/71/139.
Tương quan score–diện tích bbox Pearson 0.9085 ở level còn 0.0530 ở sai phân;
chưa chứng minh crop gây đổi nhãn. Giữ nguyên model/YAML/quality/Temporal và
UNKNOWN gốc. Có capture đúng tensor 80×80 theo consent riêng lượt, chức năng
xóa và dataset `pad_score_crop_distance_v1` chẩn đoán 36 lượt, hiện 0/36.
[Báo cáo, 580/580 regression và các giới hạn](docs/pad-score-crop-audit-report.md),
[hướng dẫn Ubuntu](docs/pad_score_crop_audit.md). Không gộp audit này vào pilot
22 attempt hoặc test chính thức 0/80 bên dưới, không công bố accuracy từ audit.

**Chẩn đoán mới cho T01_P01_001 của run051328:** đủ143 score,40 LIVE/27 SPOOF/
76 gray UNKNOWN; veto đầu ở frame21 đơn lẻ, negative_latch chưa từng bật.
Cuối lượt có negative đủ thời gian; probe trì hoãn veto tạo37 prefix LIVE khi
nghi ngờ chưa được giải quyết nên bị loại. Giữ kết quả gốc UNKNOWN; không
đổi model/threshold hoặc bật probe. [Báo cáo nguyên nhân, before/after, replay,
quality/crop và516 regression test](docs/pad-veto-report.md). Lượt mới thuộc
validation riêng, không cộng vào22 attempt pilot lịch sử bên dưới.

**Cập nhật tối ưu Adaptive Quality + Temporal:** đã triển khai các candidate
riêng, giữ nguyên model/ngưỡng và số liệu baseline bên dưới. So sánh offline
22 attempt: biến thể negative latch giảm non-response **10/22→9/22**, APNRR
43.75%→37.5%; **BPNRR vẫn 50%**, genuine denial tăng 33.33%→50%. Không có
attack LIVE mới trên 16 attempt đã xem. Chưa chứng minh phục hồi quality hoặc
giảm BPNRR trên webcam mới; chưa chọn candidate làm default triển khai.
Xem [báo cáo từng giai đoạn và ablation](docs/pad_optimization.md),
[đầy đủ APCER/BPCER/mẫu số](docs/evidence/pad-optimization-ablation.md) và
[tỷ lệ nhãn, provenance](docs/evidence/pad-optimization-ablation.json).
Các UNKNOWN/ERROR gốc và ca 104 passive LIVE replay vẫn giữ trong bằng chứng.

**Đã thử đủ 20 lượt pilot theo kế hoạch và giữ thêm 2 lượt retry. Có 10/22 lượt
không đưa ra quyết định nhị phân. Bộ test chính thức vẫn `NOT_EVALUATED`: 0/80.**
Hoàn tất pilot nghĩa là đã thử đủ planned ID, gồm lỗi; chưa phải đạt yêu cầu
accuracy hoặc đã thông qua validation. Phạm vi chỉ passive PAD của **P01** theo
[TEST.md](TEST.md), không đánh giá danh tính, challenge, cấp quyền hay phần cứng.

## Nguồn và protocol

Run `pad_pilot_20261104T005607_7abe7672`, thư mục riêng tư
`reports/pad_pilot_2/`: `config.json`, `manifest.json`, `trials.csv`,
`frame_predictions.csv`, `metrics.json` và báo cáo sinh lại. Số liệu công bố tại
[bản tóm tắt đã lược dữ liệu riêng tư](docs/evidence/pad-pilot-summary.json).
Đã đọc lại cả trial/frame CSV; giữ nguyên hai `KeyboardInterrupt` và liên kết
retry, không chọn riêng các lượt thành công.

Mỗi lượt dự kiến đo 8 giây, countdown/reset riêng; T01 LIVE, T02 PRINT,
T03 PHONE_PHOTO, T04 REPLAY_VIDEO, ban đầu 5 lượt/loại. Ground truth và nguồn do
người thử khai báo. Các nhãn ánh sáng/khoảng cách/góc trong manifest là điều kiện
kế hoạch; metadata không tự chứng minh đã bố trí chính xác. Không lưu raw frame
trong pilot này, nên chuyển động PLAY và nội dung trình diện không được kiểm
chứng độc lập bằng hình ảnh. Một P01 và các nguồn lặp lại không là đánh giá đa
danh tính hoặc các trial độc lập thống kê.

Policy `last_frame_v1`: final là nhãn frame cuối, không thêm smoothing; nhiều
mặt làm UNKNOWN, lỗi làm ERROR. `valid_processed` chỉ đúng khi final LIVE/SPOOF.
`ever_accepted_live` giữ mọi lần single-face passive LIVE trong lượt, kể cả khi
final UNKNOWN/ERROR; đây là proxy chấp nhận của classifier, không đo quyền điều
khiển. UNKNOWN/NO_FACE/ERROR là non-response, không được tính là SPOOF đúng.

## Kết quả: mọi attempt và planned-only

| Nhóm | Mọi attempt | LIVE | SPOOF | UNKNOWN | ERROR | Binary / non-response |
|---|---:|---:|---:|---:|---:|---:|
| Người thật | 6 | 3 | 0 | 2 | 1 | 3 / 3 |
| PRINT | 5 | 0 | 2 | 3 | 0 | 2 / 3 |
| PHONE_PHOTO | 5 | 0 | 4 | 1 | 0 | 4 / 1 |
| REPLAY_VIDEO | 6 | 0 | 3 | 2 | 1 | 3 / 3 |
| Tổng | 22 | 3 | 9 | 8 | 2 | 12 / 10 |

![Kết quả mọi lượt pilot, gồm UNKNOWN và ERROR](docs/evidence/pad-pilot-outcomes.png)

Hai retry là `T01_P01_002_R001` (UNKNOWN) và `T04_P01_001_R001` (SPOOF).
**Planned-only 20 lượt**, bỏ riêng hai retry khỏi mẫu số nhưng vẫn giữ bản gốc:
người thật 3 LIVE/1 UNKNOWN/1 ERROR; PRINT và PHONE_PHOTO như bảng; replay
2 SPOOF/2 UNKNOWN/1 ERROR. Tổng 11 binary, 9 non-response.

| Chỉ số | Mọi 22 attempt | Planned-only 20 |
|---|---|---|
| APCER PRINT, chỉ binary | 0/2 = 0% | 0/2 = 0% |
| APCER PHONE_PHOTO, chỉ binary | 0/4 = 0% | 0/4 = 0% |
| APCER REPLAY_VIDEO, chỉ binary | 0/3 = 0% | 0/2 = 0% |
| BPCER, chỉ binary | 0/3 = 0% | 0/3 = 0% |
| Attack_Accept_Rate, sticky LIVE | 0/16 = 0% | 0/15 = 0% |
| BonaFide_Denial_Rate, chưa từng LIVE | 2/6 = 33.33% | 2/5 = 40% |
| APNRR, attack non-response | 7/16 = 43.75% | 7/15 = 46.67% |
| BPNRR, người thật non-response | 3/6 = 50% | 2/5 = 40% |

APCER_worst và ACER nội bộ của cả hai tập là 0% **có điều kiện trên các lượt
binary với mẫu số nhỏ**; chúng không phản ánh 10/22 non-response. Confusion
positive=SPOOF của mọi attempt: TP=9, FN=0, FP=0, TN=3; loại 10 non-response.
Planned-only: TP=8, FN=0, FP=0, TN=3; loại 9. Precision/recall/F1/accuracy binary
đều 100% trên 12 lượt (planned-only 11), không phải accuracy của toàn bộ pilot
và không là kết luận độ chính xác 100% ngoài thực tế.

![Confusion của pilot, chỉ các lượt binary](docs/evidence/pad-pilot-confusion_matrix.png)

![Các tỷ lệ lỗi binary có mẫu số hạn chế](docs/evidence/pad-pilot-error_rates.png)

## Vấn đề cần review trên pilot

- `T01_P01_002` bị `KeyboardInterrupt` trước frame đo đầu tiên; retry có 7 frame
  LIVE, 52 SPOOF, 91 UNKNOWN, cuối UNKNOWN. Đây là dao động rõ trên nhãn người
  thật; sticky=true nhưng final non-response. **52 frame SPOOF không được biến
  thành 52 trial BPCER**, cũng không bị che bởi BPCER binary 0/3.
- `T01_P01_004` có 111 INSUFFICIENT_CONTEXT và 48 LOW_QUALITY, không có PAD score.
  Cần phân biệt điều kiện crop/chất lượng với một quyết định model SPOOF.
- `T04_P01_004` có 137 frame SPOOF, 16 UNKNOWN nhưng frame cuối LOW_QUALITY nên
  final UNKNOWN. `T04_P01_005` có cả 161 frame LOW_QUALITY, không có PAD score.
  Đây là giới hạn availability và phụ thuộc frame cuối, không phải hai lần PAD
  chấm đúng giả mạo.
- `T04_P01_001` bị ngắt sau 210 frame NO_FACE; bản gốc ERROR vẫn có trong mẫu số,
  retry SPOOF có ID mới. Không xóa lỗi để cải thiện tỷ lệ.

Toàn pilot có 3.377 frame: 1.917 được chấm PAD, 1.131 LOW_QUALITY,
111 INSUFFICIENT_CONTEXT, 218 NO_FACE. Frame chỉ dùng chẩn đoán/timing;
không thay số lượt trình diện làm mẫu số metric.

## Hiệu năng và cấu hình thực chạy

| Phép đo | Số mẫu | Mean | p50 | p95 | p99 |
|---|---:|---:|---:|---:|---:|
| PAD inference, ms | 1.917 | 2.629 | 2.498 | 3.245 | 4.017 |
| Detection + PAD pipeline, ms | 3.377 | 24.248 | 24.110 | 29.423 | 33.779 |
| Cửa sổ quyết định trial, ms | 21 | 7983.382 | 8025.082 | 8045.752 | N/A |

FPS_processed = 3.377 frame / 167.651021 giây thực đo = **20.143 FPS**, từ 21
attempt có thời lượng biết được; một lượt ngắt trước khi đo không có thời lượng.
Warm-up/countdown được loại. Inference chỉ tính frame có score; pipeline không
gồm acquisition/UI/I/O, còn FPS toàn cửa sổ có các chi phí đó. Cửa sổ trial
không là độ trễ inference; p95 cần ≥20 mẫu, p99 ≥100. Webcam V4L2 báo 640×480,
30 FPS, frame quan sát 640×480; 30 FPS driver không phải FPS xử lý đã đo.

![Phân bố timing thực đo](docs/evidence/pad-pilot-latency.png)

Fingerprint chạy tại commit `f4840f0f0be7752d55944ede22a59d3b3cf344e3`, SHA256
`5a6c54770125b6c5647386c2177505e166c55c0eef8456c2ee08fdc2053b0b5a`;
manifest `6e7b855c72fac2bb762f55a16a1a07e92b82f77163e74b1df3601b0f19205563`.
Python 3.12.15, OpenCV 4.13.0, NumPy 2.4.2, CPU x86_64 Linux; không dùng SFace
để gate PAD và không đo GPU/Jetson. [MiniFASNetV2](models/public_models/pad_manifest.json)
pretrained Apache 2.0, SHA256
`b32929adc2d9c34b9486f8c4c7bc97c1b69bc0ea9befefc380e4faae4e463907`;
80×80 BGR float32, live-score class 1 cao hơn nghiêng LIVE. Ngưỡng LIVE ≥0.9,
SPOOF ≤0.2, crop 2.7/min 2.0, chất lượng detector ≥0.9 giữ nguyên theo
[cấu hình](config/liveness.yaml). Không đổi model/threshold trong pilot này.

## Bằng chứng exploratory vẫn phải giữ

[Replay 180952](docs/evidence/stage3-replay-trials.json) từng có **104 passive
LIVE**. Challenge chỉ ACTIVE muộn 6.991 giây rồi kết thúc phiên, chưa PASSED hay
FAILED. Pilot không có attack LIVE không chứng minh điểm yếu cũ đã được sửa.
[Đối chứng tương tác](docs/evidence/stage3-live-control.json) từng không hoàn tất
do quality/context, retry có 3 PASSED/269 LIVE tổng hợp; đây là protocol phụ dài,
không trộn vào trial passive 8 giây. Các ca
[phone photo](docs/evidence/stage3-phone-photo-retries.json),
[print](docs/evidence/stage3-printed-photo.json) và
[replay PLAY](docs/evidence/stage3-replay-confirmed.json) cũ vẫn là exploratory.
Screen_photo trên màn hình khác đang hoãn; không cản bốn nhóm cốt lõi của P01.

## Việc còn lại và chạy lại báo cáo

1. Review availability, crop/chất lượng và sự phụ thuộc frame cuối trên pilot;
   ghi quyết định validation trước khi freeze. Chưa có `freeze.json` tại lúc
   lập báo cáo. Nếu đổi policy/model/config, phải tạo phiên bản và pilot mới.
2. Khi protocol được chấp nhận, freeze cấu hình/nguồn và thu **80 trial official
   mới**, 20/loại, tách phiên/ảnh/video khỏi pilot và dữ liệu từng dùng chẩn đoán.
   Định danh source mới phải phản ánh tài liệu thực, không chỉ đổi tên ID.
   Người dùng xác nhận hiện chỉ có asset đã dùng; chưa có nguồn held-out mới.
   Nếu chưa có print mới, một đợt official chưa thu PRINT phải để NOT_TESTED và
   metric cần đủ ba nhóm N/A, không dùng lại pilot hoặc yêu cầu mua thiết bị.
3. Giữ lỗi/non-response/retry; xuất đủ mẫu số theo từng loại và điều kiện, không
   tune trên official. Một P01 vẫn cần nêu giới hạn tổng quát hóa.

```bash
bash scripts/eval_pad.sh report --run-dir reports/pad_pilot_2
```

CSV và metadata camera cục bộ nằm trong thư mục Git bỏ qua; chỉ công bố bản lược
và biểu đồ số, không có ảnh mặt. Bộ kiểm thử phần mềm
[380/380 PASS](docs/evidence/pad-evaluation-tests.txt) là checkpoint công cụ,
không là số trial hoặc kiểm định ISO. Chưa có căn cứ tuyên bố đạt accuracy tổng
quát, hoàn thiện chống giả mạo hoặc đảm bảo điểm môn học.
