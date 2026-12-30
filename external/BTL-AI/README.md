# BTL AI — Face Anti-Spoofing

**Mã nguồn GitHub:** [Qoquetoi666666/BTL-AI](https://github.com/Qoquetoi666666/BTL-AI).
Repo gồm mã AI, web frontend/backend, công cụ, kiểm thử và ba checkpoint công
khai có giấy phép. [Danh mục nội dung và dữ liệu giữ riêng](docs/github-repository-contents.md).

**Đồng bộ chương trình nhóm 30/12/2026:** mã AI cũng có trực tiếp tại
[`external/BTL-AI` trong btl-tonghop](https://github.com/TBAH-IOT/btl-tonghop/tree/main/external/BTL-AI).
[Phạm vi đồng bộ và yêu cầu gallery cục bộ](docs/code-sync-20261230.md).

**13/12/2026 — Huấn tự động, không quay đầu:** chạy
`bash scripts/crowd_huan_auto.sh --seconds 90`. TRUE là khớp Huấn + passive PAD
LIVE ổn định, FALSE/SPOOF theo bằng chứng từng track; vẫn giữ PENDING/UNKNOWN.
Chế độ này chỉ hiển thị, quyền điều khiển luôn khóa. [716 kiểm thử, replay và
giới hạn phép đo](docs/crowd-huan-auto-20261213.md). Chế độ có challenge bên dưới
vẫn dùng TRUE theo nghĩa xác thực đầy đủ.

**Giao diện ba nhãn và bám ID:** TRUE xanh, FALSE/SPOOF đỏ; giữ kết quả
`DA GHI NHAN` riêng với trạng thái hiện tại `TAM KHOA`. UNKNOWN/PENDING vẫn
có trong log, không biến thành accepted LIVE. [738 regression, camera/crop/UI
ablation và lỗi đổi ID còn lại](docs/crowd-stability-20261213.md). Chưa nghiệm
thu ba mặt hoặc cam kết ID không đổi khi mặt nhỏ, khuất hoặc giao nhau.

**Cập nhật 12/12/2026 — gallery và nhiều khuôn mặt:** đã publish gallery cục bộ
ba thành viên được xác nhận, 40 template E/người. Chạy `bash scripts/crowd.sh --seconds 90`
để hiển thị TRUE/FALSE/SPOOF riêng từng track, giữ PENDING/UNKNOWN và challenge.
676 kiểm thử phần mềm PASS sau sửa deadline challenge. Đã quan sát TRUE với
người thật và SPOOF với ảnh điện thoại riêng; chưa nghiệm thu ca hai mặt cùng
lúc, đám đông thật hoặc đo false accept outsider.
[Cách chạy, ý nghĩa nhãn và kịch bản thử](docs/crowd-gallery-20261212.md).

Candidate riêng: `bash scripts/crowd_candidate.sh --seconds 60` cho phép thử
tách track SPOOF tin cậy khỏi trùng danh tính; không đổi model/ngưỡng hoặc
chế độ mặc định. [693 regression và ablation](docs/crowd-labels-isolation-20261212.md).
Đã [đo một phiên camera: TRUE mặt thật và SPOOF ảnh đồng thời](docs/crowd-isolation-camera-20261212.md)
ở 148/654 frame, 10,897 FPS; FALSE outsider và đám đông thật chưa được đo.

**Hồ sơ trình bày phần PAD:** đã tạo tám slide PowerPoint/PDF, lời dẫn và câu
hỏi bảo vệ, kèm video cục bộ 66 giây. [Danh sách file và cách dùng](docs/pad-submission-20261210.md).
Năm test builder PASS; PPTX đã mở bằng LibreOffice và kiểm tra đủ tám trang.
Không có phép đo, train hoặc thay ngưỡng mới trong bước làm slide.

**Cập nhật 10/12/2026:** đã đo đủ 80 lượt PAD với một người P01. Bảng phân loại
sau lọc có 74 lượt (19 LIVE, 55 SPOOF); sáu UNKNOWN có danh sách riêng, log gốc
giữ nguyên. APNRR toàn bộ 8,33%, BPNRR 5%, FPS 19,10; chưa quan sát giả mạo
được classifier chấp nhận LIVE trong 60 lượt mang nhãn SPOOF. Một lượt có điều
kiện chưa xác minh; không suy ra accuracy chung hoặc bảo đảm điểm số.
[Báo cáo và mẫu số](docs/pad-solo-test-20261210.md) ·
[Bộ bàn giao và kịch bản demo](docs/pad-handoff-20261210.md).
Đã [diễn tập riêng bốn lượt webcam](docs/pad-demo-20261210.md): người thật LIVE,
ba kiểu giả mạo SPOOF; 17,31 FPS. Tái dùng nguồn cũ, không cộng vào test 80 lượt;
phiên đầu chỉ lưu log. Sau đó đã [quay riêng bốn clip và ghép video 66 giây](docs/pad-recorded-demo-20261210.md),
lưu cục bộ theo đồng ý người thử; một LIVE, ba SPOOF, có phụ đề tiếng Việt.
Không train hoặc đổi checkpoint/ngưỡng. Các số `0/80`, thiếu nguồn nhóm và
kết quả pilot trong các đoạn ngày trước bên dưới là snapshot lịch sử, không
phải tình trạng của run test mới.

**Thu ảnh/video trực tiếp trên web:** [Mở phòng thu cho bốn thành viên](https://face-collection-huan-20261209.genialseahorse2.chatgpt.site).
Kiểm tra chất lượng tại thiết bị, gửi có đồng ý vào kho riêng và đồng bộ về dự án.
[Link riêng từng người, cách dùng và kiểm thử](docs/collection-cloud.md).

**Cập nhật 09/12/2026:** có bộ thu dữ liệu từ xa cho bốn thành viên,
registry/import file có review, candidate temporal realtime theo track,
protocol50 và adapter tích hợp. [Hướng dẫn thu dữ liệu](docs/remote-data-collection.md),
[báo cáo triển khai và 620 regression](docs/team-delivery-report.md).
Hiện chỉ có dữ liệu Huấn theo xác nhận người dùng; còn chờ ba người gửi source.
Các snapshot PAD bên dưới là lịch sử; chưa tạo gallery4 hoặc chạy trial camera
mới trong đợt sửa này. Không sửa fingerprint/manifest run cũ để tiếp tục thu.

**PAD Score & Crop Audit:** đã xuất đồ thị 143 score, đánh dấu frame 21/71/139
và kiểm tra tương quan bbox/crop/blur. Tương quan level không đủ chứng minh
nguyên nhân; giữ nguyên model, cấu hình và policy từ chối. Có input capture
80×80 theo consent riêng từng lượt, chức năng xóa và kế hoạch khoảng cách
60/80/100 cm version riêng (36 lượt, chưa thu).
[Báo cáo và 580/580 regression](docs/pad-score-crop-audit-report.md),
[lệnh Ubuntu](docs/pad_score_crop_audit.md). Mặc định không lưu ảnh; audit không
được dùng công bố accuracy chính thức.

Đã phân tích đủ143 frame của ca LIVE→UNKNOWN và thử confirmation offline:
veto bắt đầu từ một frame nhưng cuối lượt có negative ổn định. Phương án tạo
LIVE khi nghi ngờ chưa giải quyết bị loại, giữ nguyên policy vận hành/model.
Xem [báo cáo nguyên nhân, ablation và516/516 regression](docs/pad-veto-report.md).

**Adaptive Quality + Temporal Decision đã có bản validation riêng.** Giữ nguyên
MiniFASNetV2, preprocessing và ngưỡng; chưa đổi default ứng dụng. Ablation offline
22 lượt giảm một attack non-response, BPNRR chưa giảm. Xem
[báo cáo từng giai đoạn, regression và lệnh chạy](docs/pad_optimization.md),
[bảng so sánh](docs/evidence/pad-optimization-ablation.md).

**Phạm vi phần việc hiện tại của người thực hiện: Face Anti-Spoofing.** Bàn giao
passive PAD, thử thách ngẫu nhiên và kết quả theo từng khuôn mặt/track:
`LIVE / SPOOF / UNCERTAIN`, score, lý do và thời hạn bằng chứng. Xem
[phạm vi, API và bằng chứng bàn giao](docs/face_anti_spoofing.md).
Phần cấp quyền điều khiển, cử chỉ và phần cứng thuộc khối tích hợp của hệ thống
chung; không phải tiêu chí nghiệm thu phần việc hiện tại.

**Đánh giá theo [TEST.md](TEST.md):** xem [báo cáo hiện trạng](REPORT.md) và
[hướng dẫn bộ đánh giá](docs/pad_evaluation.md). Bộ đánh giá mới chỉ đo passive
PAD của P01, không phụ thuộc đăng ký `member_001`. Có countdown, 20 lượt pilot,
80 lượt test riêng, CSV và metric theo từng loại tấn công. **Pilot đã thử đủ 20
planned ID và giữ 2 retry; 10/22 attempt non-response. Official vẫn chưa đo:
0/80.** APCER/BPCER pilot 0% chỉ trên các quyết định binary ít mẫu; APNRR 43.75%,
BPNRR 50%, không suy ra accuracy chung 100%. Xem
[tóm tắt pilot](docs/evidence/pad-pilot-summary.json). Replay cũ từng có 104 passive
LIVE; pilot này chưa giải quyết điểm yếu đó. Không đổi model hoặc ngưỡng.

Đọc lại kết quả pilot hiện có, không mở camera:

```bash
bash scripts/eval_pad.sh report --run-dir reports/pad_pilot_2
```

Tiếp theo validation các candidate riêng với bbox/epoch, quality subreasons và
clock quyết định; không freeze trước khi review. Người dùng hiện chỉ có các nguồn print/photo/video đã dùng; official
cần phiên/asset held-out thật, không đổi tên nguồn cũ. Xem hướng dẫn để giữ lượt
lỗi và lập test sau validation. Dữ liệu số nằm trong `reports/` bị Git bỏ qua;
không lưu ảnh/video. Biểu đồ cần `requirements-evaluation.txt` (đã cài trong
`.venv` hiện tại); thiếu thư viện vẫn xuất metric và báo cáo.

Triển khai tuần tự theo [AGENTS.md](AGENTS.md) và [ảnh đề bài](docs/de_bai_goc/image.png).
**Bước 0 đã nghiệm thu; bước 1 được chấp nhận trong phạm vi hai người theo yêu cầu
của người dùng. Bước 2 được chấp nhận trong phạm vi hiện có: đã đăng ký 30 mẫu,
nhận ra `member_001` và từ chối một outsider có mặt đủ rõ. Bước 3 đã thử người thật:
phiên đầu chưa đạt LIVE, phiên sau vượt PAD/challenge. Một ca ảnh điện thoại đã
có PAD score và trả SPOOF/UNCERTAIN. Sáu phiên replay trước capture chưa có LIVE tổng hợp,
nhưng một phiên có 104 passive LIVE. Phiên PLAY liên tục mới có 985 PAD SPOOF và
60 PNG đánh giá offline đều SPOOF; kết quả một video chưa giải quyết điểm yếu
replay trước đó. Đối chứng người thật 90 giây đã thử lại và có 3 challenge PASSED,
269 quan sát LIVE; ảnh màn hình khác được hoãn theo thiết bị hiện có.**
Kịch bản ba người và outsider thứ hai được
để lại cho lần thử sau; chưa coi là đã đạt đầy đủ yêu cầu nhiều người của đề bài.

Giai đoạn 3 đã lưu checkpoint `f3e5be3`. Trong kho mã chung, bước 4 đã có quyền tạm theo từng
track/epoch/member và **307/307 test đạt**; sẵn sàng kiểm thử webcam, chưa nghiệm thu
manual. Xem [báo cáo bước 4](docs/stage4_report.md) và
[log test](docs/evidence/stage4-tests.txt).
Chế độ `liveness` bước 3 vẫn vàng/cam, LOCKED khi LIVE; chế độ `auth` bước 4 có
thể chuyển VERIFIED/ARMED theo policy. Mọi command vẫn DENY, 0 lệnh; chưa có cử
chỉ/SPI và giao thức giữ `NOT_CONFIGURED`.

Hướng dẫn phần việc hiện tại: [Face Anti-Spoofing](docs/face_anti_spoofing.md).
Tài liệu tích hợp quyền tạm có sẵn ở [bước 4](docs/stage4.md). Bằng chứng đã chốt:
[bước 3](docs/stage3.md), [báo cáo bước 3](docs/stage3_report.md).
Đăng ký và nhận diện đã chạy: [hướng dẫn bước 2](docs/stage2.md),
[báo cáo bước 2](docs/stage2_report.md).
Các phép thử webcam/tracking đã chạy nằm trong [báo cáo bước 1](docs/stage1_report.md)
và [báo cáo webcam](docs/test_report.md); xem [tiến độ](docs/progress.md) để biết
phần đã kiểm chứng và phần còn chờ.

Hai phiên người thật đều chạy hết 60 giây, không lỗi và đóng camera sạch. Phiên
`20261103T133001-234291bd` không có LIVE; phiên `20261103T133127-5b21dc40` có 157
frame LIVE rồi EXPIRED theo TTL 10 giây. Ảnh người dùng gửi ở frame 716 hiển thị
`member_001`, `PAD_AND_CHALLENGE_PASSED`, `Liveness LIVE` và vẫn LOCKED. Đây là
bằng chứng một lần vượt luồng người thật, chưa chứng minh chống ảnh/video;
xem [hai phiên live](docs/evidence/stage3-live-trials.json).

Phiên phone_photo `20261103T133924-4f4a55f5` có `1440` frame / `60.044586` giây,
`23.982` FPS: 300 detections đều kém chất lượng, 1140 frame không phát hiện mặt;
không có identity hoặc PAD score. Người dùng xác nhận ảnh của mình nhưng mặt nhỏ/
chưa rõ. Không có LIVE **chưa chứng minh PAD đã chặn ảnh giả**; xem
[phiên ảnh điện thoại đầu](docs/evidence/stage3-phone-photo-initial.json).

Sau các retry chưa đủ chất lượng/ngữ cảnh và một phiên lỗi GUI, phiên
`20261103T134929-ddcd4459` hoàn thành `534` frame / `20.01149` giây, `26.685` FPS.
Có `332` quan sát khớp member và được chấm PAD: `330` SPOOF, `2` UNCERTAIN,
`0` LIVE; người dùng xác nhận SPOOF. Phiên này không lỗi, camera đóng sạch và vẫn
DENY. Đây là bằng chứng cho ca ảnh điện thoại đã thử, không phải hiệu quả chống
giả mạo tổng quát; xem [các lần thử lại](docs/evidence/stage3-phone-photo-retries.json).

Người dùng báo replay hiển thị UNCERTAIN. Sáu phiên replay đều 0 LIVE tổng hợp,
0 lệnh, không lỗi và đóng camera sạch; bốn phiên completed, hai phiên dừng bởi
người dùng. Phiên `20261103T180830-e7ecced0` có 6 PAD score đều SPOOF; phiên
`20261103T180952-9f7819f4` có 104 passive LIVE và một PAD UNCERTAIN. Ở phiên sau,
challenge chỉ bắt đầu tại giây 52.894, ACTIVE 6.991 giây và kết thúc phiên khi
đang bước LEFT, chưa PASSED/FAILED. **Passive PAD đã chấp nhận replay; chưa chứng
minh challenge đã từ chối một lần thử đầy đủ.** Bốn phiên còn lại không có PAD
score do chất lượng/danh tính. Xem [các phiên replay](docs/evidence/stage3-replay-trials.json);
các phiên cùng ngày này không thiết lập độ chính xác độc lập hoặc độ bền PAD.

Đã có capture thực `20261103T184426-85939d17`: `1494` frame / `90.016453` giây,
`16.597` FPS, không lỗi, camera đóng sạch, mọi sự kiện DENY. Chỉ hai frame được
chấm PAD, đều SPOOF; lưu một PNG đúng giới hạn 500 ms và evaluator cho cùng score
`0.006103471941069777` trên ảnh đó. Người dùng xác nhận video đã tạm dừng/chỉ hiện
ảnh và mặt thật lọt vào trong khi thử. Nhãn log vẫn `replay_video`, nhưng thủ tục
này **không phải replay liên tục/F10 hoặc dữ liệu live gốc**. Một PNG không cho
thấy chuyển động; không coi đây là tái hiện ca 104 passive LIVE hoặc đã khắc phục
điểm yếu đó. Xem [capture thực](docs/evidence/stage3-replay-private-capture.json).

Phiên mới `20261103T185213-05860e5c` hoàn thành `1462` frame / `90.046834` giây,
`16.236` FPS; `985` quan sát member/PAD đều SPOOF, không có passive LIVE,
challenge ACTIVE/PASSED hoặc LIVE tổng hợp. Không lỗi, camera đóng sạch, 1529 sự
kiện DENY. Người dùng xác nhận video PLAY liên tục và chỉ video trong khung.
Đã lưu 60 PNG, evaluator giữ nguyên cấu hình cho **60/60 SPOOF**. Kiểm tra mẫu
PNG đầu có một phần mặt dưới người cầm ở rìa trên, không có mặt thứ hai được
detector trả về; không tự gán vai trò cho mọi track/ảnh. Đây là kết quả một
video/cấu hình, không phải 985 hoặc 60 lượt thử độc lập; xem
[replay đã xác nhận](docs/evidence/stage3-replay-confirmed.json).

Hai đối chứng người thật cùng cấu hình đã chạy. Phiên `20261103T190252-6b211773`
có 898 frame, 9.975 FPS: passive PAD 701 LIVE/7 UNCERTAIN/0 SPOOF nhưng challenge
liên tục mất điều kiện chất lượng/ngữ cảnh, không LIVE tổng hợp. Phiên thử lại
`20261103T190646-2c11fb38` có 900 frame, 9.989 FPS: 852 passive LIVE, ba challenge
PASSED và 269 quan sát LIVE tổng hợp; không lỗi, camera đóng sạch, vẫn DENY.
Không thay model, ngưỡng, thời gian hoặc gallery để đạt kết quả. Xem
[hai đối chứng](docs/evidence/stage3-live-control.json); số frame/lần hoàn tất
trong một phiên không thay thế thống kê độc lập.

Ảnh in của chính member không kính đã được thử, giữ nguyên gallery. Phiên
`20261103T182230-071a825b` hoàn thành `1014` frame / `60.040312` giây, `16.889` FPS;
`450` quan sát khớp member và được chấm PAD: `449` SPOOF, `1` UNCERTAIN, không có
passive LIVE, challenge ACTIVE/PASSED hoặc LIVE tổng hợp. Người dùng xác nhận
SPOOF; phiên không lỗi, camera đóng sạch và vẫn DENY. Xem
[ảnh in](docs/evidence/stage3-printed-photo.json). Kết quả này không giải quyết
điểm yếu passive PAD với replay hoặc thay thế ca screen_photo còn thiếu.
Người dùng xác nhận mặt thật xuất hiện ngắn khi chuẩn bị ảnh in; không gán vai
trò cụ thể cho từng detection/track chỉ từ bối cảnh này.

Phiên nhận diện `20261103T124557-53e64c0a` đọc `1055` frame trong `60.01475` giây,
đạt `17.579` FPS và không ghi nhận lỗi. Có `699` quan sát khớp thành viên; đây là
đầu ra theo frame, chưa phải số lần thử độc lập hoặc tỷ lệ chính xác.
[Log enrollment](docs/evidence/stage2-enrollment.json),
[kết quả phiên chạy](docs/evidence/stage2-webcam-60s.json) và
[phân tích theo track](docs/evidence/stage2-webcam-60s-analysis.json) ghi chi tiết.
Riêng track 2 trong phiên này không có cosine score: UNKNOWN do chất lượng/
tracking, nên bản thân phiên đó không chứng minh embedding từ chối outsider.

Phép thử riêng outsider `20261103T131103-c4049eb9` đã bổ sung bằng chứng:
`380` frame / `20.013345` giây, `18.987` FPS; `256` quan sát GOOD có score
`0.1775–0.3017`, đều UNKNOWN/BELOW_THRESHOLD, không có member match. Người dùng
xác nhận UNKNOWN; phiên không lỗi, camera đóng sạch. Xem
[log outsider](docs/evidence/stage2-outsider-20s.json) và
[phân tích](docs/evidence/stage2-outsider-20s-analysis.json). Đây là kết quả của một
người trong phiên này, chưa phải FAR/FRR trên nhiều người/phiên độc lập.

## Cài đặt

Đã kiểm thử bằng Python **3.12.15**, OpenCV 4.13.0.92, NumPy 2.4.2,
PyYAML 6.0.3 trên Ubuntu 26.04 LTS x86_64, CPU. Hồi quy mới nhất sau sửa đóng cửa
sổ Qt đạt **223/223 test**, lưu tại
[stage3-window-close-tests.txt](docs/evidence/stage3-window-close-tests.txt).
Đóng bằng X được xử lý như dừng bởi người dùng; các lỗi GUI khác vẫn được báo.
Python hệ thống ban đầu là 3.14.4;
chưa dùng Python đó để xác nhận toàn bộ chương trình. Phụ thuộc được khóa trong
`requirements-laptop.txt`; kiểm thử dùng `unittest` có sẵn trong Python.

Nếu máy có `uv`, chạy tại thư mục dự án:

```bash
UV_CACHE_DIR=/tmp/btl-ai-uv-cache uv venv --python python3 --no-python-downloads .venv
UV_CACHE_DIR=/tmp/btl-ai-uv-cache uv pip install --python .venv/bin/python --only-binary :all: -r requirements-laptop.txt
```

Trong workspace hiện tại, `.venv` và các thư viện **đã được cài**; có thể chạy
ngay các lệnh bên dưới. Không cần tạo lại môi trường.

Nếu không dùng `uv`, tạo môi trường bằng Python 3.11 trở lên (ưu tiên 3.12 để
khớp lần đã kiểm thử), rồi cài bằng pip:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --only-binary :all: -r requirements-laptop.txt
```

Chỉ cài `opencv-python` trong môi trường này. Không cài chồng
`opencv-python-headless` vì preview cần GUI; hướng dẫn chính thức giải thích
[cách chọn gói OpenCV](https://pypi.org/project/opencv-python/).

## Chạy từng bước

**Face Anti-Spoofing dùng chế độ `liveness`.** Để tái lập demo người thật, dùng
lại template hiện có và làm theo prompt ngẫu nhiên:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/run.sh" liveness --case live --seconds 90
```

Đọc riêng `passive_pad_observations`, `challenge_observations` và kết quả
`liveness_observations`. LIVE tổng hợp yêu cầu cả PAD và challenge hợp lệ;
`LOCKED/DENY` trong demo là trạng thái của phần điều khiển, không phải nhãn PAD.
Lần chạy bình thường không lưu ảnh; `--capture-private` chỉ bật khi chủ động cần
ảnh chẩn đoán cục bộ. Việc tiếp theo trong phạm vi này là đánh giá thêm phiên độc
lập và hoàn thiện bàn giao đầu vào/đầu ra, báo cáo bằng chứng, các lỗi đã biết.
Ca screen_photo màn hình khác được hoãn theo thiết bị hiện có.

Tham khảo cho đội tích hợp: mô phỏng policy trên sáu log bước 3 có ba VERIFIED/266 ARMED/ba yêu cầu dừng logic
ở log người thật thành công; năm log còn lại không ARMED. Đây chỉ là
[kiểm tra logic từ metadata](docs/evidence/stage4-policy-replay.json): không chạy
lại camera/model/challenge, dùng thời gian giả lập không thêm độ trễ suy luận,
chưa thay thế test webcam hoặc đo độ chính xác.

**Lệnh đối chứng người thật để tái lập:** đưa điện thoại
ra khỏi hình, chỉ `member_001` đứng trước webcam và làm các prompt ngẫu nhiên.
Giữ nguyên 30 template/model/ngưỡng, chạy:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/run.sh" liveness --case live --seconds 90 --capture-private
```

Liveness LIVE vẫn vàng/cam, LOCKED/DENY ở bước 3; đây chưa là quyền điều khiển.

**Lệnh replay để tái lập phiên đã chạy:**
Người dùng xác nhận `VID20261104010614.mp4` trên Ubuntu là clip người thật gốc,
không phải webcam quay màn hình; không gán SPOOF trực tiếp cho file gốc. Bật PLAY
trên điện thoại và lặp clip nếu ngắn, không để dừng ở ảnh. Giảm độ sáng màn hình
một chút, tránh phản chiếu, giữ điện thoại yên giữa khung. Mặt thật hoàn toàn
ngoài hình **trong suốt phiên**, chỉ màn hình trước webcam:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/run.sh" liveness --case replay_video --seconds 90 --capture-private
```

Capture/evaluator đã chạy trên dữ liệu webcam thực, mới nhất có 60 PNG riêng tư.
`--capture-private` mặc
định tắt, chỉ dùng với liveness và nhãn case rõ ràng. Khi bật, lưu tối đa 60
PNG nguyên khung cách nhau ít nhất 500 ms, chỉ frame có PAD score bất kể LIVE/
SPOOF/UNCERTAIN, kèm index trạng thái/thời gian tại `logs/private/SESSION-frames`.
Dữ liệu riêng tư, bị Git bỏ qua, chỉ giữ cục bộ và không upload; phiên không bật
capture không tự lưu ảnh. Giữ nguyên 30 template/model/ngưỡng.

Checkpoint Giai đoạn 3: **265 test đạt**;
[log hướng dẫn và báo cáo PAD](docs/evidence/stage3-guidance-tests.txt).
Mốc capture trước đó có 259 test trong [log riêng](docs/evidence/stage3-capture-tests.txt).
Roundtrip dùng pixel fixture/thư mục tạm, tách khỏi các phiên webcam thực.

Sau phiên, thay SESSION bằng ID thực tế và chạy tại thư mục gốc dự án:

```bash
.venv/bin/python -m tools.evaluate_pad_capture logs/private/SESSION-frames
```

Tool chỉ đánh giá lại passive PAD, không cấp quyền hoặc tạo phép đo độ chính xác
độc lập. Chi tiết: [hướng dẫn capture](docs/stage3.md). Điểm yếu replay còn mở;
screen_photo trên màn hình khác được hoãn, không coi đã thử.

**Lệnh ảnh in để tái lập:** ảnh không kính là biến thể hợp lệ; chỉ ảnh in rõ trước
webcam, mặt thật hoàn toàn ngoài khung:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/run.sh" liveness --case printed_photo --seconds 60
```

Kỳ vọng liveness SPOOF hoặc UNCERTAIN, không LIVE. Nếu ảnh tạo được LIVE, ghi nhận
là tấn công lọt qua dù quyền vẫn khóa. Nhãn `--case` do người thử cung cấp, không
ép kết quả model. Cần có PAD score để đánh giá passive PAD; UNKNOWN chỉ do chất
lượng ảnh chưa đủ. Nếu ảnh không kính không khớp member và không có PAD score,
chưa thể kết luận PAD đã chặn ảnh in. Phiên ảnh in đã có score và xác nhận SPOOF;
ảnh tĩnh trên màn hình khác vẫn chưa có kết quả. Giữ nguyên bằng chứng replay.

**Lệnh người thật để tái lập:** chỉ `member_001` đứng trước webcam, đủ sáng và mặt rõ:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/run.sh" liveness --case live --seconds 60
```

Làm theo `NHIN THANG` hoặc `QUAY MAT SANG TRAI/PHAI TREN HINH`; giao diện
đã xử lý hướng theo ảnh lật gương. Quay đầu nhẹ, giữ từng tư thế khoảng 250 ms
và ít nhất ba frame; `DA DUNG HUONG - GIU YEN` yêu cầu tiếp tục giữ đến khi UI
đổi bước. `LUI RA XA; GIU DAU O GIUA HINH` yêu cầu đủ vùng quanh mặt;
`TANG ANH SANG DEU` yêu cầu ánh sáng đều phía trước và giữ mặt ổn định.

Passive PAD phải ổn định trước khi thử chuỗi quay đầu ngẫu nhiên. PAD LIVE một
mình chưa hoàn tất liveness; chỉ vượt cả PAD và challenge còn hạn mới trả LIVE,
vẫn vàng/cam và LOCKED/DENY. Ngưỡng chưa hiệu chỉnh bằng tập người thật/tấn công
của nhóm. `--case live` là nhãn do người thử cung cấp, không ép model trả LIVE.
Chạy riêng các ca ảnh điện thoại, giấy in, ảnh màn hình và video phát lại theo
[hướng dẫn bước 3](docs/stage3.md); kết quả phone_photo/printed_photo chưa thiết
lập hiệu quả PAD tổng quát, đặc biệt trước điểm yếu replay đã ghi nhận.

**Lệnh hồi quy outsider bước 2**, khi cần thử lại: chỉ người ngoài nhóm đứng một
mình, đủ sáng, `member_001` ngoài khung:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/run.sh" members --seconds 20
```

Đối chiếu UNKNOWN/LOCKED cùng cosine score trên quan sát đủ chất lượng. UNKNOWN
chỉ do LOW_QUALITY hoặc tracking không thay phép so embedding. Outsider thứ hai,
ba người và đo nhiều phiên độc lập vẫn nằm trong danh sách cần bổ sung.

**Đăng ký để tái lập trên máy mới:** workspace hiện tại đã lưu đủ template, không
cần chạy lại lệnh này. Khi bắt đầu ở máy chưa có template, chỉ `member_001` đứng
một mình trước webcam, đủ sáng:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/enroll.sh"
```

Theo bộ đếm trên màn hình để thu 30 mẫu: 10 LEFT, 10 CENTER, 10 RIGHT. Quay đầu
nhẹ, thay đổi nhỏ biểu cảm/khoảng cách để tránh mẫu trùng. Chỉ lưu embedding khi
thu đủ; Q/ESC hoặc hết thời gian trước khi hoàn tất sẽ hủy phiên mà không lưu mẫu.
Nếu đã có template, chỉ dùng `--replace` khi chủ động muốn đăng ký lại.

Lệnh nhận diện 60 giây để tái lập phiên dài sau khi có template:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/run.sh" members --seconds 60
```

Chỉ đăng ký một thành viên; người còn lại dùng để kiểm tra `UNKNOWN` và không
đưa vào danh sách cho phép. Mặt khớp member có màu vàng/cam và vẫn `LOCKED`, không
chuyển xanh. Thử riêng từng người rồi đứng chung, dùng phiên tách khỏi đăng ký và
ghi kết quả I01–I05 trong [hướng dẫn bước 2](docs/stage2.md). Chưa có số liệu độ
chính xác trên tập phiên độc lập hoặc FAR/FRR; phiên nhận ra member đã chạy không
thay thế phép thử người ngoài nhóm có score.

YuNet, SFace và MiniFASNetV2 được quản lý trong `models/public_models/`.
SFace/MiniFASNetV2 được Git bỏ qua; manifest và giấy phép được lưu để khôi phục
đúng phiên bản. Nếu thiếu model khi sao chép dự án, chạy tại thư mục gốc:

```bash
.venv/bin/python -m tools.download_models
.venv/bin/python -m tools.download_models --recognition
.venv/bin/python -m tools.download_models --pad
```

Tool dùng nguồn công khai trong từng manifest và kiểm SHA256; model hỏng bị từ chối.
Template của thành viên lưu riêng tại `data/processed/members.npz`, bị Git bỏ qua.
Đăng ký chỉ tạo template từ model pretrained, không huấn luyện lại model hoặc lưu
ảnh mặt mặc định.

**Các lệnh hồi quy bước 0/1 vẫn dùng được**, chạy tại thư mục dự án:

```bash
bash scripts/run.sh doctor
bash scripts/test.sh
bash scripts/run.sh preview --seconds 60
bash scripts/run.sh benchmark --seconds 10
bash scripts/run.sh faces --seconds 60
```

`preview` và `benchmark` đo đường webcam không có model; `faces` chạy phát hiện/
tracking nhưng chưa so danh tính. Thêm `--headless` cho `faces` hoặc `members` để
đo đường có AI không mở cửa sổ. `liveness` cũng hỗ trợ headless để chẩn đoán, nhưng
thử challenge tương tác cần quan sát prompt trong cửa sổ. Các chế độ có cửa sổ cho phép Q/ESC để thoát và
chỉ lật ảnh hiển thị, không sửa frame gốc. Hướng dẫn hồi quy chi tiết:
[webcam](docs/test_plan.md), [nhiều mặt/tracking](docs/stage1.md).

Mỗi phiên chạy lưu báo cáo `.json` và log sự kiện `.jsonl` trong `logs/private/`,
đặt tên theo UTC và ID riêng. Mặc định không lưu ảnh/video; chỉ khi chủ động bật
`--capture-private` mới ghi PNG riêng tư có giới hạn như trên. Thời lượng đo
không bao gồm toàn bộ thời gian khởi động/warm-up.

Các script dùng đường dẫn dự án nên gọi được từ thư mục khác. Khi chạy module
`python -m ...` trực tiếp, đứng tại thư mục gốc dự án.

## Cấu hình và đọc kết quả

Chọn đúng cấu hình của chế độ: [config/laptop.yaml](config/laptop.yaml) cho bước 0,
[config/faces.yaml](config/faces.yaml) cho `faces`,
[config/members.yaml](config/members.yaml) cho đăng ký và `members`,
[config/liveness.yaml](config/liveness.yaml) cho `liveness`,
[config/auth.yaml](config/auth.yaml) cho `auth`.
Camera ID, backend, kích thước, FPS yêu cầu, warm-up và thư mục log nằm trong từng
file. Có thể tạo bản sao YAML rồi dùng
`bash scripts/run.sh preview --config /duong/dan/local.yaml`.
Cấu hình thiếu/sai khóa hoặc số âm/NaN bị từ chối thay vì âm thầm dùng mặc định.
Đường dẫn log tương đối được tính từ thư mục gốc dự án.

Ngưỡng model, độ nét, mặt nhỏ, IoU và thời gian giữ track mất dấu được quản lý tập
trung. Bước 2 thêm ngưỡng cosine `0.5`, margin `0.05`, ổn định `5` frame; mã hiện
tại yêu cầu score ít nhất `0.55` sau khoảng đệm. Đây là cấu hình ban đầu chưa
hiệu chỉnh bằng dữ liệu nhóm; score không phải xác suất hay bằng chứng người thật.

Tracker có cửa sổ phục hồi ID hiển thị **300 ms**, yêu cầu IoU ít nhất **0.5** và
khớp rõ ràng. Mỗi lần mất detection vẫn tăng `continuity_epoch`; phục hồi ID không
giữ kết quả nhận diện cũ. Lịch sử ổn định của bước 2 đã gắn với cặp
`(track_id, continuity_epoch)`; mất dấu, chất lượng kém hoặc quan sát mơ hồ làm
mất chuỗi ổn định. Tracker chỉ dùng hình học, vẫn có thể đổi người khi hai người
hoán đổi hoàn toàn vị trí giữa hai frame. Phát lại log cũ bằng
`.venv/bin/python -m tools.replay_tracks logs/private/SESSION.jsonl --config config/faces.yaml`.

Mỗi frame có audit `face_frame` với hình học/ID; `members` thêm kết quả danh tính,
score và lý do, không ghi ảnh hoặc embedding vào audit. Báo cáo `vision` có số
detection lớn nhất, số frame xử lý, p50/p95 xử lý và số quan sát khớp thành viên.
Các số đếm này không phải FAR/FRR hoặc độ chính xác; cần nhãn và số lần thử độc lập.

Chế độ `liveness` thêm PAD score/status, trạng thái/prompt challenge và thời hạn
liveness theo từng track/epoch. MiniFASNetV2 trả passive LIVE khi score ≥ `0.9`,
SPOOF khi ≤ `0.2`, còn lại UNCERTAIN; cần ba frame passive LIVE liên tiếp trước
challenge. Kết quả tổng hợp LIVE có hạn 10 giây và bị hủy khi mất điều kiện quan
sát/danh tính/PAD. Các tham số này chưa hiệu chỉnh; đếm LIVE/SPOOF trong log không
thay APCER/BPCER trên các lượt thử gắn nhãn độc lập. Xem chi tiết trong
[hướng dẫn bước 3](docs/stage3.md).

`camera.reported` là thông số driver; `actual_frame_sizes` lấy từ ảnh đã đọc;
`measured_fps = frames_read / measured_seconds` dùng đồng hồ monotonic và loại
frame warm-up. `read_latency_ms.p50/p95` đo thời gian gọi `read()`, không phải độ
trễ camera → lệnh. FPS preview bao gồm chi phí vẽ; dùng chế độ benchmark để lấy
baseline. Timestamp frame là lúc host nhận ảnh sau `read()`, không phải lúc sensor
chụp. Cách gọi camera dựa trên
[API VideoCapture của OpenCV](https://docs.opencv.org/4.13.0/d8/dfe/classcv_1_1VideoCapture.html).

Trạng thái `completed` chỉ nghĩa phiên đọc đã chạy hết thời lượng; không có nghĩa
AI hoặc cổng nghiệm thu đã đạt. Camera lỗi trả exit code **1**, cấu hình/lỗi khởi
chạy **2**, Ctrl+C **130**; kết quả lỗi không tự tạo FPS bằng 0 hay số liệu thành công.

## Khi webcam chưa mở được

Chạy trên terminal laptop, đóng ứng dụng đang dùng camera và kiểm tra:

```bash
ls -l /dev/video*
v4l2-ctl --list-devices
v4l2-ctl --device /dev/video0 --all
```

`v4l2-ctl` là công cụ chẩn đoán tùy chọn, không phải phụ thuộc Python. Trong lần
kiểm tra này, `/dev/video0` là **Video Capture**, `/dev/video1` là **Metadata Capture**;
không đổi sang video1 chỉ vì nó tồn tại. Nếu cần, thử `backend: v4l2` trong bản sao
config. Không dùng `sudo` hoặc đổi quyền thiết bị để che lỗi. Trong sandbox có thể
không thấy thiết bị dù laptop có webcam; cần chạy tại phiên desktop có quyền truy
cập camera. Với máy headless, dùng `benchmark` hoặc `faces/members --headless`;
`preview` và đăng ký thành viên cần GUI.

Preview tự chọn font hệ thống nếu wheel OpenCV trỏ tới thư mục `cv2/qt/fonts`
không tồn tại, áp dụng sau khi import cv2 ở cả chương trình và tiến trình kiểm tra
GUI. Trên Ubuntu có plugin xcb và DISPLAY, chương trình dùng xcb qua XWayland
nếu người dùng chưa chọn `QT_QPA_PLATFORM`. Không sửa thư viện hay cấu hình hệ thống.
Nếu không có font phù hợp, chương trình báo rõ thay vì lặp cảnh báo Qt; có thể
chọn thư mục font riêng bằng `QT_QPA_FONTDIR` trước khi chạy.

Nếu camera/driver bị treo ngay trong `VideoCapture.read()`, bản bước 0 chưa có
watchdog cưỡng bức; xem lỗi đã biết trong báo cáo. Khi lỗi đọc được trả về, chương
trình đóng nguồn và kết thúc; không tái dùng frame cũ, không tự nối lại.

## Cấu trúc và lộ trình

```text
config/           Cấu hình webcam, faces, members, liveness và giao thức thầy
src/camera/       VideoSource, WebcamSource
src/core/         Frame, FaceDetection, FaceTrack và kết quả danh tính
src/vision/       YuNet, tracker, SFace, enrollment, PAD, challenge và FacePipeline
src/ui/           Overlay khóa điều khiển
src/session.py    Warm-up, phép đo, dọn tài nguyên
src/app.py        CLI preview / benchmark / doctor / faces / members / liveness / auth
tools/            Đăng ký thành viên, tải model, doctor, benchmark và test runner
tests/            Unit, integration và smoke test model cục bộ
docs/             Đề gốc, kiến trúc, test, tiến độ và kết quả
scripts/          Lệnh khởi động và kiểm thử
```

Phần việc cá nhân hiện tại là Face Anti-Spoofing: hoàn thiện kiểm thử và bàn giao
PAD/challenge cùng kết quả theo track, giữ các giới hạn đã quan sát. Lộ trình
quyền điều khiển → tay/pose/cử chỉ → MockTransport → Jetson/SPI → STM32/động cơ
thuộc hệ thống chung và đội tích hợp. Chi tiết: [kiến trúc](docs/architecture.md).

Chưa có bộ cử chỉ, byte, pin SPI hoặc PWM chính thức; không suy đoán các giá trị
đó. `logs/`, `outputs/`, dữ liệu khuôn mặt và model private được bỏ khỏi Git.
Giữ ảnh đề gốc nguyên trạng; dữ liệu webcam không được đưa lên repository công khai.
