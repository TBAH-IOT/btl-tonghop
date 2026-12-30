# Tiến độ và cổng nghiệm thu

**Hồ sơ thuyết trình PAD:** đã có [tám slide và lời dẫn](pad-submission-20261210.md),
kiểm tra năm test builder và render tám trang bằng LibreOffice. Chỉ chuẩn bị hồ
sơ từ bằng chứng có sẵn, không có thêm trial/huấn luyện hoặc kết quả phần cứng.

**Đợt PAD 10/12/2026:** đã đo đủ 80 lượt P01; bảng phân loại sau lọc có 19 LIVE,
55 SPOOF, sáu UNKNOWN lưu riêng; còn giới hạn một người và một lượt chưa xác
minh điều kiện. [Báo cáo](pad-solo-test-20261210.md),
[hồ sơ bàn giao và kịch bản demo](pad-handoff-20261210.md).
Đã đóng gói tài liệu và [diễn tập bốn lượt webcam riêng](pad-demo-20261210.md):
một LIVE, ba SPOOF, 17,31 FPS. Đã [quay riêng bốn clip demo](pad-recorded-demo-20261210.md),
ghép MP4 66 giây, có phụ đề, lưu cục bộ theo đồng ý người thử. Chưa train hoặc thay
model/ngưỡng, chưa đo challenge/quyền/phần cứng trong run này. Các mốc `0/80`
và thiếu nguồn nhóm trong các snapshot cũ dưới đây giữ ý nghĩa lịch sử.

Đợt 09/12/2026: [báo cáo giai đoạn và 620/620 regression](team-delivery-report.md).
Đã chuẩn bị [bộ thu từ xa](remote-data-collection.md), importer/registry4,
temporal realtime candidate, protocol50, ownership/mock và nguồn RTSP/latest.
Còn thiếu dữ liệu ba người, validation camera mới và tích hợp phần nhóm/phần
cứng. Các mốc/số liệu ngày04/11 bên dưới giữ như snapshot lịch sử.

Cập nhật ngày **04/11/2026**, múi giờ Asia/Bangkok. Tài liệu này ghi tình trạng triển khai, không phải báo cáo đã đạt các mốc 8/9/10 điểm.

## Trạng thái hiện tại

PAD Score & Crop Audit đã xuất đồ thị đủ 143 frame, đánh dấu 21/71/139 và
phân tích 22 feature/sai phân. Chưa đủ bằng chứng sửa crop hoặc ngưỡng. Input
capture đúng tensor chỉ bật theo consent mỗi lượt, có xóa cục bộ; kế hoạch
60/80/100 cm version riêng có 36 lượt, chưa thu lượt mới. Giữ model, YAML,
policy và CSV gốc; không dùng audit làm accuracy official.
[Báo cáo và 580/580 regression](pad-score-crop-audit-report.md),
[lệnh Ubuntu](pad_score_crop_audit.md). Các số test bên dưới là checkpoint lịch sử.

Đã chẩn đoán trial143 frame `T01_P01_001` của run051328:143 score hợp lệ,
40 LIVE/27 SPOOF/76 gray; firstveto21 đơn lẻ, negative_latch không bật,
stable counters bị xóa khi conflict. Negative muộn đủ250 ms; probe confirmation
cho37 prefix LIVE trước đó nên bị loại khỏi triển khai. Guarded giữ UNKNOWN,
chưa giảm BPNRR. Đã đối chiếu pilot22 và exploratory104 raw LIVE riêng;
**516/516 test PASS**, không thay model/gate hoặc kết quả gốc. Xem
[báo cáo chẩn đoán và regression](pad-veto-report.md). Checkpoint phân tích
`fece88f`, offline ablation `ef8c113`. Run143 giữ như lịch sử; đổi code cần
validation run mới nếu thu tiếp, không cập nhật fingerprint cũ.

Yêu cầu mới: tối ưu Adaptive Quality + Temporal Decision. Đã lưu checkpoint
baseline `73b64cc` (380 test), adapter quality `4729ed6` (22 test chuyên biệt),
Temporal/ablation `d202a5d` (40 test chuyên biệt). Model, preprocessing và
`config/liveness.yaml` không đổi. [Báo cáo từng bước](pad_optimization.md):
offline22 non-response10→9, APNRR43.75%→37.5%, **BPNRR50% không đổi**;
genuine denial33.33%→50%, attack acceptance0/16 chỉ trên pilot đã xem. Quality
retry tắt trong các candidate Temporal; chưa có pixel lỗi để chứng minh cải
thiện detection/quality. Các candidate được chọn tường minh khi tạo validation
run mới, không cập nhật fingerprint/CSV pilot cũ. Default ứng dụng giữ nguyên
trong lúc validation chưa đủ; official vẫn0/80. Regression tích hợp hiện tại
và hướng dẫn chạy nằm trong [báo cáo giai đoạn 3](pad-optimization-stage3.md):
**488/488 test PASS**, chưa thêm trial PAD thực.

**Phạm vi được người dùng xác nhận: chỉ phần Face Anti-Spoofing.** Ưu tiên
passive PAD, challenge ngẫu nhiên, kết quả LIVE/SPOOF/UNCERTAIN theo track và bằng
chứng thử nghiệm; xem [tài liệu bàn giao](face_anti_spoofing.md). Các mốc quyền,
cử chỉ, SPI và động cơ trong lộ trình chung không là điều kiện nghiệm thu phần
việc cá nhân hiện tại.

Theo yêu cầu [TEST.md](../TEST.md), đã bổ sung bộ đánh giá passive PAD độc lập
danh tính: kế hoạch pilot 20/test 80, countdown, reset, sticky LIVE, giữ lỗi và
retry, CSV/metric/biểu đồ. **Pilot đã thử đủ 20 planned ID + 2 retry**, run
`pad_pilot_20261104T005607_7abe7672`, thư mục `reports/pad_pilot_2`.
[Báo cáo](../REPORT.md) và [tóm tắt đã lược dữ liệu](evidence/pad-pilot-summary.json):
12/22 binary, **10/22 non-response**; APCER/BPCER binary 0% có mẫu số nhỏ,
APNRR 7/16=43.75%, BPNRR 3/6=50%, bona fide chưa từng LIVE 2/6=33.33%.
Planned-only: 11/20 binary, 9 non-response. **Official 0/80, NOT_EVALUATED**;
chưa freeze hoặc thay model/ngưỡng. Ground truth theo khai báo người thử, không
có raw frame để kiểm chứng độc lập chuyển động/nội dung trình diện.

Việc tiếp theo: review quality/context và final-frame policy, không thu lại chỉ
để có kết quả đẹp. Retry người thật có 7 LIVE/52 SPOOF/91 UNKNOWN; T04_004 có 137
SPOOF nhưng kết thúc UNKNOWN, T04_005 có 161 LOW_QUALITY không PAD score. Người
dùng chỉ có asset đã dùng; test official cần phiên/ảnh/video held-out mới thật,
không đổi tên nguồn cũ. [Hướng dẫn](pad_evaluation.md) chỉ cần P01, không yêu cầu
auth/cử chỉ hoặc thêm người. Điểm yếu 104 passive LIVE exploratory vẫn mở.
Bộ kiểm thử ở checkpoint trước tối ưu đạt **380/380 PASS** (73 test đánh giá mới);
[log](evidence/pad-evaluation-tests.txt). Đây là checkpoint công cụ trước pilot;
webcam mới đã chạy 22 attempt, số test phần mềm không là mẫu số PAD. Timing
pilot: 3377 frame/167.651021 giây=20.143 FPS; PAD p95 3.245 ms (1917 score),
pipeline p95 29.423 ms (3377 frame).

**Đã lưu checkpoint Giai đoạn 3 `f3e5be3`; Giai đoạn 4 đã triển khai quyền tạm
theo track/epoch/member và đạt 307/307 test trong kho mã chung. Phần này thuộc
tích hợp; chưa có phiên manual bước 4 và không yêu cầu người dùng thực hiện trong
phạm vi Face Anti-Spoofing hiện tại.**

**Giai đoạn 2 được chấp nhận trong phạm vi hai người hiện có: một member và một
outsider. Checkpoint `e668c21` đã lưu; Giai đoạn 3 đã có hai phiên người thật:
phiên đầu không LIVE, phiên sau vượt PAD/challenge. Một ca phone_photo đã có PAD
score và trả SPOOF/UNCERTAIN; các retry trước còn giữ trong bằng chứng. Sáu phiên
replay trước capture không có LIVE tổng hợp, nhưng một phiên có 104 passive LIVE và challenge
chưa kết thúc. Ảnh in không kính đã có PAD score SPOOF/UNCERTAIN; ảnh màn hình
chưa thử. Phiên PLAY liên tục mới có 985 PAD SPOOF, 60 PNG offline đều SPOOF;
đối chứng người thật thử lại có ba PASSED/269 LIVE. Điểm yếu 104 passive LIVE cũ
vẫn mở; screen_photo trên màn hình khác hoãn theo thiết bị hiện có. Ca ba người và
outsider thứ hai vẫn hoãn, không coi là đã đạt.**

Ngày 03/11/2026 người dùng chỉ có hai người để thử và yêu cầu chuyển bước tiếp.
Bước 1 đã có 118 test đạt, log 60 giây, xác nhận ID ổn định với hai người và
checkpoint chạy lại được. Bước 2 đã có SFace, lệnh đăng ký, gallery private và
nhận diện theo từng track; toàn bộ 170 test đạt. Người dùng đã thu đủ 30 mẫu và
xác nhận video nhận member_001; phiên 60 giây đạt 17.579 FPS. Phép thử outsider
riêng 20 giây đạt 18.987 FPS, 256 quan sát GOOD có score dưới ngưỡng đều UNKNOWN,
0 member match; người dùng xác nhận UNKNOWN. Vẫn cần nhiều phiên độc lập và bổ
sung ca ba người/outsider thứ hai khi có người.

Bước 3 đã có MiniFASNetV2, challenge ngẫu nhiên theo track/epoch, TTL và audit;
toàn bộ 218 test đạt. Hai smoke webcam chạy không lỗi nhưng chưa hoàn tất challenge,
không thay thế kiểm thử người thật hoặc ảnh/video giả mạo. Sau đó, hai phiên người
thật đều hoàn thành: `20261103T133001-234291bd` không có LIVE; phiên
`20261103T133127-5b21dc40` có 157 frame LIVE từ 619 đến 775, sau đó EXPIRED theo TTL
10 giây. Ảnh người dùng gửi ở frame 716 hiển thị member và PAD_AND_CHALLENGE_PASSED,
vẫn LOCKED. Đây chưa phải kết quả chống giả mạo. Xem
[hai phiên live](evidence/stage3-live-trials.json) và [báo cáo bước 3](stage3_report.md).

Phiên phone_photo `20261103T133924-4f4a55f5` hoàn thành nhưng chưa đủ đánh giá:
1440 frame / 60.044586 giây, 23.982 FPS; 300 detections đều chất lượng UNCERTAIN,
1140 frame không phát hiện mặt, không có identity/PAD score hoặc member match,
LIVE/SPOOF. 578 bản ghi là quan sát track được giữ lại, **không phải 578 mặt phát
hiện**; có 21 track ID. Người dùng xác nhận ảnh là mặt mình nhưng nhỏ/chưa rõ.
Mọi sự kiện vẫn LOCKED/DENY; chưa chứng minh PAD đã phân biệt ảnh thật/giả.
Xem [phiên ảnh điện thoại đầu](evidence/stage3-phone-photo-initial.json).

Đã bổ sung năm retry: hai lần đầu chưa đủ chất lượng; retry có tiền tố
`20261103T134758` có 102 quan sát member nhưng PAD đều thiếu ngữ cảnh. Retry
`20261103T134823` FAILED sau 18.232 giây do đóng GUI/Qt, chưa có PAD score.
Phiên cuối `20261103T134929-ddcd4459` hoàn thành 534 frame / 20.01149 giây,
26.685 FPS, có 332 quan sát khớp member và chấm PAD: 330 SPOOF, 2 UNCERTAIN,
0 LIVE. Người dùng xác nhận SPOOF; phiên cuối không lỗi, camera đóng sạch,
mọi sự kiện DENY. Chỉ xác nhận ca ảnh điện thoại đã thử, không suy ra khả năng
chống giả mạo chung. Xem [các retry](evidence/stage3-phone-photo-retries.json).

Người dùng xác nhận replay hiển thị UNCERTAIN. Sáu phiên replay có 0 LIVE tổng
hợp, 0 lệnh, không lỗi, camera đóng sạch: bốn completed, hai stopped_by_user
(57.742 và 47.181 giây). Phiên `20261103T180830-e7ecced0` có 6 PAD score đều
SPOOF. Phiên `20261103T180952-9f7819f4` có 105 PAD score: 104 passive LIVE
(khoảng 0.9–0.99969), một UNCERTAIN (0.8965386). Challenge có 102 quan sát ACTIVE,
bắt đầu tại giây 52.894, ACTIVE 6.991 giây, qua CENTER rồi đang LEFT khi phiên
kết thúc; chưa PASSED hoặc FAILED. Đây là điểm yếu passive PAD với replay, chưa
chứng minh challenge đã từ chối một lần thử hoàn chỉnh. Bốn phiên còn lại không
có PAD score do chất lượng/danh tính; sáu phiên cùng ngày không là đánh giá độ
chính xác độc lập. Xem [các phiên replay](evidence/stage3-replay-trials.json).

Capture thực `20261103T184426-85939d17` hoàn thành 1494 frame / 90.016453 giây,
16.597 FPS, không lỗi, camera đóng sạch, toàn bộ 1502 sự kiện DENY. Có 1127
detections: 42 GOOD, 1085 UNCERTAIN đều LOW_CONFIDENCE (30 cũng BLUR, 20 cũng
SMALL_FACE). 42 identity score gồm 33 STABILIZING, 7 BELOW_THRESHOLD, 2 MATCHED.
Chỉ hai PAD score ở frame 112/113, đều SPOOF; không có passive LIVE, challenge
ACTIVE/PASSED hoặc LIVE tổng hợp. Hai frame cách nhau 110 ms nên chỉ một PNG
được lưu đúng giới hạn ít nhất 500 ms. Evaluator đã chạy trên PNG thực và trả
cùng SPOOF score 0.006103471941069777, không đổi cấu hình.

Người dùng xác nhận video đã tạm dừng/chỉ hiện ảnh và mặt thật xuất hiện trong
khi thử. Giữ `--case replay_video` là nhãn người vận hành, nhưng phân loại thủ
tục thực tế là màn hình tĩnh/tạm dừng có lẫn mặt thật; **không là replay liên tục/
F10 và không là dữ liệu live gốc**. PNG cục bộ cho thấy mặt trên điện thoại trông
sáng gắt (nhận xét định tính); một ảnh không thể chứng minh video chuyển động.
Có 25 frame hai detections tại khoảng 70.18–81.856 giây, không gán vai trò cho
từng track. Phiên này chưa tái hiện hoặc giải quyết ca 104 passive LIVE trước đó.
Xem [capture thực và offline](evidence/stage3-replay-private-capture.json).

Phiên `20261103T185213-05860e5c` hoàn thành 1462 frame / 90.046834 giây,
16.236 FPS, ID 1 ổn định, tối đa một mặt được phát hiện. Có 985 quan sát member/
PAD đều SPOOF (score 5.70256e-9–0.109066), 0 passive LIVE, challenge ACTIVE/PASSED
hoặc LIVE tổng hợp. Không lỗi, camera đóng sạch; cả 1529 sự kiện DENY. Đã lưu
60 PNG từ frame 18–712, khoảng 0.480–43.902 giây; evaluator MiniFASNetV2 thực
cho 60/60 SPOOF với cấu hình không đổi.

Người dùng xác nhận video PLAY liên tục và chỉ video trong khung. Ba PNG mẫu
0/30/59 đã được xem cục bộ, đều có mặt trên điện thoại; PNG 0 còn có một phần mặt
dưới người cầm ở rìa trên, không có detection mặt thứ hai. Ghi chú đầu phiên này
không gán vai trò cho mọi track hoặc ground truth cho toàn bộ ảnh. Kết quả chỉ
thuộc một video/một cấu hình, không phải 985 hay 60 phép thử độc lập; không giải
quyết ca 104 passive LIVE trước đó. Xem
[replay được xác nhận](evidence/stage3-replay-confirmed.json).

Hai đối chứng người thật cùng cấu hình: `20261103T190252-6b211773` hoàn thành
898 frame / 90.022519 giây, 9.975 FPS; 708 PAD score gồm 701 LIVE, 7 UNCERTAIN,
0 SPOOF nhưng không LIVE tổng hợp. 26 challenge không hoàn tất: 18 bị hủy do
context, 6 chất lượng, một PAD nghi ngờ và một còn dang dở; không có FAILED/timeout.
Lần tốt nhất đạt 6/7 rồi bị hủy khi confidence 0.899108946 thấp hơn ngưỡng 0.9;
không có bằng chứng người thử làm sai động tác. Capture 60 ảnh kết thúc trước
lần gần hoàn tất này, không chạy lại được toàn bộ timeline challenge từ ảnh.

Phiên thử lại `20261103T190646-2c11fb38` hoàn thành 900 frame / 90.101314 giây,
9.989 FPS, 852 member/PAD score đều passive LIVE, ba challenge PASSED và 269
quan sát LIVE tổng hợp. Cả hai phiên không lỗi, camera đóng sạch, mọi sự kiện
LOCKED/DENY/0 lệnh; giữ nguyên model/ngưỡng/timing/gallery. Xem
[đối chứng người thật](evidence/stage3-live-control.json). Các lần hoàn tất/ảnh
cùng phiên có tương quan, không là ước lượng độ chính xác độc lập.

Phiên printed_photo `20261103T182230-071a825b` hoàn thành 1014 frame /
60.040312 giây, 16.889 FPS; có 450 quan sát member và chấm PAD: 449 SPOOF
(score 9.172e-7–0.138922), một UNCERTAIN (0.418506), 0 passive LIVE,
0 challenge ACTIVE/PASSED và 0 LIVE tổng hợp. Người dùng xác nhận SPOOF; không
lỗi, camera đóng sạch, mọi sự kiện DENY. Ảnh in không kính là biến thể hợp lệ,
gallery 30 mẫu giữ nguyên. Có 11 frame với hai detections trong 3.767 giây đầu;
người dùng xác nhận mặt thật chỉ xuất hiện ngắn lúc chuẩn bị ảnh in, không tự
gán vai trò cụ thể cho các ID/detection từ bối cảnh này. Chỉ một SPOOF ở
frame hai detections, 448 SPOOF ở frame một detection. Xem
[phiên ảnh in](evidence/stage3-printed-photo.json).

Ngày 04/11 đã sửa lỗi Qt khi đóng cửa sổ bằng X, dựa trên lỗi thực tế ở một
retry trước. Đóng cửa sổ được xử lý là dừng bởi người dùng, cleanup không lặp
destroy cửa sổ đã mất; các lỗi GUI khác vẫn được báo. Toàn bộ **223 test đạt**,
gồm hồi quy user-stop, giải phóng camera và nhận dạng đúng lỗi Qt đã quan sát.
Chưa chạy lại thao tác X bằng tay sau sửa; log FAILED cũ vẫn được giữ nguyên.

Người dùng đã xác nhận thêm bằng quan sát video hai người: người còn lại UNKNOWN,
nhãn `member_001` chỉ đúng người dùng. Riêng phiên hai người này chưa chứng minh
embedding từ chối outsider vì track 2 không có score; phiên outsider riêng sau đó
đã bổ sung các quan sát có score và dưới ngưỡng.

Đã đọc AGENTS.md, đối chiếu `image.png` và lập [bản chép đề bài](de_bai_goc/de_bai.md), [kiến trúc](architecture.md), [kế hoạch kiểm thử](test_plan.md). Đã tạo khung mã, môi trường `.venv`, cấu hình, script chạy, bộ test và log lỗi mở camera. Xem [báo cáo thực tế](test_report.md).

Ban đầu các lần chạy của trợ lý không mở được camera. Người dùng đã chạy thành công từ terminal Ubuntu: baseline **30.062 FPS**, **640×480**, V4L2; đã hiển thị hình, đóng/mở lại camera. Phiên `20261103T003853-4a469802` hoàn thành **60.010386 giây, 1786 frame, 29.762 FPS**, không lỗi và camera đóng sạch. Đã có test, log, lỗi đã biết và checkpoint Giai đoạn 0; đủ điều kiện bắt đầu Giai đoạn 1.

Bảng dưới giữ lộ trình của hệ thống chung. Phần việc cá nhân đang tập trung ở
Face Anti-Spoofing; các bước từ quyền điều khiển trở đi thuộc đội tích hợp.

| Giai đoạn | Trạng thái | Điều kiện còn thiếu để đóng giai đoạn |
|---|---|---|
| 0 — Môi trường/webcam | Đã nghiệm thu | Không còn chặn bước 1; tiếp tục theo dõi lỗi GUI theo môi trường |
| 1 — Nhiều mặt/tracking | Chấp nhận phạm vi hai người theo yêu cầu người dùng | Hoãn ca ba người M02–M06; chưa có minh chứng mốc 10 điểm |
| 2 — Member/UNKNOWN | Chấp nhận phạm vi một member và một outsider; checkpoint e668c21 | Tiếp tục thử phiên độc lập, hiệu chỉnh ngưỡng và bổ sung outsider thứ hai khi có người |
| 3 — Liveness/PAD | Đối chứng thử lại có ba PASSED/269 LIVE; ảnh điện thoại/in và một replay có PAD SPOOF. Ca 104 passive LIVE cũ vẫn mở; mọi phiên LOCKED | Chốt checkpoint phạm vi hiện có; screen_photo màn hình khác hoãn vì chỉ có laptop/điện thoại; đánh giá nhiều phiên còn thiếu |
| 4 — Quyền theo track, ngoài phạm vi cá nhân | Mã có sẵn, 307/307 test toàn repo; mô phỏng metadata đã chạy | Nghiệm thu tích hợp riêng khi cần; không chặn bàn giao Face Anti-Spoofing |
| 5 — Cử chỉ/chủ thể | Chưa bắt đầu | Giai đoạn 4 đạt, bộ cử chỉ chính thức hoặc demo ghi nhãn rõ, test nhiều người/tay |
| 6 — Byte mô phỏng | Chưa bắt đầu | Giai đoạn 5 đạt, mapper và MockTransport; mapping chính thức để kiểm chứng byte |
| 7 — RTSP/Jetson/SPI | Chưa bắt đầu | Toàn bộ luồng laptop có bằng chứng, tài liệu giao thức và phần cứng thật |
| 8 — STM32/động cơ | Chưa bắt đầu | Giai đoạn 7 đạt, yêu cầu nhúng và kiểm thử động cơ thật |

## Đầu vào cần bổ sung

Các đầu vào giao thức/phần cứng dưới đây dành cho hệ thống chung, không chặn
đánh giá và bàn giao module Face Anti-Spoofing hiện tại.

- Bộ cử chỉ và chức năng động cơ do giảng viên quy định.
- Chuỗi byte chính xác, độ dài/thứ tự byte, gói STOP và timeout.
- Pin SPI, mode/clock/CS, sơ đồ đấu nối và yêu cầu PWM.
- Model Jetson, JetPack và camera IP trước khi chuyển phần cứng.
- Phiên chạy webcam thật cùng kết quả các ca W01–W05 trong kế hoạch test.

Giao thức chưa được cung cấp phải giữ `NOT_CONFIGURED`. Không có byte hoặc pin tự suy đoán. Chưa có model, dữ liệu đăng ký, kết quả AI, số liệu PAD hay minh chứng SPI trong Giai đoạn 0.

## Nhật ký kiểm chứng

Baseline và lệnh tái lập nằm trong [test_report.md](test_report.md); kết quả AI ở [stage1_report.md](stage1_report.md). Log tách p50/p95 đọc và xử lý; chưa đo độ trễ sensor tới lệnh.

| Phép kiểm tra | Trạng thái hiện tại | Bằng chứng |
|---|---|---|
| Kiểm tra môi trường | Đã xác nhận Python/dependencies và thông tin thiết bị | [Báo cáo](test_report.md) |
| Test tự động Giai đoạn 0 | 49/49 đạt; camera/GUI giả, không bật webcam | [Log test](evidence/stage0-tests.txt) |
| Test hồi quy Giai đoạn 0 + 1 | 98/98 đạt, gồm model CPU thật trên fixture ghép; không phải nghiệm thu nhiều người thật | [Log bước 1](evidence/stage1-tests.txt) |
| Test sau sửa tracking | 118/118 đạt; replay log cũ dùng 2 ID thay vì 8, 6 recovery | [Test](evidence/stage1-recovery-tests.txt), [replay](evidence/stage1-tracking-replay.json) |
| Chạy trực tiếp sau sửa, hai người | Completed, 1347 frame, 22.446 FPS; ID 1/2 ổn định, hai recovery của ID 2 không đổi ID; người dùng xác nhận bám đúng người | [Log](evidence/stage1-recovery-live-retest.json), [phân tích](evidence/stage1-recovery-live-analysis.json) |
| Test hồi quy Giai đoạn 0–2 | 170/170 đạt; SFace thật trên fixture, gallery tạm, enrollment và các đường từ chối; không thay thế nghiệm thu người thật | [Test bước 2](evidence/stage2-tests.txt), [báo cáo](stage2_report.md) |
| Webcam bước 2, chưa có gallery | Completed, 90 frame, 29.847 FPS; toàn bộ NOT_ENROLLED, LOCKED/DENY; chưa encode mỗi frame nên chưa đo recognition throughput | [Log gallery rỗng](evidence/stage2-webcam-empty-gallery.json) |
| Đăng ký member_001 thực tế | Đủ 30 template, 10 mỗi nhóm tư thế; phiên Ctrl+C trước đó không lưu | [Log đăng ký](evidence/stage2-enrollment.json) |
| Nhận diện webcam sau đăng ký | Completed, 1055 frame, 17.579 FPS; 699 quan sát member, người dùng xác nhận nhãn member_001. Track thứ hai chỉ UNKNOWN do chất lượng/tracking, chưa có score | [Log](evidence/stage2-webcam-60s.json), [phân tích](evidence/stage2-webcam-60s-analysis.json) |
| Webcam bước 1 headless | Đạt smoke 3 giây, 88 frame, 29.286 FPS; tối đa 1 mặt, ID 1 | [Log webcam](evidence/stage1-webcam-headless.json) |
| Webcam bước 1 preview | Đạt smoke 5 giây, 106 frame, 21.134 FPS; tối đa 1 mặt, ID 1 | [Log preview](evidence/stage1-webcam-preview.json) |
| Webcam bước 1 preview 60 giây | Completed, 1406 frame, 23.429 FPS; người dùng xác nhận 2 người và ID của 1 người đổi nhiều | [Log 60 giây](evidence/stage1-webcam-60s.json), [phân tích](evidence/stage1-webcam-60s-analysis.json) |
| Kiểm thử lỗi không mở được camera | Đã chạy: dừng có kiểm soát, LOCKED/DENY, FPS null | [Log các lần thử](evidence/stage0-camera-attempts.json) |
| Webcam thật và baseline | Đạt W03 từ terminal Ubuntu; 30.062 FPS, 640×480 | [Báo cáo baseline](evidence/stage0-webcam-baseline.json) |
| Preview và thoát/mở lại | Đạt: hiển thị hình, đóng/mở lại và phiên đủ 60 giây | [Log 60 giây](evidence/stage0-preview-60s.json) |
| Camera ID không tồn tại | ID 999: exit 1 có kiểm soát, DENY, 0 frame và 0 lệnh | Cùng log preview/negative |
| Từ chối outsider với mặt đủ rõ | Completed, 380 frame / 20.013345 giây, 18.987 FPS; 256 GOOD scored UNKNOWN/BELOW_THRESHOLD, score 0.1775–0.3017, 28 LOW_QUALITY; 0 member match. Người dùng xác nhận UNKNOWN, không lỗi, camera đóng sạch | [Log outsider](evidence/stage2-outsider-20s.json), [phân tích](evidence/stage2-outsider-20s-analysis.json) |
| Test hồi quy Giai đoạn 0–3 | 218/218 đạt, gồm model PAD thật và các ca hủy/chặn/cooldown; chưa chứng minh chống giả mạo thực tế | [Log test](evidence/stage3-tests.txt), [báo cáo](stage3_report.md) |
| Hồi quy sau sửa đóng cửa sổ Qt | 223/223 đạt; X-close trả dừng bình thường, cleanup idempotent; lỗi GUI ngoài trường hợp đã biết vẫn được báo | [Log test](evidence/stage3-window-close-tests.txt) |
| Webcam PAD/challenge smoke | Headless 3 giây và preview 5 giây completed, không lỗi; có suy luận PAD/challenge ACTIVE, chưa hoàn tất challenge | [Smoke webcam](evidence/stage3-webcam-smoke.json) |
| Người thật, hai phiên 60 giây | Phiên đầu: 981 frame / 60.063846 giây, 16.333 FPS, không LIVE. Phiên sau: 966 frame / 60.050867 giây, 16.086 FPS, 157 frame LIVE rồi EXPIRED. Cả hai không lỗi, camera đóng sạch, LOCKED/DENY, 0 lệnh | [Hai phiên live](evidence/stage3-live-trials.json) |
| Phone_photo lần đầu | 1440 frame, 23.982 FPS; 300 detections UNCERTAIN, 1140 frame không có mặt; 0 identity/PAD score, 0 member match/LIVE/SPOOF. Mặt trong ảnh nhỏ/chưa rõ nên chưa đủ đánh giá PAD; LOCKED/DENY | [Log phân tích ban đầu](evidence/stage3-phone-photo-initial.json) |
| Phone_photo thử lại | Bốn retry chưa đủ chất lượng/ngữ cảnh hoặc lỗi GUI; phiên cuối 534 frame, 26.685 FPS, 332 member/PAD scored: 330 SPOOF, 2 UNCERTAIN, 0 LIVE. Người dùng xác nhận SPOOF; phiên cuối không lỗi, đóng camera sạch, DENY | [Năm retry](evidence/stage3-phone-photo-retries.json) |
| Replay, sáu phiên | 0 LIVE tổng hợp, 0 lệnh; bốn completed, hai stopped_by_user, không lỗi và đóng camera sạch. Một phiên có 104 passive LIVE; challenge bắt đầu muộn, chỉ ACTIVE 6.991 giây rồi hết phiên, chưa PASSED/FAILED. Bốn phiên không có PAD score | [Replay trials](evidence/stage3-replay-trials.json) |
| Ảnh in không kính | Completed, 1014 frame / 60.040312 giây, 16.889 FPS; 450 member/PAD scored: 449 SPOOF, 1 UNCERTAIN, 0 passive LIVE/challenge ACTIVE/PASSED/LIVE tổng hợp. Người dùng xác nhận SPOOF, không lỗi, camera đóng sạch, DENY | [Phiên ảnh in](evidence/stage3-printed-photo.json) |
| Ảnh màn hình khác | Hoãn vì hiện chỉ có laptop và điện thoại; không coi đạt hoặc suy ra từ phone_photo/printed_photo | [Hướng dẫn](stage3.md) |
| Hồi quy có private capture/evaluator | Checkpoint trước có 259 test đạt, không skip; roundtrip dùng pixel fixture/thư mục tạm. Không chạy lại bộ test trong lần cập nhật tài liệu này | [Log capture tests](evidence/stage3-capture-tests.txt) |
| Capture thực và passive offline | 1494 frame, 16.597 FPS; hai PAD SPOOF cách nhau 110 ms, lưu một PNG đúng giới hạn, offline cho cùng score 0.006103471941069777. Người dùng xác nhận tạm dừng/lẫn mặt thật nên chưa là replay liên tục/F10; không lỗi, đóng sạch, DENY | [Capture thực](evidence/stage3-replay-private-capture.json) |
| Replay PLAY liên tục và offline | 1462 frame, 16.236 FPS; 985 member/PAD đều SPOOF, 0 LIVE tổng hợp. Lưu 60 PNG, offline 60/60 SPOOF cùng cấu hình; user xác nhận PLAY/khung chỉ video, PNG đầu có phần mặt dưới ở rìa. Không lỗi, đóng sạch, 1529 sự kiện DENY | [Replay đã xác nhận](evidence/stage3-replay-confirmed.json) |
| Đối chứng người thật cùng cấu hình | Phiên 898 frame: 701 passive LIVE nhưng mất chất lượng/context nên 0 LIVE tổng hợp. Retry 900 frame: 852 passive LIVE, ba PASSED/269 LIVE tổng hợp; cả hai không lỗi, đóng sạch, DENY | [Hai đối chứng](evidence/stage3-live-control.json) |
| Hồi quy hướng dẫn và báo cáo PAD | 265 test đạt; UI rõ giữ tư thế/chuyển bước, tách passive PAD và liveness tổng hợp/NOT_SCORED. Không thay model/ngưỡng/timing/policy | [Log guidance](evidence/stage3-guidance-tests.txt) |
| Test bước 4 | 307/307 PASS, không skip; gồm clock/camera/UI error cleanup và fail closed | [Log test](evidence/stage4-tests.txt), [báo cáo](stage4_report.md) |
| Mô phỏng policy trên sáu log bước 3 | Log genuine thành công: ba VERIFIED/266 ARMED/ba dừng logic. Năm log khác 0 ARMED, gồm replay có 104 passive LIVE nhưng challenge dang dở; 0 command | [Metadata simulation](evidence/stage4-policy-replay.json) |
| Manual webcam bước 4 | Chưa chạy; mô phỏng không chạy lại camera/model/challenge, không là nghiệm thu thực | [Hướng dẫn bước 4](stage4.md) |
| Cử chỉ, SPI, động cơ | Chưa triển khai/kiểm chứng; mọi command DENY, 0 lệnh | Không có bằng chứng thực nghiệm |

Đã xác nhận `VID20261104010614.mp4` trên Ubuntu là clip người thật gốc, không phải
webcam quay màn hình. Không gán nhãn SPOOF cho file gốc để đánh giá replay.
Phiên tạm dừng/lẫn mặt thật trước vẫn giữ làm lịch sử; sau đó đã có phiên PLAY
liên tục mới cùng capture/offline và hai đối chứng người thật như trên. Checkpoint
Giai đoạn 3 đã chốt `f3e5be3`, bộ test bước 4 đã đạt 307/307. Mô phỏng tái dựng
detections từ metadata track hiện tại (kiểm đủ số detection), dùng now bằng
timestamp nguồn nên không thêm latency suy luận; chưa chứng minh runtime webcam.
Lệnh tái lập phần Face Anti-Spoofing hiện tại: chỉ member trước webcam, làm các
prompt ngẫu nhiên và đối chiếu PAD với kết quả liveness tổng hợp:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/run.sh" liveness --case live --seconds 90
```

Chế độ liveness không lưu ảnh mặc định; chỉ thêm `--capture-private` khi chủ động
cần chẩn đoán ảnh riêng tư. Đọc passive_pad_observations, challenge_observations,
liveness_observations và lý do; LOCKED/DENY là phần điều khiển của demo. Ưu tiên
tiếp theo là đánh giá phiên độc lập và bàn giao API/kết quả cho đội tích hợp.
Điểm yếu replay còn mở; screen_photo màn hình khác hoãn theo thiết bị hiện có.
Không báo các ca ba người, hai outsiders, PAD hoặc thống kê
nhiều phiên đã đạt khi chưa thử.
