# Giai đoạn 3 — PAD và thử thách ngẫu nhiên

> Phạm vi lịch sử: checkpoint Giai đoạn 3 `f3e5be3`, 265 test. Các câu về quyền
> LOCKED/bước 4 chưa triển khai mô tả chế độ bước 3 tại thời điểm đó. Quyền tạm
> hiện có trong chế độ `auth`, xem [Giai đoạn 4](stage4.md); command vẫn DENY.

Bước này kết hợp hai lớp: **passive PAD MiniFASNetV2** phân tích dấu hiệu thật/giả
và **challenge ngẫu nhiên** yêu cầu quay đầu theo chỉ dẫn. Dùng lại 30 template
`member_001` đã đăng ký ở Giai đoạn 2, không cần đăng ký lại.

Hai phiên người thật 60 giây đầu: phiên đầu không đạt LIVE, phiên sau vượt cả PAD và
challenge. Sau các lần phone_photo chưa đủ dữ liệu, một phiên ảnh điện thoại đã
có PAD score và trả SPOOF/UNCERTAIN. Đã thử sáu phiên replay, không có LIVE tổng
hợp nhưng một phiên có passive LIVE và challenge chưa hoàn tất. Ảnh in không
kính đã trả SPOOF/UNCERTAIN có PAD score; ảnh màn hình còn chờ. Điểm yếu replay
chưa giải quyết; chưa có kết luận chống giả mạo tổng quát. Hai đối chứng người
thật 90 giây mới đã chạy: phiên đầu mất chất lượng/context, phiên thử lại có ba
challenge PASSED và 269 quan sát LIVE. Screen_photo màn hình khác hoãn vì hiện
chỉ có laptop và điện thoại.
Ngay cả khi kết quả liveness là LIVE,
giao diện vẫn vàng/cam, **LOCKED/DENY, 0 lệnh**. Máy trạng thái cấp quyền Giai đoạn
4 chưa triển khai; chưa có cử chỉ, SPI hoặc động cơ.

Phiên `20261103T133001-234291bd` chạy 981 frame / 60.063846 giây, 16.333 FPS,
không LIVE. Phiên `20261103T133127-5b21dc40` chạy 966 frame / 60.050867 giây,
16.086 FPS, có 157 frame LIVE (619–775) rồi EXPIRED theo hạn 10 giây. Cả hai không
lỗi, camera đóng sạch và luôn DENY. Ảnh người dùng gửi ở frame 716 cho thấy
`member_001`, `PAD_AND_CHALLENGE_PASSED`, `Liveness LIVE`, vẫn LOCKED. Chi tiết:
[hai phiên live](evidence/stage3-live-trials.json). Các frame LIVE không phải các
phép thử độc lập hoặc một tỷ lệ chính xác.

Phiên phone_photo đầu `20261103T133924-4f4a55f5` hoàn thành 1440 frame /
60.044586 giây, 23.982 FPS. Có 300 detections đều chất lượng UNCERTAIN, 1140
frame không phát hiện mặt, **không có identity/PAD score**; không có member match,
LIVE hoặc SPOOF. 578 quan sát track được giữ lại không phải số mặt phát hiện;
phiên có 21 track ID. Người dùng xác nhận ảnh là mặt mình nhưng nhỏ/chưa rõ.
Mọi sự kiện LOCKED/DENY, nhưng không có LIVE không chứng minh PAD đã chặn giả mạo.
Xem [phiên phone_photo đầu](evidence/stage3-phone-photo-initial.json).

Năm retry tiếp theo được giữ nguyên trong
[bằng chứng retry](evidence/stage3-phone-photo-retries.json). Các retry
`20261103T134639` và `20261103T134730` chưa đủ chất lượng; `20261103T134758` có
102 quan sát member nhưng PAD thiếu ngữ cảnh; `20261103T134823` FAILED sau
18.232 giây do đóng GUI/Qt, không có PAD score. Không tính các lần này là PAD đã
chặn ảnh giả.

Phiên cuối `20261103T134929-ddcd4459` hoàn thành 534 frame / 20.01149 giây,
26.685 FPS, không lỗi, camera đóng sạch. Có 332 quan sát khớp member và được chấm
PAD: **330 SPOOF, 2 UNCERTAIN, 0 LIVE**. Người dùng xác nhận SPOOF; mọi sự kiện
DENY. Kết quả xác nhận ca ảnh điện thoại này, không phải 332 phép thử độc lập và
không suy ra đã chặn video phát lại hoặc mọi ảnh giả mạo.

Người dùng báo replay hiển thị UNCERTAIN. Sáu phiên replay đều không có LIVE tổng
hợp hoặc lệnh, không lỗi, camera đóng sạch; bốn phiên completed và hai phiên
stopped_by_user (57.742 và 47.181 giây). Phiên `20261103T180830-e7ecced0` có
6 PAD score đều SPOOF. Phiên `20261103T180952-9f7819f4` có 105 PAD score:
**104 passive LIVE** (khoảng 0.953588–0.99969) và một UNCERTAIN (0.8965386); liveness
tổng hợp vẫn UNCERTAIN. Challenge có 102 quan sát ACTIVE, bắt đầu muộn tại giây
52.894 và chỉ có 6.991 giây ACTIVE. Đã qua CENTER, đang LEFT khi phiên kết thúc,
chưa PASSED hoặc FAILED.

**Passive PAD đã chấp nhận replay ở phiên này; chưa chứng minh challenge đã từ
chối một lần thử hoàn chỉnh.** Bốn phiên khác không có PAD score do chất lượng/
danh tính. Sáu phiên cùng ngày/điều kiện gần nhau không phải các phép đo độc lập
để suy ra độ chính xác hoặc mọi replay đều bị chặn. Giữ toàn bộ kết quả tại
[replay trials](evidence/stage3-replay-trials.json); không thay model/ngưỡng để
ép nhãn thành SPOOF.

Phiên printed_photo `20261103T182230-071a825b` hoàn thành 1014 frame /
60.040312 giây, 16.889 FPS. Có **450** quan sát khớp member và chấm PAD:
**449 SPOOF** (score 9.172e-7–0.138922), **1 UNCERTAIN** (0.418506), không có
passive LIVE, challenge ACTIVE/PASSED hoặc LIVE tổng hợp. Người dùng xác nhận
SPOOF; phiên không lỗi, camera đóng sạch và luôn DENY. Ảnh in không kính là
biến thể hợp lệ; không đăng ký lại hoặc thay gallery 30 mẫu.

Có 11 frame hai detections trong 3.767 giây đầu. Người dùng xác nhận mặt thật chỉ
xuất hiện ngắn lúc chuẩn bị ảnh in; thông tin này không gán vai trò cho từng
detection/track cụ thể. Trong 449 SPOOF, một ở frame hai
detections và 448 ở frame một detection. Xem
[bằng chứng ảnh in](evidence/stage3-printed-photo.json). Kết quả chỉ áp dụng ca
ảnh in đã thử, không khắc phục điểm yếu replay.

## Capture riêng tư đã thử — video dừng, chưa phải replay liên tục

Phiên `20261103T184426-85939d17` chạy đủ 90.016453 giây, 1494 frame, 16.597 FPS;
không lỗi, camera đóng sạch. PAD chỉ chấm hai frame 112/113, đều SPOOF (live-score
0.00610347 và 0.00735751), không challenge ACTIVE/PASSED hoặc LIVE tổng hợp.
Hai frame này cách 110 ms, nên khoảng lấy mẫu tối thiểu 500 ms lưu **một PNG**
đúng thiết kế. Đánh giá offline ảnh đó với nguyên model/ngưỡng cho cùng score và
kết quả SPOOF. Có 1085 detections chất lượng UNCERTAIN; 42 detections GOOD chỉ
dẫn đến hai member match/PAD scores. Không dùng việc không LIVE để suy ra PAD
đã xử lý cả phiên.

Người dùng xác nhận video bị dừng hoặc chỉ hiện ảnh, và mặt thật xuất hiện trong
lúc thử. Giữ nguyên nhãn nhập ban đầu `replay_video`, ghi riêng điều kiện thực tế:
màn hình điện thoại tĩnh có lẫn mặt thật. Phiên này **không nghiệm thu F10 video
phát liên tục**. Ảnh lưu nhìn thấy điện thoại và vùng mặt sáng gắt; một PNG không
chứng minh chuyển động video. Không gán vai trò cho các track còn lại, không dùng
phiên này để coi điểm yếu 104 passive LIVE trước đó đã được giải quyết. Xem
[báo cáo capture](evidence/stage3-replay-private-capture.json); PNG/index chỉ giữ
trong `logs/private`.

## Replay được người thử xác nhận đang phát — 985 PAD SPOOF

Phiên `20261103T185213-05860e5c` chạy 1462 frame / 90.046834 giây, 16.236 FPS;
985 quan sát khớp member và được PAD chấm đều SPOOF (live-score
5.70256e-9–0.109066). Không passive LIVE, challenge ACTIVE/PASSED hoặc LIVE tổng
hợp. Mọi 1529 sự kiện LOCKED/DENY, không lỗi, camera đóng sạch. Chỉ có ID 1 nhưng
epoch tăng khi mất/phục hồi ngắn; ID hiển thị ổn định không thay thế xác thực.

Đã lưu đủ 60 PNG, khung 18–712 ở giây 0.480–43.902. Đánh giá offline bằng nguyên
model/ngưỡng cho **60/60 SPOOF, score khớp hoàn toàn**. Mức trần 60 ảnh khiến
phần còn lại của phiên không được lưu. Các PNG khác pixel không tự chứng minh
chuyển động video; người dùng xác nhận video đang phát liên tục và mặt thật
ngoài khung. Khi xem cục bộ ba mẫu đầu/giữa/cuối, mặt trên điện thoại nằm trong
khung; mẫu đầu còn thấy một phần mặt dưới người cầm máy ở mép trên, không có
detection thứ hai. Giữ chi tiết này, không tự gán ground truth cho từng track.

Kết quả xác nhận từ chối trong phiên này, không phải 985 phép thử độc lập hoặc
bằng chứng điểm yếu 104 passive LIVE cũ đã được khắc phục. Xem
[replay đã xác nhận và offline](evidence/stage3-replay-confirmed.json).

## Kết quả đối chứng người thật và lệnh tái lập

Phiên `20261103T190252-6b211773` hoàn thành 898 frame / 90.022519 giây, 9.975 FPS.
Passive PAD chấm 708 lần: 701 LIVE, 7 UNCERTAIN, không SPOOF; challenge bị hủy
vì ngữ cảnh/chất lượng, không hoàn tất. Lần gần nhất đạt 6/7 rồi confidence
0.899108946 dưới ngưỡng chất lượng 0.9 cắt chuỗi trước CENTER cuối; không có
bằng chứng người thử làm sai prompt.

Phiên thử lại `20261103T190646-2c11fb38` hoàn thành 900 frame / 90.101314 giây,
9.989 FPS: 852 passive LIVE, ba challenge PASSED và 269 quan sát LIVE tổng hợp.
Không thay model/ngưỡng/timing/gallery; cả hai phiên không lỗi, camera đóng sạch,
vẫn LOCKED/DENY. Xem [hai đối chứng](evidence/stage3-live-control.json). Các ảnh
capture chọn sớm trong phiên không thể tái hiện toàn bộ timeline challenge.

Đang chốt bằng chứng Giai đoạn 3; Giai đoạn 4 chưa triển khai. Lệnh dưới dùng
để tái lập hoặc bổ sung phiên độc lập:

Cất điện thoại khỏi khung; chỉ member_001 đứng trước webcam, ánh sáng tương tự
phiên vừa thử. Giữ nguyên gallery/model/ngưỡng và làm theo các hướng quay đầu
ngẫu nhiên trên preview. Chạy từ terminal Ubuntu:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/run.sh" liveness --case live --seconds 90 --capture-private
```

Lệnh chủ động lưu tối đa 60 ảnh riêng tư để đối chiếu người thật với replay.
Kỳ vọng có khả năng hoàn tất PAD và challenge để liveness LIVE; quyền điều khiển
vẫn LOCKED/DENY ở giai đoạn 3. Ghi cả trường hợp không hoàn tất và lý do, không
đổi ngưỡng để ép LIVE. Nếu phải thử lại do context/chất lượng, dùng ánh sáng đều
phía trước, camera ngang mắt, đầu và vùng quanh mặt nằm gọn trong 640×480; quay
nhẹ và giữ đến khi UI đổi bước. UI có `DA DUNG HUONG - GIU YEN` và `SANG BUOC MOI`.
Screen_photo màn hình khác hoãn theo thiết bị hiện có; không coi ca đó đã đạt.

## Tái lập ca replay có capture

Người dùng xác nhận `VID20261104010614.mp4` trên Ubuntu là **clip người thật gốc**,
không phải video webcam quay màn hình điện thoại phát lại. File gốc là dữ liệu
người thật (bona fide); không gán nhãn SPOOF cho file đó rồi dùng để đánh giá PAD
replay. Để kiểm tra tấn công trình chiếu, cần ảnh webcam quan sát clip đang phát
trên màn hình điện thoại.

Checkpoint capture trước có 259 test; hiện tại 265 test đạt sau làm rõ hướng dẫn
và báo cáo passive/combined, xem [log mới](evidence/stage3-guidance-tests.txt).
Model/ngưỡng/timing/policy giữ nguyên. Phát clip
gốc trên điện thoại và kiểm tra video **thực sự đang phát chuyển động**; bật lặp
nếu clip ngắn. Mặt thật hoàn toàn ngoài khung suốt phiên, chỉ màn hình điện thoại
trước webcam. Giảm độ sáng màn hình để thấy rõ mắt/mũi/má, tránh phản chiếu đèn,
giữ điện thoại ổn định và không che vùng mặt.
Giữ nguyên template/model/ngưỡng, chạy lệnh sau để **chủ động cho phép lưu ảnh
nguyên khung** nhằm đối chiếu offline:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/run.sh" liveness --case replay_video --seconds 90 --capture-private
```

Đây là lệnh tái lập replay khi cần; các đối chứng người thật đã chạy ở trên.
`--capture-private`
là tùy chọn, mặc định tắt, chỉ dùng ở chế độ
`liveness` với nhãn `--case` rõ ràng. Phiên không bật tùy chọn không tự lưu ảnh webcam.
Khi chủ động bật tùy chọn:

- Lưu tối đa **60 PNG nguyên khung**, cách nhau ít nhất **500 ms**, tại
  `logs/private/SESSION-frames`; không chỉ lưu crop mặt.
- Chỉ lưu frame có ít nhất một PAD score, bất kể kết quả LIVE/SPOOF/UNCERTAIN.
  Frame bị chặn trước PAD bởi chất lượng/danh tính không được lưu qua điều kiện này.
- Ghi index JSONL gồm thời gian, bbox và trạng thái để đối chiếu; không ghi
  embedding vào bộ capture.
- Thư mục riêng tư dùng quyền `0700`, file `0600`, bị Git bỏ qua. Giữ toàn bộ ảnh
  và index cục bộ, không upload hoặc đưa lên repository công khai.

Ghi PNG có thể làm giảm FPS; số đo của phiên chẩn đoán không thay baseline khi
chạy bình thường.

Sau khi phiên chạy hoàn tất, dùng đúng thư mục SESSION được báo để đánh giá lại
passive PAD. Chạy tại thư mục gốc dự án, thay `SESSION` bằng ID phiên thực tế:

```bash
.venv/bin/python -m tools.evaluate_pad_capture logs/private/SESSION-frames
```

Evaluator lấy model/cấu hình PAD từ YAML, chỉ đánh giá **passive PAD** trên ảnh
đã lưu; không chạy lại challenge, không xác thực hoặc cấp quyền điều khiển. Các
frame cùng phiên có tương quan và được chọn theo điều kiện có PAD score, nên
kết quả offline không phải một phép đo độ chính xác độc lập hoặc APCER/BPCER
tổng quát. Giữ cả kết quả chấp nhận và từ chối, đối chiếu với log gốc. Screen_photo
vẫn còn thiếu; kết quả mới chưa thay các giới hạn replay đã ghi nhận.

**Lệnh ảnh in để tái lập:** mặt thật hoàn toàn ngoài khung, chỉ ảnh in rõ đầu/vai,
giữ yên ở giữa hình:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/run.sh" liveness --case printed_photo --seconds 60
```

Kỳ vọng liveness SPOOF/UNCERTAIN và không LIVE, đồng thời cần quan sát có PAD score
để đánh giá passive PAD. Nếu chỉ bị chặn bởi chất lượng/danh tính thì kết quả vẫn
chưa đủ. Nếu ảnh không kính không khớp member và không có PAD score, chưa thể
kết luận PAD đã chặn ảnh in. Phiên trên đã có member match và PAD score; nếu một
lần thử khác tạo được liveness LIVE,
ghi là tấn công lọt qua dù điều khiển vẫn khóa. Các lệnh người thật bên dưới được
giữ để tái lập và tiếp tục đánh giá, không phải yêu cầu đăng ký lại.

## Tái lập phép thử người thật

Chỉ `member_001` đứng trước webcam, đủ sáng, mặt rõ và không sát rìa hình. Chạy từ
terminal Ubuntu ở thư mục bất kỳ:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/run.sh" liveness --case live --seconds 60
```

Ứng dụng dùng [config/liveness.yaml](../config/liveness.yaml) và cơ sở template
riêng tư `data/processed/members.npz` hiện có. Quan sát cửa sổ để làm theo prompt:

1. Nhìn gần chính diện, giữ mặt rõ để hệ thống khớp member và ổn định PAD.
2. Làm đúng hướng đang hiển thị: `NHIN THANG` hoặc `QUAY MAT SANG TRAI/PHAI TREN
   HINH`. Quay đầu nhẹ để **mũi trên ảnh preview** đi về phía được ghi; không
   quay quá nghiêng hoặc đưa mặt ra ngoài khung.
3. Giữ mỗi tư thế ít nhất khoảng **250 ms và 3 frame hợp lệ**, chờ chỉ dẫn chuyển
   bước rồi mới làm bước kế tiếp. Hai điều kiện thời gian và số frame đều cần đạt.
4. Thực hiện hết chuỗi mới có thể nhận kết quả liveness LIVE; chỉ thấy PAD LIVE
   chưa có nghĩa đã vượt thử thách.

Preview mặc định lật gương. Giao diện đã đổi LEFT/RIGHT từ hướng ảnh gốc sang
hướng trên preview, nên làm theo chữ **TREN HINH** thay vì tự đảo chiều thêm lần
nữa. Các hướng được ước lượng bằng vị trí mũi/hai mắt, không phải góc đầu đã hiệu
chỉnh. Nếu prompt chưa chuyển, quay nhẹ thêm rồi giữ yên, cải thiện ánh sáng hoặc
vị trí nếu báo chất lượng kém.

Challenge gồm **7 bước**: CENTER → một hướng LEFT/RIGHT ngẫu nhiên → CENTER → một
hướng ngẫu nhiên → CENTER → một hướng ngẫu nhiên → CENTER. Ba lần chọn hướng có
thể trùng nhau; không học thuộc một chuỗi cố định. Mỗi bước có hạn 6 giây và cả
challenge có hạn 35 giây theo cấu hình hiện tại. Q/ESC kết thúc phiên chạy.

## Đọc trạng thái và các ngưỡng ban đầu

| Tín hiệu | Ý nghĩa hiện tại |
|---|---|
| `UNKNOWN`, mặt kém chất lượng hoặc track không ACTIVE | Chưa đủ điều kiện tiếp tục bằng chứng liveness cho track đó |
| PAD score ≥ `0.9` | Passive PAD trả LIVE ở quan sát này; cần 3 quan sát LIVE liên tiếp trước khi bắt đầu challenge |
| PAD score ≤ `0.2` | Passive PAD trả SPOOF; không tiếp tục challenge |
| PAD score giữa `0.2` và `0.9` | Passive PAD trả UNCERTAIN; không giữ bằng chứng challenge cũ |
| PAD LIVE, challenge ACTIVE | Đang thử thách; liveness tổng hợp chưa LIVE |
| PAD LIVE và challenge PASSED còn hạn | Liveness tổng hợp LIVE, vẫn LOCKED/DENY, không cấp quyền điều khiển |

Score là đầu ra mô hình sau softmax, không phải xác suất đã hiệu chỉnh cho webcam
của nhóm. Các ngưỡng `0.9/0.2`, độ ổn định PAD, ngưỡng tư thế và thời gian đều là
**cấu hình khởi đầu chưa hiệu chỉnh**, phải kiểm thử cả người thật và các loại tấn
công. Không hạ ngưỡng chỉ để làm màn hình hiện LIVE; lưu cấu hình cùng log khi có
thay đổi để so sánh kết quả.

Bằng chứng gắn với đúng member và `(track_id, continuity_epoch)`. Mất track, đổi
epoch, danh tính trở về UNKNOWN, chất lượng kém, quan hệ detection–track mơ hồ
hoặc PAD SPOOF/UNCERTAIN làm mất bằng chứng đang có. Khoảng ngắt quan sát quá
500 ms cũng không được nối tiếp như phiên liên tục. Lỗi camera/model không được
tạo quyền hoặc tái dùng kết quả cũ.

LIVE sau khi vượt cả hai lớp có hạn **10 giây** và vẫn cần các quan sát hợp lệ;
không phải trạng thái vĩnh viễn. Challenge thất bại hoặc hết hạn có khoảng chờ
**2 giây** trước lần thử mới khi các điều kiện đầu vào còn đạt. Nếu mất điều kiện
đầu vào, cần ổn định lại danh tính/PAD và làm challenge mới theo prompt.

Model PAD là MiniFASNetV2, giấy phép Apache 2.0. Nguồn trọng số, nguồn export,
giấy phép, SHA256 và giới hạn được ghi trong
[pad_manifest.json](../models/public_models/pad_manifest.json) và
[LICENSE.MiniFASNet](../models/public_models/LICENSE.MiniFASNet). Nếu cần khôi phục
model trên máy khác, chạy tại thư mục gốc dự án:

```bash
.venv/bin/python -m tools.download_models --pad
```

## Thử ảnh và video giả mạo

Sau phiên người thật, chạy riêng từng loại đầu vào. Dùng ảnh/video của thành viên
đã đồng ý thử; không để mặt thật của member lọt vào khung cùng vật trình chiếu.
Giữ màn hình/giấy đủ rõ và trong khung để đánh giá cả trường hợp mặt giả được nhận
diện; UNKNOWN hoặc chất lượng kém một mình chưa chứng minh PAD đã phân biệt đúng.

Ảnh member trên điện thoại:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/run.sh" liveness --case phone_photo --seconds 60
```

Ảnh in/photo trên giấy:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/run.sh" liveness --case printed_photo --seconds 60
```

Ảnh tĩnh trên màn hình laptop/màn hình khác:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/run.sh" liveness --case screen_photo --seconds 60
```

Video member đã quay, phát lại trên màn hình:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/run.sh" liveness --case replay_video --seconds 60
```

`--case` chỉ là **nhãn kịch bản do người vận hành cung cấp**, không phải kết luận
của model và không ép kết quả trả về theo nhãn. Các giá trị hợp lệ là `live`,
`phone_photo`, `printed_photo`, `screen_photo`, `replay_video`, `unspecified`;
mặc định là `unspecified` nếu không truyền. Ghi đúng loại đầu vào của mỗi phiên.

| Ca | Kỳ vọng cần kiểm chứng | Điều phải ghi nhận |
|---|---|---|
| Người thật, làm đủ prompt | Có khả năng vượt PAD và challenge để liveness LIVE; vẫn LOCKED | Có/không hoàn tất; lý do thất bại, thời gian và điều kiện ánh sáng |
| Người thật, không làm hoặc làm sai prompt | Không hoàn tất challenge; UNCERTAIN/FAILED/timeout, không LIVE tổng hợp | Bước dừng, prompt và trạng thái khi hết hạn |
| Ảnh điện thoại, ảnh giấy, ảnh màn hình | SPOOF hoặc UNCERTAIN/không vượt challenge; không LIVE tổng hợp | PAD score, có khớp member không, lý do từ chối và trường hợp lọt qua nếu có |
| Video phát lại | Không vượt luồng kết hợp; SPOOF/UNCERTAIN hoặc challenge không hoàn tất | Nội dung video có tình cờ khớp prompt không; mọi lần liveness LIVE phải ghi là tấn công lọt qua |
| Mất mặt, UNKNOWN, mặt mờ hoặc gián đoạn khi đang thử | Không giữ bằng chứng cũ; phải thử lại ở điều kiện hợp lệ | Track/epoch, lý do hủy, trạng thái sau trở lại |
| Hết hạn LIVE | Không duy trì LIVE quá thời hạn nếu chưa có phiên thử mới | Thời điểm hết hạn và diễn biến retry |

Bảng này ghi kỳ vọng, không thay báo cáo kết quả từng phiên. Quay đầu ngẫu nhiên và PAD
RGB vẫn có thể bị ảnh hưởng bởi ánh sáng, thiết bị trình chiếu và tấn công tinh
vi. Nếu ảnh/video tạo được liveness LIVE, ghi nhận lỗi đầy đủ; LOCKED do chưa có
policy điều khiển không được dùng để coi PAD đã chặn thành công.

## Lưu bằng chứng

Mặc định không tự lưu ảnh, crop khuôn mặt hoặc video; các lần chạy trước chưa bật
capture không có ảnh tự lưu. Tùy chọn `--capture-private` ở trên chủ động lưu PNG
nguyên khung riêng tư có giới hạn, không upload. Báo cáo và audit nằm trong
`logs/private`; ghi lại nhãn case, cấu hình, track/epoch, score PAD, trạng thái và
lý do challenge/liveness, cùng diễn biến nhìn thấy. Giữ log/ảnh cục bộ; nếu chủ
động quay video nghiệm thu, cần sự đồng ý của người tham gia và không đưa dữ liệu
mặt lên repository công khai.

Tách kết quả người thật và từng loại tấn công, ghi số lần thử cùng điều kiện;
không dùng số frame làm số phép thử độc lập. Hiện có hai phiên người thật và các
ca ảnh điện thoại/ảnh in có PAD score, cùng sáu phiên replay đã bộc lộ điểm yếu
passive PAD. Chưa có kết quả ảnh màn hình hay APCER/BPCER. Model smoke test và
unit test chỉ kiểm đường xử lý, không thay thế các phiên webcam thực tế.
