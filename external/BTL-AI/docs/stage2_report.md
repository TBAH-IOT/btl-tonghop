# Kết quả triển khai bước 2 — 03/11/2026

**Chấp nhận bước 2 trong phạm vi một member và một outsider hiện có: đã đăng ký
30 mẫu, nhận member trên webcam và từ chối outsider có score dưới ngưỡng.
Chốt checkpoint trước khi triển khai bước 3; chưa có đánh giá độ chính xác trên
nhiều người/phiên độc lập.**
Theo yêu cầu người dùng, bước 1 được chấp nhận trong phạm vi hai người đã thử;
ca ba người và người ngoài thứ hai được hoãn, không đánh dấu đã đạt.

## Phần mềm đã triển khai

- SFace pretrained qua OpenCV CPU: căn chỉnh bằng năm landmark YuNet, tạo vector
  128 chiều chuẩn hóa. Không huấn luyện lại encoder và không báo train loss.
- Model công khai Apache 2.0, ghim revision, dung lượng và SHA256 trong
  [manifest](../models/public_models/sface_manifest.json). File ONNX khoảng 38,7 MB
  được bỏ qua trong Git; khôi phục bằng `python -m tools.download_models --recognition`.
- Đăng ký chỉ `member_001`, đúng một mặt chất lượng đủ, 30 mẫu chia ba nhóm tư thế,
  giãn thời gian, loại trùng và đối chiếu với mẫu đầu để giảm trộn người.
  Người vận hành chịu trách nhiệm chỉ định đúng thành viên; enrollment chưa kiểm tra liveness.
- Chỉ lưu sau khi đủ mẫu và đóng camera/UI thành công. Hủy, timeout, lỗi model,
  đổi người hoặc lỗi cleanup không lưu phiên thu dở. Ghi đè cần `--replace`.
- Template NPZ cục bộ, file 0600 và thư mục chứa 0700, ghi nguyên tử, đọc không
  dùng pickle; từ chối model khác phiên bản, dữ liệu hỏng hoặc ID ngoài allowlist.
- So khớp open-set, ngưỡng và margin từ cấu hình; xác nhận qua năm frame liên tiếp
  theo `(track_id, continuity_epoch)`. Mất dấu, chất lượng kém, UNKNOWN hoặc lỗi
  xử lý cắt chuỗi xác nhận. Không chuyển danh tính chỉ theo vị trí bbox.
- CLI `members`, audit kết quả từng track; member khớp hiển thị vàng/cam nhưng
  vẫn `LOCKED/DENY`. Không có PAD, quyền điều khiển, cử chỉ hoặc đầu ra động cơ.

## Bằng chứng đã chạy

| Phép thử | Kết quả | Bằng chứng |
|---|---|---|
| Toàn bộ unit/integration và hồi quy | **170/170 test đạt** trên Python 3.12.15; gồm mô hình CPU thật trên fixture, các test camera/GUI còn lại dùng nguồn giả | [Log test](evidence/stage2-tests.txt) |
| SFace với hai bản sao cùng mặt trong ảnh đề bài | Hai vector 128 chiều, norm xấp xỉ 1; cosine 0.976873; gallery trong thư mục tạm đọc/ghi được và pipeline chờ đủ frame mới khớp | [Model smoke](evidence/stage2-model-smoke.json), [integration test](../tests/integration/test_sface_model.py) |
| Webcam thật, gallery chưa đăng ký, headless 3 giây | Completed; 90 frame / 3.015382 giây, 640×480, 29.847 FPS; 90 quan sát `NOT_ENROLLED`, không lỗi, camera đóng sạch | [Log webcam](evidence/stage2-webcam-empty-gallery.json) |
| Đăng ký thực tế member_001 | Phiên đầu Ctrl+C sau 11 mẫu, không lưu; phiên sau lưu đủ 30 mẫu, LEFT/CENTER/RIGHT đều 10. Gallery chỉ có member_001, file 0600, thư mục chứa 0700 | [Log đăng ký đã lược dữ liệu](evidence/stage2-enrollment.json) |
| Webcam nhận diện sau đăng ký, preview 60 giây | Completed; 1055 frame / 60.01475 giây, **17.579 FPS**, 640×480; 955 frame có 2 detections, 100 frame có 1. Không lỗi, camera đóng sạch, 699 quan sát member. Người dùng xác nhận video nhận member_001 | [Log 60 giây](evidence/stage2-webcam-60s.json), [phân tích](evidence/stage2-webcam-60s-analysis.json) |
| Outsider đứng một mình, preview 20 giây | Completed; 380 frame / 20.013345 giây, **18.987 FPS**; 284 frame có mặt, 96 không có mặt. 256 quan sát GOOD đều UNKNOWN/BELOW_THRESHOLD, 28 LOW_QUALITY; 0 member match. Người dùng xác nhận UNKNOWN; không lỗi, camera đóng sạch | [Log outsider](evidence/stage2-outsider-20s.json), [phân tích](evidence/stage2-outsider-20s-analysis.json) |
| Nhận member giả lập trong session | Log có member match nhưng mọi sự kiện vẫn LOCKED/DENY, liveness NOT_IMPLEMENTED và 0 lệnh | [Session test](../tests/integration/test_faces_session.py) |
| Mất detection, chất lượng kém, đổi người cùng bbox, lỗi detector/encoder/matcher | Không giữ chuỗi xác nhận cũ; hai track có kết quả độc lập | [Identity pipeline tests](../tests/integration/test_identity_pipeline.py) |
| Đăng ký/hủy/lỗi và dữ liệu private | Test thành công, trùng mẫu, nhiều mặt, đổi người, timeout, Ctrl+C, cleanup lỗi, gallery hỏng/model sai và ghi đè có kiểm soát | [Enrollment tests](../tests/unit/test_enrollment.py), [recognizer tests](../tests/unit/test_face_recognizer.py) |

Fixture là **hai bản sao của cùng mặt minh họa**, không phải hai người độc lập.
Điểm tương đồng trên fixture chỉ kiểm tra kết nối các module, không chứng minh
khả năng từ chối người lạ. Test mô hình SFace sẽ được skip nếu chưa tải binary;
trong lần chạy 170 test này model đã có và test không bị skip.

Phiên webcam gallery rỗng trước đây khởi tạo SFace nhưng **không encode mỗi frame**;
FPS của phiên đó không phải tốc độ nhận diện sau đăng ký. Ở phiên mới, người dùng
đã chủ động đăng ký và tạo `data/processed/members.npz`; 17.579 FPS là tốc độ
pipeline nhận diện và vẽ giao diện với tải quan sát được của phiên này.
Không lưu ảnh, crop hoặc embedding vào bằng chứng công khai.

## Phân tích phiên nhận diện thực tế

Track 1 có 504 và track 3 có 195 quan sát member; đây là ID hình học, không phải
hai thành viên khác nhau. Match đầu tiên tại frame 14, sau năm frame ổn định.
Khi chất lượng kém hoặc mất track, nhãn trở về UNKNOWN và tích lũy lại xác nhận.
Không dùng số frame khớp làm số lần thử độc lập hoặc tỷ lệ chính xác.

Track 2 có 984 bản ghi UNKNOWN: 980 LOW_QUALITY, hai OCCLUDED và hai REACQUIRED.
**Không có bản ghi nào của track 2 được tính score so với template.** Vì vậy phiên
này chứng minh khóa an toàn khi hình ảnh không đạt; chưa chứng minh bộ embedding
từ chối người ngoài có mặt đủ rõ. Không tự gán nhãn người thật cho các track từ
độ tương đồng. Phép thử riêng người ngoài sau đó đã bổ sung bằng chứng dưới đây.

Người dùng bổ sung xác nhận qua quan sát video: khi cả hai cùng trong hình,
người còn lại hiển thị UNKNOWN và nhãn `member_001` chỉ đúng người dùng. Đây là
xác nhận hình ảnh của người dùng; riêng track 2 của phiên hai người vẫn không có
score, không được dùng thay bằng chứng so embedding.

Ở phiên riêng outsider `20261103T131103-c4049eb9`, 256 quan sát GOOD được chấm
score trong khoảng **0.1775410753195209–0.3016809208430677**, đều dưới ngưỡng 0.55
và trả UNKNOWN/BELOW_THRESHOLD; không có quan sát khớp thành viên. Người dùng xác
nhận người trong phép thử là outsider và hiển thị UNKNOWN. Kết quả này chứng minh
từ chối đúng trong phạm vi người/phiên đã thử; 256 quan sát theo frame không phải
256 phép thử độc lập và không suy ra FAR bằng 0 ngoài điều kiện đó.

Tất cả sự kiện vẫn LOCKED/DENY, 0 lệnh. Đăng ký và nhận diện diễn ra ở các phiên
liền nhau cùng ngày; chưa phải đánh giá nhiều phiên/ngày độc lập.

## Giới hạn và bước kiểm chứng tiếp theo

Ngưỡng ban đầu 0.5 cộng margin 0.05, tức điểm ít nhất 0.55, lấy trung bình tối đa
ba template tốt nhất. Đây là tham số chưa hiệu chỉnh, không phải xác suất hoặc
bảo đảm từ chối outsider. Cần dữ liệu ở phiên độc lập để hiệu chỉnh và đo FAR/FRR;
hiện chưa có số liệu này. Ngưỡng ảnh rõ và năm frame liên tiếp có thể làm tăng
số lần UNKNOWN khi webcam thiếu sáng hoặc mặt mờ; chưa hạ ngưỡng để che hạn chế đó.

Tư thế LEFT/CENTER/RIGHT chỉ phân nhóm hình học theo mũi và mắt, chưa phải đo góc
đầu đã hiệu chỉnh. Bộ mẫu đầu tiên nên đa dạng ánh sáng/khoảng cách/biểu cảm.
Ảnh hoặc video của thành viên vẫn có thể khớp danh tính ở bước này; chống giả mạo
thuộc bước 3 và chưa được kiểm chứng. Camera RGB không xác minh được danh tính
người đăng ký ban đầu chỉ từ nhãn ID do người vận hành nhập.

Giữ nguyên 30 mẫu đã lưu. Phép thử outsider riêng đã hoàn tất, đủ để chấp nhận
bước 2 trong phạm vi hai người hiện có. Chốt checkpoint mã/log trước khi triển
khai liveness/PAD ở bước 3; hiện chưa có PAD hoặc quyền điều khiển. Tiếp tục bổ
sung các phiên độc lập, ra/vào, outsider thứ hai và ba người khi có người tham gia.
Chưa đánh dấu D3 hoặc các mốc 8/9/10 điểm đã hoàn thành.
