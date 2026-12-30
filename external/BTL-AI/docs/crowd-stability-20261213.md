# Bám mặt, chất lượng crop và ba nhãn — 13/12/2026

Đã thêm hướng dẫn crop theo từng ID và chế độ hiển thị kết quả đã ghi nhận.
**Lỗi đổi ID của các mặt nhỏ chưa được giải quyết hoàn toàn.** TRUE đúng Huấn
theo xác nhận của người thử; chưa có ground truth theo từng frame để tuyên bố
mọi ID đều bám đúng người. Chưa nghiệm thu cảnh ba người hoặc bốn người ổn định.

## Ba nhãn và ý nghĩa

Chạy chế độ hiện tại:

```bash
bash scripts/crowd_huan_auto.sh --seconds 60 --webcam-format YUYV
```

- TRUE xanh: khớp thành viên và có kết quả PAD LIVE đã xác nhận. Không yêu cầu
  quay đầu trong chế độ tự động; **không cấp quyền điều khiển**.
- FALSE đỏ: chưa được chấp nhận. Có thể là nonmatch đã xác nhận hoặc chưa đủ
  bằng chứng; không dùng mọi FALSE làm ground truth người ngoài nhóm.
- SPOOF đỏ: có bằng chứng PAD âm đã xác nhận. Không đổi UNKNOWN thành SPOOF.

Nhãn chính giữ **kết quả đã ghi nhận của track**, có chữ `DA GHI NHAN`. Khi
bằng chứng hiện tại không đủ, kết quả cũ vẫn để tham khảo nhưng khung chuyển đỏ,
hiện `TAM KHOA / HIEN TAI: KHONG CHAP NHAN`. Đây không phải giữ LIVE qua lỗi
chất lượng. UNKNOWN/PENDING vẫn nguyên trong log nghiệp vụ. Không dùng nhãn
lịch sử làm tín hiệu xác thực, thống kê accuracy hoặc quyền cho cử chỉ.

Trước khi lần đầu hiện TRUE, lớp UI yêu cầu 500 ms TRUE liên tục từ lõi đã
lọc temporal. Đây là thời gian xác nhận hiển thị, không đổi ngưỡng model. Mất
bằng chứng hiện tại khóa ngay. Bằng chứng SPOOF ghi đè kết quả cũ; mất track,
epoch mới, clock lỗi hoặc khoảng quan sát từ 500 ms xóa bộ nhớ hiển thị. Kết
quả có thể thay đổi khi có bằng chứng mới đáng tin cậy; không khóa TRUE mãi.
Chế độ challenge/authorization cũ không đổi định nghĩa hoặc cách xác thực.

Nhấn **C** để xem đúng vùng crop PAD trên bản sao ảnh hiển thị. Bảng bên cạnh
chỉ rõ `Crop ID X chua mat ID Y`; mặt quá lớn được hướng dẫn lùi ra. Không vẽ
UI vào ảnh suy luận, không đệm/cắt thiếu context để ép chạy model.

## Nguyên nhân đã có bằng chứng

Ở run `20261213T055454-225c8d4d`, Huấn ở ID 2 ACTIVE đủ 1.053 frame, epoch 0,
nhưng vẫn có 431 `INSUFFICIENT_CONTEXT`, 176 `PAD_CROP_OTHER_FACE`. Đây là lỗi
đầu vào/context, không phải mọi lần nhấp nháy đều do đổi ID. Với ảnh cao 480 px
và minimum scale 2, mặt cao hơn 239,5 px không đủ context theo cấu hình; mặt
trong lượt đó có median khoảng 229,46 px. Ngưỡng này không được hạ.

Trong lượt mới `20261213T062249-97b0b5f1`, toàn bộ 221 TRUE thuộc ID 3.
ID 3 ACTIVE liên tục 541 frame từ lúc xuất hiện đến cuối lượt, epoch 0. Vẫn có
229 `PAD_CROP_OTHER_FACE` ở những frame khớp Huấn. Các ID khác có khoảng mất
detection, mặt nhỏ, low confidence, frame edge và thay đổi vị trí. Ví dụ ID 7
mới có bbox khoảng 39×59 px, `SMALL_FACE/LOW_CONFIDENCE`; các lần tạo ID 5/6
có khoảng vắng detection gần vị trí cũ khoảng 4,519 s / 1,422 s. ID là track
hình học, không phải ID danh tính. Người thử xác nhận cùng mặt đã đổi ID;
log bbox chưa đủ để gán mọi lần đổi ID cho đúng người.

Mười ảnh được đồng ý lưu ở `crowd_diagnostic_20261213T061452073138Z` có 21
detection. Hai mặt phía trước rõ; người thứ ba phần lớn bị vai/đầu che trong
ảnh lấy mẫu. Đây là phiên chẩn đoán riêng, không phủ nhận hoặc thay ground
truth của các lượt trước mà người dùng khai ba mặt rõ. Crop audit trên cùng
ảnh: 18 LIVE, 2 LOW_QUALITY, 1 crop chứa mặt khác; thử giảm scale trong giới
hạn 2,7–2,0 không cứu thêm detection nào. **Không triển khai crop candidate.**

## Camera acquisition: đổi một yếu tố mỗi lần

Tất cả dùng cùng model, gallery, quality, threshold và temporal policy.
A→B chỉ đổi YUYV sang MJPG; B→C chỉ đổi kích thước native. Các phiên quay
liên tiếp vẫn có khác biệt tư thế/khả năng nhìn thấy mặt, không phải thử nghiệm
ngẫu nhiên kiểm soát đầy đủ.

| Phiên | Acquisition | Frame | FPS | Frame ≥3 detection | Frame ≥3 detection có TRUE | Huấn TRUE/UNKNOWN/không current match |
|---|---|---:|---:|---:|---:|---:|
| A | 640×480 YUYV | 323 | 10,763 | 202 | 120 | 228 / 85 / 10 |
| B | 640×480 MJPG | 356 | 11,856 | 77 | 0 | 270 / 59 / 27 |
| C | 1280×720 MJPG | 484 | 8,064 | 335 | 193 | 332 / 148 / 4 |
| Hướng dẫn crop | 640×480 YUYV | 732 | 12,179 | 256 | 32 | 164 / 169 / 399 |
| Đổi vị trí đứng | 640×480 YUYV | 694 | 11,564 | 31 | 28 | 619 / 24 / 51 |
| UI ba nhãn, 45 s | 640×480 YUYV | 545 | 12,076 | 329 | 76 | 221 / 274 / 50 |

Không dòng nào có frame đồng thời một TRUE và hai FALSE từ lõi. Mẫu số
UNKNOWN/no-match không bị xóa. Dòng cuối có sáu frame detector trả bốn mặt;
không suy ra có bốn người thật. Người thử xác nhận TRUE đúng Huấn và ba mặt
nhìn rõ ở lượt cuối; đây là tự báo cáo, không có video để đối chứng từng frame.

Native HD không được chọn mặc định: pipeline p50/p95 lên 94,658/113,765 ms,
FPS giảm; có 59 gray-zone ở những frame khớp Huấn. Lượt A có pipeline
66,252/84,493 ms. MJPG B ổn hơn nhưng không có TRUE khi detector thấy ba mặt,
nên không dùng nó làm bằng chứng đã sửa cảnh đông người.

Đã sửa metadata driver: đọc width/height/FPS sau khi set toàn bộ vì đàm phán
width và height phụ thuộc nhau. `--webcam-format` chỉ dùng cho webcam, chọn
FOURCC trước kích thước; driver từ chối/báo sai format thì dừng và đóng camera.
Adapter vẫn trả BGR như cũ; config HD là candidate riêng, không đổi launcher.

## Ablation hiển thị trên cùng log

Replay từng frame theo timestamp gốc, không inference lại, không sửa log.
Số lần đổi nhãn chính được đếm trên hai quan sát liên tiếp cùng ID và epoch:

| Log | Chỉ gộp nhãn từ chối thành FALSE | Thêm xác nhận TRUE 500 ms | Thêm kết quả đã ghi nhận |
|---|---:|---:|---:|
| A | 15 | 11 | 1 |
| B | 3 | 3 | 1 |
| C | 50 | 14 | 1 |
| Hướng dẫn crop | 18 | 10 | 1 |
| Đổi vị trí | 15 | 11 | 1 |
| UI 45 s | 25 | 13 | 1 |

Đây là ổn định **cách trình bày**, không phải tăng độ chính xác. Ví dụ lượt
45 s: lõi có TRUE 221 quan sát track; UI xác nhận hiện tại còn 162. Nhãn TRUE
đã ghi nhận xuất hiện 429 lần, trong đó **267 lần đang tạm khóa**. Không gọi
429 là 429 accepted LIVE. Cả bảy log replay có thêm current TRUE ngoài lõi: 0.

Log cũ đã đối chiếu người thật và ảnh điện thoại
`20261212T063048-c2d66fb5` được dùng kiểm tra hồi quy hiển thị: ảnh ID 2 không
được tạo TRUE mới. Đây là replay số liệu của nguồn đã dùng, không là phép thử
giả mạo mới. Không báo APCER/BPCER/APNRR/BPNRR hoặc FAR mới từ các frame này.

## Kiểm tra bám ID

Replay cùng bbox/timestamp với cửa sổ phục hồi 500/1.000/1.500 ms, giữ IoU và
điều kiện mơ hồ. Baseline 500 ms tái hiện chính xác ID/epoch/bbox/status của
sáu log. Số ID lần lượt:

| Log | 500 ms | 1.000 ms | 1.500 ms |
|---|---:|---:|---:|
| A | 7 | 8 | 8 |
| B | 5 | 5 | 5 |
| C | 5 | 5 | 5 |
| Hướng dẫn crop | 10 | 9 | 8 |
| Đổi vị trí | 6 | 6 | 6 |
| UI 45 s | 11 | 10 | 9 |

Chưa có annotated ID-switch để chứng minh các ghép lại đúng người; tăng cửa
sổ không giải quyết nhất quán và có thể tăng cạnh tranh ghép bbox. Vì vậy
**không triển khai cửa sổ dài hơn**. Mọi lần phục hồi trong replay đều có
epoch mới, không mang quyền cũ sang người xuất hiện lại.

Đợt được đồng ý chụp theo sự kiện tại
`logs/private/crowd_diagnostic_20261213T063115722886Z`: 418 frame trong giới
hạn 20 giây, 10 ảnh. Hai detection ở đủ 418 frame, ID 1/2 liên tục; không phát
sinh ID mới sau khởi tạo nên ảnh đều lấy theo lịch dự phòng. Người thứ ba bị
che phía sau trong ảnh; **chưa tái hiện được lỗi ID 7/8 trong đợt này**. Không
coi hai ID ổn định là nghiệm thu ba người. Không chụp quá số lượng đã đồng ý.

## Hồi quy và giới hạn bàn giao

**738 regression PASS** trong 11,216 giây. Có kiểm thử mất chất lượng thu hồi current TRUE ngay, SPOOF không bị
ghi đè bằng positive mới cùng track, mất track/epoch cũ không mang kết quả cũ,
đồng hồ lỗi, nhãn theo từng mặt, màu/chữ lịch sử và trạng thái khóa riêng,
crop chứa mặt chất lượng thấp, ảnh raw không bị vẽ, format driver lỗi đóng
camera, replay giữ mẫu số và capture sự kiện vẫn tối đa 10 ảnh/20 giây.
Số kiểm thử và kết quả cuối nằm trong [test log](evidence/crowd-stability-20261213-tests.txt).

Giữ nguyên hash 12 tệp được bảo vệ, gồm checkpoint, cấu hình PAD gốc, gallery
cũ và CSV bộ 80 trial. Không train, đổi threshold, đổi preprocessing hoặc
loại UNKNOWN/ERROR. Sáu lượt webcam chỉ lưu số liệu; hai đợt chẩn đoán mới
có đồng ý riêng, lưu cục bộ quyền 0600 và có lệnh xóa PNG. Không upload.

[JSON số liệu, hash và giới hạn](evidence/crowd-stability-20261213-summary.json).
Tái tạo thống kê nhãn/UI trên đường dẫn output mới:

```bash
.venv/bin/python -m tools.audit_crowd_label_stability \
  logs/private/20261213T062249-97b0b5f1.jsonl --output /tmp/crowd_stability_new.json
```

Các việc còn lại: tái hiện ba mặt **không bị che và đủ kích thước** trong
log/ảnh đồng bộ; đánh dấu ID-switch trước khi chọn appearance/motion tracker;
đánh giá lại ảnh in/ảnh điện thoại/video trên bản thay tracking hoặc camera
mới. Chưa chứng minh ID bám mãi qua che khuất, đổi chỗ hoặc ra/vào hình.

## Lượt đối chiếu 30 giây cuối

Run `20261213T063645-74982871` đo 305 frame, 10,130 FPS. Người thử xác nhận
TRUE đúng Huấn; chỉ ba người thật, không ảnh/điện thoại. ID 1 ACTIVE đủ 305
frame, có 204 TRUE. Các ID nhỏ 3/5/6/7 còn SMALL_FACE/LOW_CONFIDENCE; detector
trả bốn mặt ở 103 frame dù khai ba người, chưa có ảnh đồng bộ để gán đúng mặt
thừa. Không có frame đồng thời một TRUE và hai FALSE từ lõi. Giữ nguyên log
và số liệu, chưa kết luận đã sửa lỗi bám ID của mọi người.
