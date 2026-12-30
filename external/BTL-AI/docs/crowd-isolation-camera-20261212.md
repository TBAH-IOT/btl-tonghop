# Webcam candidate: TRUE mặt thật và SPOOF ảnh cùng danh tính

Đã quan sát **TRUE trên ID 1 và SPOOF trên ID 2 đồng thời trong 148/654 frame**.
Người dùng xác nhận ID 1 là mặt thật của mình, ID 2 là ảnh tĩnh của chính mình
trên điện thoại trong toàn bộ lượt. Chỉ có một người tham gia; chưa đo outsider
FALSE hoặc nhiều người thật. Chỉ lưu số liệu, không lưu ảnh/video/âm thanh.

Run `reports/crowd_isolation_20261212T063048445234Z/`, session
`20261212T063048-c2d66fb5`, mã đo `3f74a19`, cờ
`--isolate-confirmed-spoof`, profile `temporal_negative_latch`. Setup khai trước
là mixed, không gắn ground truth LIVE/SPOOF chung cho cả frame. Hai vai trò
theo track được người thử xác nhận sau đo, không có pixel để đối chứng độc lập.

## Kết quả thực đo

60,018 giây, 654 frame, **10,897 FPS**; hai mặt được phát hiện ở đủ 654 frame.
Hai ID giữ epoch 0. Mỗi track có 654 quan sát; tổng 1308 quan sát track khác
với 654 frame và một phiên thực tế, không phải hàng trăm lượt độc lập.

| Track và vai trò theo xác nhận | TRUE | FALSE | SPOOF | PENDING | UNKNOWN |
|---|---:|---:|---:|---:|---:|
| ID 1, mặt thật | 206 | 0 | 0 | 397 | 51 |
| ID 2, ảnh tĩnh điện thoại | 0 | 0 | 573 | 0 | 81 |

Có hai lần VERIFIED, 204 quan sát ARMED và hai yêu cầu thu hồi an toàn; không
phát command vì chưa có backend cử chỉ/transport. Track ảnh không có TRUE
hoặc quyền điều khiển. Hai track **kết thúc UNKNOWN**: PAD_CROP_OTHER_FACE ở
ID 1 và LOW_QUALITY ở ID 2. Không đổi kết quả cuối thành TRUE/SPOOF, không xóa
UNKNOWN/PENDING hoặc suy mọi frame đều đủ chất lượng từ nhãn từng xuất hiện.

| Raw PAD | Mặt thật | Ảnh điện thoại |
|---|---:|---:|
| LIVE | 620 | 0 |
| SPOOF | 0 | 618 |
| Không score, UNCERTAIN | 34, PAD_CROP_OTHER_FACE | 36, LOW_QUALITY |

Mặt thật có bbox trung vị 163,11×224,60 px; ảnh 71,35×100,11 px. Đây là giá
trị đo được, khác mục tiêu bố trí 140–180 px trước phiên. Có score hợp lệ với
model hiện tại trong bố trí này không bảo đảm mọi ảnh ở kích thước tương tự
đều chống giả mạo tốt hoặc đủ chất lượng.

Pipeline detection/recognition/PAD/challenge p50 **65,246 ms**, p95 **89,446 ms**
trên 654 frame; không gồm acquisition/UI/I/O và policy. Frame TRUE đầu là 203,
cách frame đầu có raw LIVE 18622 ms theo clock host-arrival, gồm thời gian thực
hiện challenge. Không phải độ trễ phơi sáng-camera-to-command; không có lệnh
động cơ trong phiên. FPS khác các phiên cũ không chứng minh tối ưu tốc độ.

Camera đóng sạch, không lỗi; hash toàn bộ nguồn Python, cấu hình và gallery
khớp setup trước đo. MiniFASNetV2/SFace/YuNet, preprocessing, quality, crop,
threshold và temporal veto giữ nguyên. [Số liệu và hash](evidence/crowd-isolation-20261212-camera.json).

## Ablation trên cùng bằng chứng mới

Replay identity/PAD/challenge đã ghi, đúng 654 timestamp policy được log mới
lưu tường minh. Không chạy lại model hoặc thay ground truth/bố trí để so sánh.

| Biến thể | TRUE mặt thật | SPOOF ảnh | Quyền điều khiển trên ảnh | CHALLENGE, quan sát policy |
|---|---:|---:|---:|---:|
| Baseline chặn mọi claim trùng | 0 | 573 | 0 | 13 |
| Chỉ thêm guard temporal LIVE/no-veto | 0 | 573 | 0 | 9 |
| Guard + loại claim SPOOF hiện tại | 206 | 573 | 0 | 377 |

Tách từng yếu tố cho thấy thêm guard không tạo TRUE; loại claim âm tin cậy
cho phép track thật dùng challenge riêng. Policy âm chưa trở thành quyền.
Candidate replay khớp toàn bộ nhãn log thực đo: **0 frame sai khác**. Baseline
khác log candidate ở 593 frame, là khác policy dự kiến, không phải lỗi replay.
[Ablation và clock chính xác](evidence/crowd-isolation-20261212-camera-ablation.json).

Đây là ablation policy trên upstream cố định, không đo lại detector/PAD và
không chứng minh kết quả cho attack chưa quan sát. Trước đó
[4607 frame log cũ](crowd-labels-isolation-20261212.md) không cải thiện nhãn vì
crop/challenge chưa đủ. Không gộp các log thành accuracy độc lập hoặc kết luận
chỉ thay policy là đủ cho mọi bố trí.

## Regression và phần còn lại

Mã suy luận trước đo có 693 regression PASS. Sau đo sửa riêng tool replay để
nhận diện log gốc dùng baseline hay candidate; thêm regression và chạy
[bốn test replay PASS](evidence/crowd-isolation-20261212-camera-replay-tests.txt).
Không sửa runtime hoặc log trong bước phân tích sau đo; không cộng số unit
test thành số lượt camera. Tool vẫn giữ source nguyên hash.

Chưa có người ngoài gallery nên **FALSE chưa được kiểm chứng webcam**. Nhãn
FALSE đã có kiểm thử giả lập nhưng không thay bằng chứng người thật. Cần
thêm outsider có đồng ý, thử cắt nhau/đổi vị trí/mất mặt, ảnh in và video phát
lại trong mode mới. Chưa đo cử chỉ, quyền sở hữu tay, IP camera, Jetson/SPI.

Chưa báo APCER/BPCER/APNRR/BPNRR cho protocol mixed này; giữ bảng outcome,
non-response và kết quả cuối ở trên. Không gọi một phiên là accuracy chung,
chống giả mạo tuyệt đối hoặc đạt mốc điểm của giảng viên. Chế độ mặc định cũ
vẫn giữ; candidate có script riêng để tiếp tục đánh giá.
