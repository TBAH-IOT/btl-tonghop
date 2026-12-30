# Mã thử nghiệm nằm trong output/report — bản nguyên vẹn

Đợt rà soát ngày 13/12/2026 tìm thấy 19 file mã Python/shell/JavaScript/
TypeScript/HTML/CSS trong các thư mục dữ liệu bị ignore. Các file trùng byte
với mã đã quản lý được đối chiếu trong [manifest](manifest.json); những mã
chưa có bản trong Git được giữ nguyên tại đây theo đường dẫn nguồn. Bundle
server dạng văn bản cũng được đưa vào `web/face-collection/dist/server/index.js`.

Ba script Python tạo báo cáo vẫn giữ nguyên byte, bao gồm cách tính mẫu số,
UNKNOWN/ERROR, phép lọc có khai báo và đường dẫn nguồn. Đây là snapshot của
thử nghiệm đã có; không tự sửa kết quả hoặc chạy lại khi import. Một số script
thực thi ở top level, dùng `__file__` hoặc cwd để tìm dữ liệu riêng tư; chỉ chạy
trong bản sao môi trường/đường dẫn gốc đã kiểm tra, không dùng làm entrypoint
mới của chương trình nhóm. Có thể đối chiếu SHA-256 trước khi phục dựng.

Hai HTML là mã xem dữ liệu, chỉ chứa liên kết tương đối. Ảnh/video được liên
kết không được đóng gói. Gallery, ảnh/video thật, khóa và log riêng tư vẫn ở
máy theo cam kết thu dữ liệu. `.venv`, cache, runtime IDE và phụ thuộc cài đặt
không thuộc mã dự án tự viết cần sao chép.
