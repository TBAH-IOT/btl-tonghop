# Nội dung bản đưa lên GitHub

Repository chứa toàn bộ mã nguồn dự án đang được quản lý, gồm:

- `src/`: nguồn camera, detector/tracking, nhận diện, PAD/temporal, policy và UI.
- `evaluation/`, `tools/`, `scripts/`: đánh giá, dữ liệu, gallery, replay,
  chạy thử và các công cụ dự án; không thay bằng bytecode hoặc bản biên dịch.
- `web/face-collection/`: Worker backend, frontend HTML/CSS/JavaScript, build
  script và kiểm thử; thư mục có tên `dist/` chứa cả mã frontend dạng văn bản.
- `tests/`, `config/`, tài liệu, báo cáo số liệu và bằng chứng đã chọn trong
  `docs/`; giữ lịch sử commit để xem từng giai đoạn.
- Các checkpoint công khai YuNet, SFace và MiniFASNetV2, kèm manifest SHA-256,
  nguồn và giấy phép. Không có template khuôn mặt của thành viên trong đây.
- [Mã helper ghi video demo nguyên vẹn](../tools/recorded_demo_snapshot/README.md)
  được lấy ra khỏi thư mục output bị ignore, để không bỏ sót mã nguồn.
- [Snapshot mã thử nghiệm/báo cáo ngày 13/12](../tools/experiment_snapshots_20261213/README.md),
  kèm manifest đối chiếu SHA-256 đủ 19 file mã tìm thấy trong output/report.
  Ba script báo cáo và hai HTML chưa có bản trước đó được giữ nguyên byte.
  Các file web/demo trùng đã có bản canonical được ghi rõ đường dẫn.

Những phần sau được giữ cục bộ theo quy định dữ liệu của dự án: ảnh/video
khuôn mặt, gallery/template, bản ghi camera, khóa truy cập, `.env`, nhật ký
riêng tư và gói dữ liệu thu từ thành viên. Không đưa thư mục `.venv/`, cache
hoặc runtime của tiện ích IDE vào repo; đây là phụ thuộc/môi trường cài đặt.

`web/face-collection/dist/server/index.js` là file build tự sinh dạng văn bản
và hiện cũng được quản lý trong Git, cùng `build.mjs`, `worker.mjs` và đầy đủ
frontend. Hai HTML xem dữ liệu dưới `outputs/` cũng có snapshot mã; các file
ảnh/video mà HTML tham chiếu vẫn giữ riêng. Để tạo lại server bundle:

```bash
node web/face-collection/build.mjs
```

Clone từ GitHub không kèm gallery cá nhân, nên cần đăng ký/publish gallery
đã có đồng ý trước khi chạy nhận diện thành viên. Có checkpoint không đồng
nghĩa đã có danh tính đăng ký. Không dùng dữ liệu test làm template.
