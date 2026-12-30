# Input crop audit: opt-in, exact tensor và xóa cục bộ

Đã bổ sung sidecar `evaluation/pad_crop_capture.py`. Model, weights, ngưỡng,
quality/crop và policy vận hành không đổi. Không tự thu ảnh người dùng: recorder
chỉ được tạo khi người thử chọn `--save-input-crops` cho **lượt hiện tại**.
Lượt tiếp theo mặc định trở lại không lưu ảnh. Những test dưới dùng tensor
tổng hợp hoặc minh họa công khai trong RAM, không phải phiên webcam của P01.

## Pixel đúng input model

Tap sao chép blob thực nhận tại `net.setInput`, rồi chuyển nguyên blob và tham
số đến network. Hợp đồng giữ float32 NCHW `[1,3,80,80]`, BGR raw0–255. PNG
80×80 chỉ được ghi khi khôi phục lại float32 tensor đúng từng byte/hash; không
clip, round, normalize, RGB-convert hoặc tạo lại crop từ bbox. Đây không phải
ảnh giao diện đã overlay/mirror hoặc full frame.

Input pending bị xóa trước mỗi `pad.check` và khi inference lỗi/quality skip.
Chỉ callback của frame có kết quả thành công, score/label khớp kết quả thật
mới ghép được tensor với dữ liệu số. Các frame NO_FACE/LOW_QUALITY/context
không được gán crop từ frame trước. Lỗi recorder đưa trial về ERROR và giữ
sticky LIVE đã từng xảy ra, không tiếp tục pipeline với ảnh chẩn đoán sai.

Mặc định tối đa20 crop/lượt, cách ≥500 ms, giới hạn cấu trúc tối đa60. Lấy mẫu
theo thời gian và quota, không chọn theo LIVE/SPOOF/gray, GT hoặc score cao/thấp.
Chỉ frame thực sự gọi PAD sau quality/context gate mới có tensor: **tập crop
vẫn thiên lệch theo inference eligibility**, không đo được số ảnh bị gate loại.
Copy và I/O có overhead, được tính trong FPS thực của phiên capture; không
coi crop recording là tăng tốc hoặc so FPS với phiên không capture như chỉ
đổi khoảng cách. Báo cáo khoảng cách tách riêng enabled/disabled.

## Lưu trữ và xóa

Thư mục riêng của run: `crop-captures/crop_<uuid>/`, mode0700; PNG/manifest
mode0600, nằm trong `reports/` bị Git bỏ qua. Manifest ghi consent riêng lượt,
run/trial ID, timestamp, giới hạn mẫu, tensor/PNG hash, raw score/label,
decision và metadata crop; không có embedding hoặc full frame. Không upload.

Lệnh `delete-crops` chỉ nhận capture ID thuộc owned store, không nhận đường
dẫn ảnh tùy ý. File thao tác qua pinned directory FD/O_NOFOLLOW; marker, tên
allowlist, regular-file/hardlink và checksum được kiểm tra. Không dùng rmtree.
Writer/deleter khóa cùng capture; không xóa khi recorder còn hoạt động.
PNG hợp lệ mồ côi sau crash cũng được xử lý trong giới hạn owned directory.

Khi xóa, trạng thái DELETING→DELETED và lịch sử xóa được giữ; gọi lại không
tạo dữ liệu ảnh. CSV/ground truth/UNKNOWN/ERROR và số ảnh đã lưu trong lịch sử
không bị sửa. Đây là unlink file cục bộ, không phải cam kết xóa vật lý SSD hoặc
mọi backup. Báo cáo số không mở PNG hoặc đi theo capture path để đoán trạng thái.

## Regression và giới hạn

[25/25 test PASS](evidence/pad-crop-capture-tests.txt):20 unit và5 integration.
Kiểm tra consent off không tạo store, exact tensor/PNG/hash, score/label phải
khớp inference, quota score-independent, stale pending, writer/close failure,
giữ numeric journal trước ghi ảnh, permissions, idempotent delete, traversal,
symlink/hardlink, SHA sai và đổi đường dẫn giữa thao tác không chạm file ngoài.

Integration YuNet/MiniFASNetV2 CPU thật dùng fixture công khai: capture off/on
cho cùng input giữ nguyên mọi score, raw label, temporal prefix và final;
ảnh nguồn không đổi. Ba PNG tạm thời khôi phục đúng tensor hash, đưa vào net
CPU mới cho score khớp12 chữ số thập phân. Đây là kiểm tra implementation,
không là25 lượt PAD hoặc bằng chứng accuracy.

Hai dependency hook tùy chọn trong runner (`pad_factory`, `audit_capture`)
chỉ phục vụ khởi tạo/tap và cleanup có kiểm soát; khi không bật, đường đi mặc
định giữ nguyên. Backend khác cần chứng minh cùng input contract trước khi
áp dụng tap; chưa benchmark Jetson/IP camera. [Lệnh Ubuntu và audit khoảng cách](pad_score_crop_audit.md).
