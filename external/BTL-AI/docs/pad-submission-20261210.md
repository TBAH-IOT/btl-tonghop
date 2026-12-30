# Hồ sơ nộp phần Face Anti-Spoofing

Đã có báo cáo 80 lượt, bảng binary 74 lượt kèm sáu non-response riêng, hai phiên
demo tách biệt và video minh chứng 66 giây. Bước này chuẩn bị slide và lời dẫn
từ số liệu đã có; không chạy thêm webcam, không train hoặc đổi ngưỡng.

## Thư mục sử dụng

`outputs/pad_submission_20261210/` gồm:

| File | Dùng khi nào |
|---|---|
| `PAD_thuyet_trinh.pptx` | Thuyết trình tám slide; chữ và hình khối có thể chỉnh sửa |
| `PAD_thuyet_trinh.pdf` | Bản PDF tám trang để trình chiếu hoặc xem khi thiếu PowerPoint |
| `PAD_loi_trinh_bay.md` | Lời dẫn theo slide, hướng dẫn mở video và câu hỏi bảo vệ |
| `PAD_demo_4_tinh_huong.mp4` | Bản video có track phụ đề tiếng Việt, không âm thanh, lưu cục bộ |
| `PAD_demo_4_tinh_huong.srt` | Phụ đề rời nếu trình phát cần |
| `PAD_ho_so_khong_video.zip` | Slide, lời dẫn, báo cáo và số liệu; không chứa video khuôn mặt |
| `submission_manifest.json` | Danh sách file và SHA256 để đối chiếu trước khi nộp |

Video được sao chép từ bản đã được người thử đồng ý ghi, không quay hoặc sửa
nhãn mới. Các bản ghi gốc vẫn giữ nguyên. Thư mục này nằm trong `outputs/`
được Git bỏ qua; không đưa toàn bộ thư mục có video lên repository/trang công khai.
Chưa gửi hoặc nộp cho bất kỳ người nhận/dịch vụ nào.

## Kiểm tra trước buổi trình bày

1. Điền tên người trình bày, nhóm/MSSV theo thông tin thật nếu giảng viên yêu
   cầu; bộ hiện tại dùng ID P01, chưa tự điền thông tin chưa được cung cấp.
2. Mở PPTX hoặc PDF và thử chuyển đủ tám trang. Khi đến slide 6, mở MP4 bên
   ngoài slide, bật phụ đề tiếng Việt nếu chưa tự bật; chờ phát hết 66 giây.
3. Giữ video cạnh file slide để có thể mở khi không có mạng. Có thể dùng PDF
   dự phòng; các dữ liệu nguồn không cần tải từ web để trình bày.
4. Dùng [lời dẫn](pad-defense-script-20261210.md); thời lượng gợi ý 4–5 phút
   gồm video. Chú ý giải thích GT là nhãn thật khai trước, PAD/Temporal là dự đoán.
5. Khi nói kết quả, giữ mẫu số: 80 lần thử, 74 binary và sáu UNKNOWN riêng;
   APNRR 8,33%, BPNRR 5%. Một điều kiện ảnh điện thoại chưa xác minh.
6. Bàn giao mã/config/model manifest cho nhóm tích hợp theo
   [API phần FAS](face_anti_spoofing.md); giữ danh tính và quyền ở lớp riêng.

## Tái tạo slide và kiểm tra

Builder chỉ đọc hai JSON công khai đã lược dữ liệu riêng tư, không đọc ảnh mặt:

```bash
.venv/bin/python -m tools.build_pad_presentation --output outputs/pad_slides_new
.venv/bin/python -m unittest tests.unit.test_pad_presentation -v
```

Thư mục output phải mới. Builder xuất PPTX dạng text/shape gốc và PDF từ cùng
nội dung; lưu hash input/output trong `presentation_manifest.json`. Không tạo
bản đồ thị mới từ dữ liệu ngẫu nhiên. Không dùng snapshot demo để báo accuracy
mới hoặc chọn ngưỡng. Bằng chứng build/render và kiểm tra integrity:
[kết quả kiểm tra](evidence/pad-presentation-checks.json) và
[năm regression test của builder](evidence/pad-presentation-tests.txt).

Báo cáo gốc: [80 lượt](pad-solo-test-20261210.md),
[demo không ghi hình](pad-demo-20261210.md),
[phiên quay video](pad-recorded-demo-20261210.md).
Các snapshot và raw log giữ nguyên. Các mốc phần cứng/cử chỉ của đề bài chung
không được xem là đã hoàn thành từ bộ hồ sơ PAD này.
