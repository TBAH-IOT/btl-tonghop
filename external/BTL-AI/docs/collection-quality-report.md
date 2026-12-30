# Kết quả lọc nguồn ngày 10/12/2026

**Cập nhật sau bước lọc nguồn:** đã đo 80 lượt PAD với riêng P01 trên webcam.
Bảng phân loại sau lọc giữ 74 lượt (19 LIVE, 55 SPOOF), tách sáu UNKNOWN vào
danh sách loại có lý do; log gốc giữ nguyên. Chưa có giả mạo từng passive/temporal
LIVE. Trên đủ 80 lượt: APNRR 8,33%, BPNRR 5%, FPS 19,10. Một lượt ảnh điện thoại
chưa xác minh điều kiện; chưa đủ bằng chứng quy tất cả UNKNOWN cho chói.
[Bảng sau lọc, đối chiếu 80 lượt và giới hạn](pad-solo-test-20261210.md).
Không train PAD hoặc publish gallery. Số liệu lọc nguồn bên dưới là snapshot
trước các lượt webcam, tách riêng khỏi metric PAD mới và pilot lịch sử.

**Giữ Huấn, Hào và Hoàng; tạm bỏ nguồn Nhật Trung khỏi bộ dùng tiếp.** Đã tạo
48 file nguồn E/V được chọn và 120 vector ứng viên SFace, 40/người. File gốc
của cả bốn người vẫn còn. Đây là chọn dữ liệu và đăng ký mẫu ứng viên bằng
encoder pretrained, **chưa train/fine-tune PAD và chưa publish gallery**.

## Dữ liệu và kết quả kiểm tra

Snapshot 130 file đã tải về: 41 enroll, 44 validation, 45 test. Chỉ decode 85 file
E/V, lấy 1810 observation cách nhau ít nhất 700 ms; không decode 45 file T01/T02.
Mọi nhãn nguồn vẫn UNVERIFIED. Bảng dưới thống kê chất lượng ảnh theo gate
YuNet/SFace hiện có, không phải tỷ lệ nhận diện hoặc accuracy PAD.

| Nguồn người quay khai báo | File E/V | Mẫu lấy kiểm tra | Dùng được | LOW_QUALITY | NO_FACE | EXTREME_POSE | Vector giữ sau lọc |
|---|---:|---:|---:|---:|---:|---:|---:|
| xuan_huan |21|440|440|0|0|0|40|
| anh_hao |4|197|187|5|0|5|40|
| van_hoang |23|814|753|45|0|16|40|
| nhat_trung |37|359|46|297|16|0|0|

Nhật Trung: E có 46/274 mẫu dùng được; V có 0/85. Có 284 observation gắn BLUR và
230 gắn LOW_CONFIDENCE; hai cờ có thể đồng thời xuất hiện, không cộng thành
số frame độc lập. Một frame nguồn 1080p có mặt khoảng 377×471 px nhưng blur 20.76
và confidence 0.8915, dưới gate 40 và 0.9. Không kết luận camera hỏng hay chỉ cần
tăng resolution; không hạ ngưỡng để đưa người này vào bộ mới. Nên thu bổ sung
với ánh sáng trước mặt, máy cố định, kiểm nét thực và tắt filter/làm đẹp.

Audit ban đầu có thể chọn 40 vector từ thiểu số frame tốt của Nhật Trung.
Theo yêu cầu mới, bước chọn **nguồn** tiếp theo loại các clip không đạt chất
lượng chung;40 vector đó chỉ còn trong audit riêng tư, không vào bộ được chọn.

Protocol chọn nguồn: ít nhất 80% mẫu/file qua gate hiện có, không MULTI_FACE
hoặc lỗi file; mỗi người còn ít nhất 20 vector từ ít nhất 2 phiên E. Mốc 80% chỉ
là quy tắc lọc nguồn, chưa được hiệu chuẩn như một ngưỡng classifier.
Kết quả giữ 19 file E và 29 file V, gồm 30 video và 18 ảnh; không lấy V bù E.

## Chẩn đoán V và giới hạn

Trên bộ ứng viên bốn người ban đầu, mẫu V dùng được có kết quả đối chiếu nhãn
tự khai: Huấn 181/181, Hào 68/68, Hoàng 336/336. Nhật Trung không có mẫu V qua
gate: 79 LOW_QUALITY và 6 NO_FACE. Giữ tất cả các kết quả này trong báo cáo;
không báo accuracy 100%, không bỏ mẫu không trả lời khỏi phần thống kê.

Đây là frame cùng clip, ít phiên và chưa được nhóm xác nhận danh tính. Không
có outsider để đo false accept. Bộ ba người sau lọc chưa được đánh giá lại như
một cấu hình runtime riêng, không suy số liệu của nó từ bảng đối chiếu trên.

Không có lượt PAD mới nào được thu từ bộ nguồn này. APCER/BPCER/APNRR/BPNRR,
camera FPS và decision latency đều NOT_EVALUATED cho đợt này. 552.20 s là thời
gian xử lý file offline, không phải độ trễ xác thực hoặc FPS webcam. Các metric
pilot lịch sử trong REPORT.md không thay đổi.

## Lỗi đọc WebM đã sửa

WebM báo FPS 1000 và frame count âm. Cách lấy mẫu theo FPS nominal chỉ đọc 2 mẫu
trong một clip 45 s; bản chạy đó đã dừng và giữ dấu vết ABORTED. Đổi duy nhất
logic lấy mẫu file sang timestamp trình chiếu tuần tự, clip tương ứng đọc 63
mẫu. Không resize đầu vào, thay YuNet/SFace/MiniFASNetV2, crop PAD hay ngưỡng.
Timestamp lùi/hỏng/đứng yên báo lỗi. Đây không phải ablation thuật toán PAD.

## Kết quả cục bộ và bước tiếp theo

- `outputs/collection_high_quality_20261210/selection.json`: bộ ba người được
  chọn, lý do loại và provenance. `sources.json` là manifest nguồn E/V;
  `candidate_vectors.npz` có schema review riêng, runtime từ chối đọc như gallery.
- `outputs/collection_review_20261210_v2/review.html`: bảng ảnh để nhóm xem lại;
  JSON kèm theo ghi từng nguồn, pose, timestamp, blur, bbox và kết quả V.
- `outputs/pad_sources_20261210/index.html`: đã chuẩn bị 3 ảnh và 3 video nguồn
  để xem lại, chép vào điện thoại và tạo lượt trình diện PAD. Hào chưa gửi ảnh
  riêng nên ảnh được trích từ frame V đạt gate, lưu timestamp/hash gốc. Ảnh này
  và video cùng nguồn phải được giữ cùng split; không tính thành hai nguồn độc lập.

Bước cần thực hiện tiếp là webcam camera đích **quay lại** ảnh/video đang hiện
trên điện thoại, giấy in thật và người thật theo TEST.md. Chỉ có ảnh/video gốc
không tạo ra nhãn tấn công để train PAD. Giữ test riêng, baseline checkpoint và
policy hiện tại; ghi UNKNOWN/ERROR và non-response đầy đủ trước khi cân nhắc
fine-tune. Chưa có cơ sở tuyên bố đạt chuẩn hoặc đạt mốc điểm của giảng viên.

## Regression và tính toàn vẹn

[640/640 test PASS](evidence/collection-quality-tests.txt), gồm 11 test audit
nguồn, 3 test chọn nguồn và 10 test importer/gallery cũ. Có kiểm không đọc T,
không lấy V làm template, giữ nguồn UNVERIFIED, loại multi-face/lỗi, timestamp
WebM, chống ghi đè, loại người thiếu nguồn tốt và schema không dùng cho runtime.
Đối chiếu hash 14 file model/config/gallery cũ: không đổi. Không tạo gallery
operational `data/processed/team_members.npz`, không xóa nguồn và không sửa kết
quả pilot. Đồng bộ riêng tư vẫn hoạt động.

[Số liệu đã lược dữ liệu riêng tư](evidence/collection-quality-summary.json) ·
[Cách chạy lại](collection-source-review.md).
