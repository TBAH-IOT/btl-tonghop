# Mã AI đã đồng bộ — 30/12/2026

Nguồn: https://github.com/Qoquetoi666666/BTL-AI.
Mã nằm trực tiếp ở `external/BTL-AI`, bao gồm nguồn, script, cấu hình, model
công khai và giấy phép, kiểm thử, web và tài liệu. `BTL_AI_SOURCE.json` ghi
commit nguồn, SHA-256 và kích thước từng file. Không dùng liên kết thay cho
mã; không ghi đè phần airwrite/SPI/firmware đang có ở repo này.

## Chạy với gallery của máy

Bản chép không chứa gallery/template hoặc ảnh/video cá nhân. Nếu máy đã có
`external/BTL-AI/data/processed/...`, giữ dữ liệu cục bộ đó. Máy mới cần nhận
gallery qua kênh riêng được phép hoặc đăng ký bằng công cụ của BTL-AI; đặt
`face.gallery` trong `config/system.json` tới file `members.npz` phù hợp với
`face.config`. Khi chưa có gallery, xác thực phải báo thiếu dữ liệu và không
cấp quyền. `--face off` chỉ là thử phần viết chữ, SPI thật vẫn bị chặn.

`setup.sh` và `CAI_DAT.bat` nhận ra nguồn face đã có nên không clone đè nó.
Phần airwrite và model MediaPipe vẫn theo quy trình setup hiện có. Không sửa
mã byte, chân SPI, threshold hay checkpoint khi đồng bộ.

## Biên xác thực

`tonghop.face_gate` tiếp tục dùng verdict hiện tại từ `classify_frame`.
Kết quả lịch sử `DA GHI NHAN` trong UI của BTL-AI không làm người điều khiển
được xác thực. UNKNOWN/ERROR và mất bằng chứng vẫn được xử lý theo policy
hiện có; không dùng màu/nhãn lịch sử làm quyền toàn cục.

Kiểm thử ghép dùng mock và log/model đã có để kiểm tra tương thích. Không
được dùng kết quả đó thay benchmark webcam/Jetson/RTSP hoặc đo SPI thật.
Xem `AI_SYNC_CHECKS.json` cho số liệu kiểm tra đợt đồng bộ.
