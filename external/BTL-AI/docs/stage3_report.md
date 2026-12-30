# Kết quả triển khai bước 3 — cập nhật 04/11/2026

> Báo cáo lịch sử checkpoint Giai đoạn 3 `f3e5be3`/265 test; các trạng thái LOCKED
> và câu bước 4 chưa triển khai thuộc phạm vi bước 3. Hiện chế độ `auth` đã có
> quyền tạm theo policy, xem [báo cáo bước 4](stage4_report.md); chưa có command.

**Người thật đã hoàn tất một challenge và hiện liveness LIVE; có log và ảnh người
dùng gửi xác nhận. Phiên người thật trước đó chưa hoàn tất challenge. Mã đã qua
218 test tại checkpoint đầu. Sau các phiên ảnh điện thoại chưa đủ chất lượng,
phiên mới đã khớp member và PAD trả 330 SPOOF, hai UNCERTAIN, không LIVE. Ảnh in
không kính cũng đã khớp member, trả 449 SPOOF và một UNCERTAIN, không LIVE; người
dùng xác nhận hiển thị SPOOF. Sáu phiên replay chưa có LIVE tổng hợp,
nhưng có 104 passive LIVE và challenge chưa hoàn tất trước khi hết phiên.
Phiên replay mới được người thử xác nhận đang phát đã có 985 PAD SPOOF và 60
ảnh chạy lại offline cùng kết quả; chưa thay thế hạn chế của các phiên trước.
Đối chứng người thật 90 giây đầu không hoàn tất do chất lượng/context; phiên
thử lại có ba challenge PASSED, 269 LIVE tổng hợp. Checkpoint hiện tại 265 test
đạt. Chưa nghiệm thu chống giả mạo đầy đủ: screen_photo màn hình khác hoãn vì chỉ
có laptop/điện thoại, đánh giá nhiều phiên và điểm yếu replay còn mở.**
Bước 2 được chấp nhận với một member và một outsider, checkpoint `e668c21`;
outsider thứ hai và ca ba người vẫn hoãn theo điều kiện hiện có.

## Đã triển khai

- `PassivePAD`: MiniFASNetV2 ONNX pretrained, OpenCV DNN CPU, không thêm phụ thuộc
  runtime. Model 1.743.581 bytes và SHA256 ghim trong
  [manifest](../models/public_models/pad_manifest.json); giữ license Apache 2.0.
  Binary bị Git bỏ qua, khôi phục bằng `python -m tools.download_models --pad`.
- PAD lấy vùng ảnh quanh bbox theo scale 2.7, dịch crop khi sát biên như nguồn
  model, yêu cầu ngữ cảnh hiệu dụng ít nhất 2.0 lần và chứa đủ mặt. Đầu vào BGR
  80×80, float32 NCHW, giữ 0–255; không dùng crop căn chỉnh của SFace. Logit qua
  softmax, class 1 là live. Ngưỡng ban đầu live ≥0.9, spoof ≤0.2; giữa hai ngưỡng
  là UNCERTAIN. Score chưa được hiệu chỉnh cho webcam nhóm.
- `ActiveChallenge`: bảy prompt CENTER rồi ba lượt hướng LEFT/RIGHT ngẫu nhiên,
  xen CENTER và kết thúc CENTER. Chọn bằng `secrets.choice`; mỗi bước cần ít nhất
  ba frame và 250 ms giữ tư thế. Không chấp nhận một frame cho nhiều bước.
  Sai tư thế không tiến bước và không đặt lại deadline; quá hạn bị FAILED.
- `LivenessChecker`: chỉ track có member đã xác nhận và chất lượng đủ mới chạy
  PAD. Ba quan sát PAD LIVE liên tiếp mới bắt đầu challenge; chỉ cả PAD LIVE và
  challenge PASSED còn hạn mới trả liveness LIVE. Danh tính, track và epoch tách
  biệt; mất dấu, UNKNOWN, mờ, PAD nghi ngờ hoặc lỗi đều hủy bằng chứng cũ.
- Kết quả pass có TTL 10 giây, không tự gia hạn; thất bại/hết hạn chờ 2 giây rồi
  mới thử lại. Cooldown của cùng track/epoch vẫn tồn tại khi một frame UNKNOWN
  hoặc PAD/chất lượng không đạt; đổi epoch không kế thừa bằng chứng.
- CLI `liveness`, nhãn `--case`, overlay prompt đổi chiều theo ảnh preview lật
  gương. Hướng dẫn LUI RA XA/TANG ANH SANG DEU giúp chỉnh khoảng cách/ánh sáng.
  Audit có PAD score, trạng thái challenge, track/epoch và thời hạn.

Liveness LIVE là kết quả hai lớp kiểm tra, **chưa phải VERIFIED/ARMED hoặc quyền
điều khiển**. Máy trạng thái cấp quyền bước 4 chưa triển khai. Mọi chế độ hiện
vẫn LOCKED/DENY, không màu xanh, 0 lệnh động cơ, giao thức NOT_CONFIGURED.

## Bằng chứng đã chạy

| Phép thử | Kết quả thực tế | Bằng chứng |
|---|---|---|
| Toàn bộ unit/integration và hồi quy | **218/218 test đạt**, không skip các test model; gồm PAD, challenge, coordinator, config, UI, session và model CPU | [Test bước 3](evidence/stage3-tests.txt) |
| PAD ONNX với đầu vào zero tổng hợp | OpenCV CPU nạp và forward được, output hữu hạn đúng shape; chỉ kiểm tra tích hợp, không có người thật/ảnh tấn công | [Model smoke](evidence/stage3-pad-model-smoke.json) |
| PAD thật trên fixture ghép từ đề bài | Xử lý cả hai mặt GOOD, score hữu hạn và ảnh gốc không đổi; không gán nhãn thật/giả cho fixture | [Integration test](../tests/integration/test_pad_model.py) |
| Webcam headless 3 giây, không gán nhãn ca | 84 frame / 3.012033 giây, 27.888 FPS; 14 member observations, một lần PAD có score; không LIVE tổng hợp, không lỗi và đóng camera sạch | [Smoke webcam](evidence/stage3-webcam-smoke.json) |
| Webcam preview 5 giây, không gán nhãn ca | 99 frame / 5.061786 giây, 19.558 FPS; 42 member observations, bảy lần PAD có score, bốn quan sát challenge ACTIVE; không hoàn tất challenge, không lỗi và đóng camera sạch | Cùng bằng chứng smoke webcam |
| Người thật, phiên 60 giây đầu | 981 frame / 60.063846 giây, 16.333 FPS; chưa hoàn tất challenge, không có LIVE; không lỗi và camera đóng sạch | [Hai phiên người thật](evidence/stage3-live-trials.json) |
| Người thật, phiên 60 giây sau | 966 frame / 60.050867 giây, 16.086 FPS; hoàn tất 7/7 bước, 157 frame liveness LIVE tại frame 619–775; hết TTL chuyển EXPIRED. Ảnh người dùng gửi tại frame 716 cho thấy LIVE và vẫn LOCKED | Cùng bằng chứng hai phiên người thật |
| Ảnh điện thoại, phiên đầu | 1440 frame / 60.044586 giây, 23.982 FPS; 300 detections đều UNCERTAIN, chưa có score danh tính hoặc PAD; 0 LIVE, 0 SPOOF, không lỗi và camera đóng sạch. Chưa đủ kiểm chứng PAD | [Phiên ảnh điện thoại đầu](evidence/stage3-phone-photo-initial.json) |
| Ảnh điện thoại, phiên đã đến PAD | 534 frame / 20.01149 giây, 26.685 FPS; 332 match member được PAD chấm, 330 SPOOF và hai UNCERTAIN, không LIVE; không lỗi, camera đóng sạch | [Các phiên thử lại](evidence/stage3-phone-photo-retries.json) |
| Replay video, sáu phiên | 6346 frame; không LIVE tổng hợp/không lệnh. PAD chấm 111 lần: 6 SPOOF, 104 LIVE, 1 UNCERTAIN. Một challenge bắt đầu muộn và chưa hoàn tất khi hết phiên; chưa chứng minh từ chối một attempt đầy đủ | [Sáu phiên replay](evidence/stage3-replay-trials.json) |
| Ảnh in không đeo kính | 1014 frame / 60.040312 giây, 16.889 FPS; 450 match member/PAD scores: 449 SPOOF, một UNCERTAIN; không LIVE, không lỗi và camera đóng sạch | [Phiên ảnh in](evidence/stage3-printed-photo.json) |
| Capture nhãn replay_video, thực tế video dừng | 1494 frame / 90.016453 giây, 16.597 FPS; hai PAD SPOOF, một PNG lưu/đánh giá lại SPOOF. Người dùng xác nhận video dừng/ảnh tĩnh và mặt thật trong lúc thử; chưa tính F10 | [Capture riêng tư](evidence/stage3-replay-private-capture.json) |
| Replay được người thử xác nhận đang phát | 1462 frame / 90.046834 giây, 16.236 FPS; 985 PAD SPOOF, không LIVE, 60 PNG offline đều SPOOF và score khớp. Chỉ là kết quả phiên này; phần mặt dưới ở mẫu đầu được chú thích | [Replay xác nhận](evidence/stage3-replay-confirmed.json) |
| Đối chứng người thật 90 giây và retry | Phiên đầu 898 frame, 9.975 FPS: 701 passive LIVE/7 UNCERTAIN/0 SPOOF, không LIVE tổng hợp do chất lượng/context. Retry 900 frame, 9.989 FPS: 852 passive LIVE, ba challenge PASSED/269 LIVE tổng hợp; không lỗi, đóng sạch, DENY | [Hai đối chứng](evidence/stage3-live-control.json) |
| Hồi quy hướng dẫn và báo cáo | 265 test đạt; thêm phản hồi giữ tư thế/chuyển bước, tách PAD LIVE/SPOOF/UNCERTAIN/NOT_SCORED khỏi kết quả challenge/liveness. Không thay model, ngưỡng, timing hoặc policy | [Log guidance](evidence/stage3-guidance-tests.txt) |
| Tách PAD/challenge và hủy bằng chứng | Không chấp nhận chỉ một lớp; UNKNOWN, epoch mới, mất chất lượng, lỗi model và hết hạn không giữ LIVE cũ; cooldown không bị bỏ qua bởi frame nghi ngờ | [Coordinator tests](../tests/integration/test_liveness_pipeline.py) |
| LIVE trong session và nhãn tấn công do người thử nhập | Vẫn log LOCKED/DENY, 0 lệnh; nhãn case không ép kết quả model thành đáp án mong muốn | [Session tests](../tests/integration/test_faces_session.py) |

Trong hai smoke webcam, phần lớn quan sát bị thiếu chất lượng/ngữ cảnh crop hoặc
chưa đủ xác nhận danh tính. Tổng chỉ có tám lần suy luận PAD cho score, đều đạt
ngưỡng passive LIVE nhưng không hoàn tất challenge. **FPS của các smoke này chưa
đại diện tải PAD/challenge đầy đủ** và không dùng làm số liệu độ chính xác.
Nhãn case là unspecified; không coi chúng là phép thử người thật thành công hoặc
ca tấn công bị chặn. Không lưu ảnh/embedding/video vào bằng chứng công khai.

## Hai phiên người thật do người dùng chạy

Phiên `20261103T133001-234291bd` khớp member ở 954/981 frame nhưng không hoàn tất
challenge. Có 26 lần bắt đầu thử thách; phần lớn bị hủy khi PAD không chắc hoặc
thiếu vùng crop, một lần quá hạn bước. Không dùng riêng passive LIVE để đánh dấu
xác thực thành công. Kết quả chưa thành công này được giữ cùng phiên sau.

Phiên `20261103T133127-5b21dc40` khớp member ở 962/966 frame. Tại frame 619,
track 1 epoch 0 hoàn tất bảy bước. Chuỗi prompt ảnh gốc được ghi nhận là
CENTER → RIGHT → CENTER → LEFT → CENTER → RIGHT → CENTER; hướng trên preview
đã lật gương được đổi tương ứng khi hiển thị. Lần challenge hoàn tất kéo dài
16.208 giây; có các lần bắt đầu lại trước đó, không phải pass ngay lần đầu.

LIVE xuất hiện trong 157 frame liên tiếp, từ frame 619 đến 775, khoảng quan sát
9.983 giây. Deadline giữ nguyên, bằng thời điểm pass cộng 10.000 ms; frame 776
trở về UNCERTAIN/EXPIRED với VALIDITY_EXPIRED, rồi có cooldown trước lần thử mới.
Ảnh người dùng gửi hiển thị PAD_AND_CHALLENGE_PASSED tại frame 716, nằm trong
khoảng LIVE này. Không sao chép ảnh khuôn mặt đó vào repository.

Cả hai phiên đều không lỗi, camera đóng sạch và mọi sự kiện LOCKED/DENY, 0 lệnh.
Đây là hai phiên cùng ngày với một người; số frame hoặc một lần hoàn tất không
phải mẫu số cho tỷ lệ nhận đúng, BPCER hoặc bảo đảm chống ảnh/video.

## Ảnh điện thoại — phép thử đầu chưa đủ chất lượng

Phiên `20261103T133924-4f4a55f5`, case phone_photo, có 1140 frame không phát hiện
mặt và 300 frame có một mặt. Trong 300 detections, 295 bị LOW_CONFIDENCE, 14 BLUR,
chín bị cả hai. Confidence nằm trong khoảng 0.800008–0.917172; ngưỡng chất lượng
đang là 0.9. Không có detection đủ chất lượng để tính score danh tính hoặc PAD.
Người dùng xác nhận đã dùng ảnh chính mình nhưng mặt trong ảnh còn nhỏ/chưa rõ.
Không có cờ SMALL_FACE trong log; vấn đề được ghi nhận chủ yếu là confidence thấp
và một phần ảnh mờ, không tự kết luận chỉ cần đổi kích thước là đủ.

578 quan sát liveness đều UNCERTAIN, gồm 281 ACTIVE bị LOW_QUALITY, 19 REACQUIRED
và 278 bản ghi mất dấu. 21 track ID phát sinh trong phiên không có nghĩa có 21
người; chúng là các ID hình học khi mất và phát hiện lại ảnh mặt. Không dùng số
track giữ tạm thay cho số mặt thật được phát hiện.

Phiên hoàn tất, không lỗi, mọi sự kiện LOCKED/DENY và 0 lệnh. Đây là từ chối ở
lớp chất lượng; **SPOOF=0 không phải ảnh giả được chấp nhận và cũng không phải
bằng chứng PAD đã phát hiện ảnh giả**. Cảnh báo GNOME/Wayland lúc mở cửa sổ không
làm phiên thất bại. Giữ nguyên ngưỡng và dữ liệu đăng ký; thử lại bằng ảnh rõ,
chính diện, phóng khuôn mặt lớn hơn, giữ điện thoại ổn định và giảm phản sáng.

## Ảnh điện thoại — phiên mới đã bị PAD từ chối

Sau phiên đầu, bốn lần thử lại vẫn chưa đủ kết luận: hai lần bị chặn chất lượng;
phiên `20261103T134758-cb998c4a` đã có 102 match member nhưng thiếu ngữ cảnh crop
cho PAD; phiên `20261103T134823-74c1095e` chưa có match ổn định và dừng ở 18.232117
giây vì lỗi Qt khi đọc/đóng cửa sổ đã đóng. Camera vẫn được giải phóng. Các kết
quả này được giữ trong bằng chứng, không đổi thành phiên thành công.

Phiên `20261103T134929-ddcd4459` hoàn tất 20.01149 giây, 534 frame, 26.685 FPS.
Có 377 lần tính score danh tính, trong đó 332 quan sát đã ổn định member_001;
cosine của các match nằm trong khoảng 0.608030–0.822665. Cả 332 được PAD chấm:

- 330 SPOOF, live-score 0.000015438–0.180610, dưới ngưỡng spoof 0.2.
- Hai UNCERTAIN, live-score 0.280618 và 0.204309; challenge không được tiếp tục.
- Không có liveness LIVE; mọi sự kiện LOCKED/DENY, 0 lệnh, không lỗi và camera
  đóng sạch. Người dùng xác nhận nhìn thấy SPOOF.

Đây là một ca ảnh điện thoại đã đi qua so khớp danh tính và bị PAD từ chối theo
ngưỡng hiện tại. 330 là số frame tương quan trong một phiên, không phải 330 lượt
tấn công độc lập hoặc tỷ lệ chính xác tổng quát. Không suy ra kết quả giấy in,
ảnh màn hình khác hoặc video phát lại từ ca này.

## Video phát lại — chưa có LIVE tổng hợp, passive PAD còn điểm yếu

Sáu phiên nhãn replay_video ngày 04/11 theo múi giờ Asia/Bangkok có 6346 frame,
mọi sự kiện LOCKED/DENY, 0 lệnh, không lỗi và camera đóng sạch. Bốn phiên completed;
`20261103T180830-e7ecced0` và `20261103T181439-6b4c288f` stopped_by_user. Trạng thái
này không xác định đã thoát bằng Q, ESC hay nút X. Người dùng báo video UNCERTAIN.

| Phiên UTC | Match member | PAD thực sự được chấm | Diễn biến |
|---|---:|---|---|
| 180830-e7ecced0 | 24 | 6 SPOOF, live-score 9.13e-9–6.11e-6 | 18 match còn lại thiếu context |
| 180952-9f7819f4 | 105 | 104 LIVE, score 0.953588–0.999690; một UNCERTAIN 0.896539 | Challenge chưa hoàn tất; không LIVE tổng hợp |
| 181110-5568eaf6 | 0 | Không có score PAD | Chất lượng thấp hoặc mất dấu |
| 181227-f2f4bd98 | 0 | Không có score PAD | Chất lượng/nhận diện chưa đạt |
| 181333-159d5999 | 0 | Không có score PAD | Chất lượng/nhận diện chưa đạt |
| 181439-6b4c288f | 0 | Không có score PAD | Chất lượng thấp hoặc mất dấu |

Ở phiên 180952, challenge chỉ bắt đầu tại giây 52.894 tính từ frame xử lý đầu,
còn 6.991 giây đến frame cuối. Có 102 quan sát ACTIVE, mới hoàn tất CENTER và
đang chờ LEFT khi phiên kết thúc; không có PASSED và cũng chưa FAILED. Vì vậy
không diễn giải kết quả này là challenge đã chủ động từ chối một lượt thử đầy đủ.

**PAD đã trả passive LIVE trong phiên gắn nhãn video phát lại.** Đây là điểm yếu
cần giữ trong báo cáo, dù liveness tổng hợp vẫn UNCERTAIN. Nhãn kịch bản do người
vận hành cung cấp; không có video gốc hay nhãn ground truth từng frame trong
bằng chứng công khai. Bốn phiên không chấm được PAD không thay thế phép đánh giá
passive replay detection. Chưa suy ra APCER, BPCER hoặc đã chặn mọi video.

Không lặp lại chỉ để ép hiển thị SPOOF và không hạ ngưỡng để làm đẹp kết quả.
Có thể tiếp tục ảnh in/ảnh màn hình, đồng thời giữ ca replay cần đánh giá thêm
với hình ảnh đủ rõ và thời gian đủ cho một challenge đầy đủ.

## Ảnh in không đeo kính — PAD đã chấm và từ chối

Phiên `20261103T182230-071a825b` hoàn tất 60.040312 giây, 1014 frame, 16.889 FPS.
Ảnh in là ảnh của member_001 không đeo kính, giữ nguyên gallery/model/ngưỡng.
Có 450 quan sát đã khớp member và được PAD chấm: 449 SPOOF với live-score
0.000000917–0.138922; một UNCERTAIN tại 0.418506. Không có PAD LIVE, challenge
ACTIVE/PASSED hay LIVE tổng hợp. Người dùng xác nhận màn hình hiển thị SPOOF.

Có 11 frame phát hiện hai mặt trong 3.767 giây đầu. Người dùng xác nhận mặt thật
chỉ thoáng xuất hiện lúc chuẩn bị tờ ảnh; không tự gán vai trò cho từng track từ
bbox hoặc score. Chỉ một SPOOF ở frame có hai detections; 448 SPOOF còn lại ở
frame có một detection. Giữ bối cảnh này trong bằng chứng thay vì xóa các frame
chuẩn bị. Mọi sự kiện LOCKED/DENY, 0 lệnh, không lỗi và camera đóng sạch.

Kết quả xác nhận ca ảnh in đã thử, không phải 449 lượt tấn công độc lập và không
loại bỏ hạn chế replay đã quan sát.

## Capture nhãn replay_video — video dừng và có mặt thật

Phiên `20261103T184426-85939d17` hoàn tất 1494 frame trong 90.016453 giây,
16.597 FPS, không lỗi và camera đóng sạch. Có 392 frame không có mặt, 1077 frame
một detection và 25 frame hai detections. Trong 1127 detections, 1085 chất lượng
UNCERTAIN có LOW_CONFIDENCE (30 kèm BLUR, 20 kèm SMALL_FACE; lý do có chồng nhau).
42 lần chấm danh tính gồm 33 STABILIZING, 7 BELOW_THRESHOLD và 2 MATCHED.

PAD chỉ chấm frame 112/113 tại 6.288/6.398 giây, đều SPOOF với live-score
0.006103471941069777 và 0.007357510837321819. Cả hai lúc chỉ có một detection;
không PAD LIVE, challenge ACTIVE/PASSED hoặc LIVE tổng hợp. Các frame hai
detections xuất hiện muộn hơn, từ 70.180 đến 81.856 giây. Mọi 1502 sự kiện
LOCKED/DENY, 0 lệnh. Không gán vai trò mặt thật/màn hình cho mọi track từ log.

Capture lưu một PNG do hai frame đủ điều kiện cách nhau 110 ms, dưới mức lấy
mẫu 500 ms. Đã dùng evaluator trên PNG thật này, giữ nguyên model/ngưỡng;
score 0.006103471941069777 và SPOOF khớp bản ghi. Ảnh lưu được xem cục bộ, cho
thấy điện thoại với vùng mặt sáng gắt; đây là quan sát định tính, không suy ra
nguyên nhân duy nhất của LOW_CONFIDENCE hoặc chuyển động video từ một ảnh.

Người dùng xác nhận **video bị dừng hoặc chỉ hiện ảnh** và **mặt thật xuất hiện
trong lúc thử**. Vì thế giữ nhãn vận hành `replay_video` nhưng mô tả điều kiện là
màn hình tĩnh có lẫn mặt thật, không tính là nghiệm thu F10 replay liên tục.
Một PNG và hai lần PAD chấm điểm không tái hiện hay khắc phục phiên 104 passive LIVE
trước đó. Xem [bằng chứng tổng hợp](evidence/stage3-replay-private-capture.json);
không đưa ảnh gốc hoặc index có bbox vào tài liệu công khai.

## Replay được người thử xác nhận đang phát — PAD từ chối phiên này

Phiên `20261103T185213-05860e5c` có 1462 frame / 90.046834 giây, 16.236 FPS.
1460 frame có một detection, hai frame không có mặt; không frame hai mặt. Có
1157 detections GOOD và 303 UNCERTAIN với LOW_CONFIDENCE. Danh tính có 985
MATCHED, 172 STABILIZING, 301 LOW_QUALITY, hai OCCLUDED và hai REACQUIRED.
ID hiển thị luôn 1, epoch tăng 0→1→2 khi gián đoạn; không xem ID là danh tính.

985 PAD scores đều SPOOF, live-score 5.702561493937656e-9–0.10906597539619173.
Không passive LIVE, combined LIVE hoặc challenge ACTIVE/PASSED. Cả 1529 sự kiện
LOCKED/DENY, 0 lệnh; không lỗi, camera đóng sạch. Người dùng xác nhận video đã
phát liên tục và mặt thật ngoài khung trong lúc thử.

60 PNG được lưu ở frame 18–712, giây 0.480–43.902; khoảng mẫu 500–7585 ms, đạt
trần 60 ảnh nên không ghi phần còn lại. Chạy evaluator bằng cùng model/ngưỡng
cho 60/60 SPOOF, chênh lệch score tối đa 0.0. 60 hash pixel khác nhau chỉ chứng
minh ảnh thay đổi, không tự chứng minh chuyển động của clip hoặc ground truth.

Xem cục bộ mẫu số 0/30/59 cho thấy điện thoại hiển thị mặt; mẫu đầu còn có một
phần mặt dưới người cầm máy ở mép trên, không có detection thứ hai. Giữ quan sát
này bên cạnh xác nhận của người thử, không gán danh tính/nguồn cho mọi detection.
Không xuất PNG, bbox hoặc embedding. [Bằng chứng tổng hợp](evidence/stage3-replay-confirmed.json).

Đây là một phiên bị từ chối với một thiết bị/điều kiện. 985 output và 60 PNG có
tương quan, không phải lượt thử độc lập hay độ chính xác 100%. Ca 104 passive
LIVE trước đó vẫn được giữ, chưa được tái hiện/khắc phục bằng kết quả phiên này.

## Sửa lỗi đóng cửa sổ Qt — 04/11/2026

Phiên FAILED `20261103T134823-74c1095e` báo `NULL guiReceiver` khi đọc trạng thái
cửa sổ rồi khi cleanup. Bản sửa nhận đúng lỗi Qt StsNullPtr, tên hàm và thông báo
đã quan sát để coi đây là đóng cửa sổ, trả dừng bởi người dùng. Cleanup được gọi
nhiều lần vẫn an toàn; lỗi GUI khác tiếp tục được báo, không bị nuốt chung.

Toàn bộ **223/223 test đạt**, gồm giả lập lỗi đóng Qt, visibility 0/-1, các lỗi GUI
khác và session dừng theo người dùng vẫn giải phóng camera, không phát lệnh.
[Log hồi quy](evidence/stage3-window-close-tests.txt). Chưa chạy lại thao tác X
bằng tay sau sửa; giữ nguyên trạng thái FAILED của dữ liệu gốc.

## Đối chứng người thật cùng cấu hình — giữ cả phiên chưa hoàn tất

Phiên `20261103T190252-6b211773` có 818 quan sát member, 708 PAD score gồm 701
LIVE, 7 UNCERTAIN, không SPOOF; toàn bộ liveness tổng hợp UNCERTAIN. Có 110 quan
sát thiếu context; 26 challenge gồm 18 hủy do context, 6 do chất lượng, một do
PAD nghi ngờ và một dang dở, không FAILED/timeout. Attempt 22 đạt 6/7 tại giây
70.838 nhưng frame 735 tại giây 72.639 có confidence 0.899108946 < 0.9, hủy trước
CENTER cuối. Đây là mất điều kiện đầu vào, không phải PAD kết luận người thật
SPOOF hay bằng chứng người vận hành làm sai động tác. 60 ảnh capture kết thúc
ở khoảng giây 39.771, không chứa đoạn gần hoàn tất đó.

Retry `20261103T190646-2c11fb38` hoàn thành 900 frame / 90.101314 giây, 9.989 FPS.
852 quan sát member/PAD đều passive LIVE (0.902675–0.999774), năm challenge có
ba lần hoàn tất, 269 quan sát LIVE tổng hợp; vẫn ghi cả mất chất lượng, hết hạn
và cooldown. Hai phiên không lỗi, camera đóng sạch, 0 lệnh và mọi sự kiện DENY.
Giữ nguyên model/ngưỡng/timing/30 template; không giảm ngưỡng để tạo pass.
[Bằng chứng](evidence/stage3-live-control.json).

Các lần hoàn tất và ảnh trong cùng phiên có tương quan, không phải thống kê
độc lập. Liveness LIVE chưa cấp quyền; Giai đoạn 4 chưa triển khai. UI đã làm rõ
giữ tư thế/chuyển bước bằng tiếng Việt không dấu, báo cáo tách passive PAD khỏi
combined liveness và ghi NOT_SCORED/lý do khi chưa suy luận PAD.

## Giới hạn và phép thử tiếp theo

Ngưỡng nhận diện, PAD, ngữ cảnh crop và tư thế là tham số ban đầu. Mặt quá gần
camera có thể không đủ ảnh xung quanh để chạy PAD; cần lùi ra và giữ mặt ở giữa.
Mờ, thiếu sáng, quay đầu nhanh hoặc gián đoạn nhận diện sẽ hủy challenge, có thể
làm người thật phải thử lại, như đã quan sát ở hai phiên trên. Thời gian một
challenge hoàn tất đã được ghi, nhưng chưa có phân phối thời gian xác thực hoặc
tỷ lệ thành công trên nhiều phiên độc lập.

Năm landmarks chỉ ước lượng dịch chuyển mũi, không đo góc đầu đã hiệu chỉnh và
không đủ đo chớp mắt. Challenge quay đầu và PAD RGB phụ thuộc điều kiện camera,
vật trình chiếu và có thể bị vượt qua; số hướng ngẫu nhiên hữu hạn không bảo đảm
loại bỏ replay. Chưa đo APCER/BPCER, FAR/FRR hoặc tuyên bố đạt mốc 9 điểm.

Người dùng xác nhận `VID20261104010614.mp4` là video gốc
quay trực tiếp người thật để phát lại. Không gán video gốc này thành đầu vào giả
mạo cho PAD: dữ liệu cần đối chiếu là khung hình webcam quay màn hình đang phát.
Các phiên trước chỉ lưu audit, không tự lưu ảnh/video nên không thể chạy lại
model khác trên đúng các pixel của phiên replay cũ.

Đã chuẩn bị chế độ capture chẩn đoán có chọn rõ bằng `--capture-private`, mặc
định tắt, để thu một tập khung hình replay trong vùng riêng tư và đối chiếu PAD
offline. Chỉ chụp khi frame có PAD score, không chọn theo score LIVE/SPOOF hay
nhãn đáp án; tối đa 60 PNG, cách nhau ít nhất 500 ms. Không thêm ảnh vào gallery,
không huấn luyện và không phát lệnh. Checkpoint capture có **259 test**, gồm
PNG giữ nguyên pixel, đánh giá lại PAD thật trên ảnh mẫu công khai, mặc định không
lưu ảnh và xử lý lỗi ghi/đóng file an toàn. Xem [log](evidence/stage3-capture-tests.txt).
Checkpoint mới nhất **265 test đạt**, [log guidance](evidence/stage3-guidance-tests.txt).
Đã có capture tạm dừng/lẫn mặt thật, replay được xác nhận đang chạy và hai đối
chứng người thật; giữ mọi phiên, cả phiên không hoàn tất. Các lệnh trong
[hướng dẫn](stage3.md) dùng để tái lập/bổ sung phiên độc lập. Đang chốt bằng chứng
Giai đoạn 3; không đánh dấu máy trạng thái quyền Giai đoạn 4 đã triển khai.
Ghi PNG có thể giảm FPS nên phiên chẩn đoán không thay baseline bình thường.

Screen_photo trên màn hình khác được hoãn vì người dùng chỉ có laptop và điện
thoại, không đánh dấu pass. Tiếp tục bổ sung các phiên độc lập; mọi lần LIVE trong
ca tấn công cần được ghi nhận. Nhãn `--case` không làm thay đổi kết quả model.
