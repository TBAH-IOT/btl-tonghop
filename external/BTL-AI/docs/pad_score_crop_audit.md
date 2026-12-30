# Audit score và input PAD theo khoảng cách

Phạm vi là **chẩn đoán/validation của P01**, không phải test accuracy chính thức.
Audit giữ cùng model, ngưỡng, crop, chất lượng và profile `temporal_negative_latch`;
chỉ đổi khoảng cách khai báo 60/80/100 cm, góc chính diện 0, ánh sáng normal.
Không đổi thuật toán để buộc kết quả LIVE/SPOOF. Dữ liệu có thể dùng asset đã
thử, nên không được freeze hoặc chuyển thành dữ liệu held-out official.

Dataset version: `pad_score_crop_distance_v1`. Mỗi run có ID riêng, manifest và
fingerprint cố định. Xem [kết quả phân tích 143 frame](pad-score-crop-findings.md),
[kiểm chứng input capture](pad-input-capture-report.md) và
[báo cáo tổng hợp](pad-score-crop-audit-report.md).

## Kế hoạch 36 lượt

Bốn loại LIVE, PRINT, PHONE_PHOTO, REPLAY_VIDEO × ba khoảng cách × ba lần lặp.
Một lượt có 8 giây đo, countdown mặc định 8 giây. Thứ tự trong từng loại trình
diện được lên kế hoạch trước:

| Lần lặp | Thứ tự khoảng cách, cm |
|---|---|
| 1 | 60 → 80 → 100 |
| 2 | 80 → 100 → 60 |
| 3 | 100 → 60 → 80 |

Giữ nguyên ảnh/video/bản in trong cùng loại, kích thước ảnh trên điện thoại,
độ sáng màn hình và ánh sáng xung quanh. Đo khoảng cách từ webcam đến mặt thật
hoặc mặt phẳng trình diện; giá trị trong manifest do người thử bố trí, không
phải ước lượng tự động của camera. Khi thử replay, PLAY liên tục, mặt thật ngoài
khung; không coi video gốc người thật trên đĩa là đầu vào SPOOF.

Thứ tự xoay giúp giảm ảnh hưởng thời gian nhưng không chứng minh quan hệ nhân
quả; một P01 và cùng asset vẫn có tương quan. Chỉ có print/photo/video hiện có
cũng đủ chạy chẩn đoán này, không cần mua thiết bị hoặc thêm người.

## Input crop được lưu khi nào

Mặc định **không lưu ảnh**. Flag `--save-input-crops` là đồng ý riêng cho **lượt
đang chạy**, không bật ghi hình cho các lượt sau. Bộ ghi tap đúng tensor model
nhận: float32 `[1,3,80,80]`, BGR raw 0–255 sau crop/resize, trước `setInput` của
network. PNG 80×80 phải khôi phục được tensor và khớp hash; không dùng ảnh giao
diện đã vẽ/mirror hoặc crop vẽ lại để giả là input đã chấm.

Giới hạn mặc định tối đa 20 crop/lượt, cách ≥500 ms; cửa sổ 8 giây thường bị
giới hạn bởi khoảng lấy mẫu trước khi đạt cap. Lưu mọi kết quả đủ điều kiện lấy
mẫu, không chỉ score thấp/SPOOF hoặc LIVE. Tuy vậy, chỉ frame đã qua quality và
context để thực sự gọi model mới có input 80×80: **đây vẫn là selection bias theo
inference eligibility**, không thể dùng tập crop để đo quality recovery.

Frame bị NO_FACE, LOW_QUALITY hoặc INSUFFICIENT_CONTEXT giữ log số/lý do; không
được gán crop frame trước hoặc tạo score giả. Copy/tap và ghi PNG có thể ảnh
hưởng timing/gap/FPS; bật capture không đổi cấu hình inference nhưng vẫn phải
nêu overhead quan sát khi so hiệu năng.

Crop/index ở máy cục bộ, Git bỏ qua, thư mục 0700/file 0600; không upload ảnh
mặt. Metadata `score_crop_capture` giữ consent, capture_id, cap/interval và số
ảnh đã lưu tại cuối lượt. Số này là lịch sử và không trở về 0 sau khi xóa ảnh.

## Chạy trên Ubuntu

Chạy từ thư mục dự án. Những lệnh dưới là giao diện audit riêng; không thay đổi
CLI `eval_pad.sh` hay CSV/báo cáo pilot cũ. Khi thư mục output đã có, chọn tên
mới thay vì ghi đè manifest.

Tạo kế hoạch, chưa mở webcam:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/pad_audit.sh" plan-distance --output reports/pad_distance_audit_1 --repeats 3 --seconds 8
```

Đọc lượt được chọn trong manifest, bố trí đúng điều kiện rồi chạy một lượt.
Lệnh đầu tiên mặc định chỉ lưu dữ liệu số, không lưu ảnh:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/pad_audit.sh" trial --run-dir reports/pad_distance_audit_1 --trial-id T01_P01_D060_001 --countdown 8
```

Chỉ khi chủ động đồng ý lưu crop, thêm `--save-input-crops` vào lệnh của lượt đó.
Chạy lượt kế tiếp bằng cùng CLI, có thể bỏ `--trial-id` để theo manifest. Đồng
ý lưu crop phải chọn lại ở từng lượt. Không xóa lần lỗi để tạo kết quả đẹp.

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/pad_audit.sh" trial --run-dir reports/pad_distance_audit_1 --countdown 8
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/pad_audit.sh" report --run-dir reports/pad_distance_audit_1
```

Nếu chương trình bị kill/gián đoạn, giữ ERROR gốc qua recovery trước khi thử lại.
Retry có ID mới và liên kết lượt cũ, không bù một planned ID khác:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/pad_audit.sh" recover --run-dir reports/pad_distance_audit_1
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/pad_audit.sh" trial --run-dir reports/pad_distance_audit_1 --repeat-of T01_P01_D060_001 --countdown 8
```

Đối chiếu log temporal đã có, không dựng lại pixel thiếu:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/pad_audit.sh" correlate --run-dir reports/pad_temporal_validation_1 --trial-id T01_P01_001 --output reports/pad_score_correlation_1
```

## Đọc báo cáo

`distance_report.json` và `DISTANCE_REPORT.md` được tính lại từ trial/frame CSV.
Kết quả có scope `VALIDATION_NOT_OFFICIAL`; run rỗng là NOT_EVALUATED, thử một
phần là PARTIAL, đủ planned ID là COMPLETED **kể cả lỗi**, không phải đạt accuracy.

- Tách mọi attempt khỏi planned-only; giữ UNKNOWN/NO_FACE/ERROR và retry.
- Nhóm theo khoảng cách/loại trình diện; đếm số frame chấm PAD, quality/context
  skips, confidence/blur, kích thước mặt gốc và crop scale có hiệu lực.
- Phân biệt raw PAD với quyết định temporal và sticky LIVE; score không là xác
  suất đã hiệu chỉnh. Frame/crop không là trial độc lập.
- Timing riêng inference, detection/PAD pipeline, decision và cửa sổ đo; FPS
  dùng tổng frame/thời gian thực, không lấy trung bình FPS trial hoặc mượn số
  replay offline. Thiếu mẫu/tử số là N/A, không tự điền 0%.
- `by_distance_type_capture` tách capture enabled/disabled theo từng khoảng
  cách/loại. Nếu một nhóm có cả hai, báo MIXED_CAPTURE_MODE; chỉ so timing giữa
  các lượt cùng chế độ, vì ghi crop làm thêm I/O chứ không chỉ đổi khoảng cách.
  Opt-in vẫn do người dùng chọn từng lượt, không tự ép consent theo manifest.
- APCER/BPCER nếu xuất trong JSON chỉ là thống kê chẩn đoán có mẫu số rõ, không
  gọi là accuracy official hay bằng chứng đạt chuẩn ISO/điểm môn học.

Báo cáo chỉ đọc metadata, không mở PNG hoặc tự đi theo đường dẫn capture. Nó
ghi `frames_saved_historical`; trạng thái ảnh còn/xóa lấy từ audit của capture
store, không suy ra từ số lịch sử. Dữ liệu số vẫn giữ nguyên sau khi xóa crop.

## Xóa crop sau chẩn đoán

Lấy `capture_id` thật từ metadata, thay chuỗi mẫu trong lệnh sau. Thao tác chỉ
xóa ảnh thuộc capture store của lượt/run đó; không xóa CSV, manifest thử nghiệm,
báo cáo hoặc asset gốc. Store phải kiểm tra marker/ID và từ chối symlink/đường
dẫn ngoài quyền sở hữu; giữ lại trạng thái DELETED, số file đã xóa và audit số.

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/pad_audit.sh" delete-crops --run-dir reports/pad_distance_audit_1 --capture-id "THAY_BANG_CAPTURE_ID_THUC"
```

Đây là xóa file cục bộ; không hứa xóa vật lý mọi bản sao SSD/cache/backup. Không
tự bật lưu ảnh để có thể trình diễn chức năng xóa.

## Trạng thái kiểm chứng

Module audit có **17/17 unit test PASS** bằng metadata EXAMPLE_ONLY: manifest
36 lượt/thứ tự xoay, runtime fingerprint, điều kiện bất biến, nonpromotable,
retry/error, non-response không thành score 0, báo cáo tái tính/private và không
mở ảnh, tách timing khi trộn chế độ capture và bảo vệ CSV khỏi output liên kết.
CLI có thêm 11 test; capture có
20 unit test và 5 integration test, gồm model CPU thật trên fixture công khai.
Toàn bộ **580/580 regression PASS**; [log](evidence/pad-score-crop-audit-tests.txt).
Đây là kiểm chứng phần mềm, không là số lượt PAD của người thử. Kế hoạch có
36 lượt, chưa có lượt khoảng cách mới hoặc ảnh webcam người dùng được thu trong
nhiệm vụ này; số liệu sẽ xuất riêng sau từng lượt, không công bố accuracy chính thức.
