# Kế hoạch kiểm thử

Đây là kế hoạch, chưa phải báo cáo kết quả. Trạng thái và bằng chứng đã thu được nằm trong [progress.md](progress.md). Định nghĩa kịch bản gốc nằm ở mục 8 của [AGENTS.md](../AGENTS.md).

## Tách loại bằng chứng

| Loại kiểm thử | Có thể chứng minh | Không chứng minh được |
|---|---|---|
| Unit test dùng camera/đồng hồ giả | Luồng đọc/đóng tài nguyên, xử lý cấu hình và lỗi, phép tính baseline với dữ liệu biết trước | Webcam thật hoạt động, FPS thực, nhận diện người hoặc đạt mốc điểm |
| Smoke test môi trường | Phiên bản thư viện, có/không có thiết bị camera trong môi trường chạy, ứng dụng xử lý lỗi dễ hiểu | Độ ổn định webcam thật khi không có thiết bị |
| Thử webcam thủ công | Camera thật mở được, hình ảnh và baseline quan sát tại cấu hình cụ thể | Độ chính xác AI hoặc tín hiệu SPI |
| Thử kịch bản AI/phần cứng tương lai | Chỉ số/đầu ra của đúng kịch bản đã chạy và có bằng chứng | Kết quả ngoài điều kiện/tập thử đã đo |

Pass unit test không đóng cổng nghiệm thu webcam. Khi môi trường trợ lý không thấy `/dev/video*`, ghi trạng thái chưa kiểm chứng camera thật và chạy thử trên laptop có webcam trước khi sang Giai đoạn 1.

## Nghiệm thu webcam Giai đoạn 0

Chuẩn bị: laptop có webcam khả dụng, Python và phụ thuộc theo README, thư mục log có thể ghi, ứng dụng khác đã nhường camera. Ghi lại hệ điều hành, Python/OpenCV, CPU/GPU nếu phát hiện được, camera ID, cấu hình yêu cầu và thời gian phiên thử. Không cần Jetson, IP camera hoặc STM32.

| ID | Thao tác | Kết quả cần quan sát | Bằng chứng |
|---|---|---|---|
| W00 | Chạy kiểm tra môi trường theo README | Báo các thành phần có/thiếu, không tự coi camera có sẵn chỉ vì thư viện đã cài | Đầu ra kiểm tra môi trường |
| W01 | Khởi động ứng dụng với camera ID đúng | Cửa sổ hiển thị hình thật; trạng thái khóa/chưa xác thực; không có lệnh điều khiển | Ảnh chụp/clip màn hình và log phiên |
| W02 | Chạy liên tục ít nhất 60 giây, di chuyển trong khung và thay đổi ánh sáng thông thường | Không treo; khung hình được cập nhật; ghi nhận hiện tượng mất hình nếu có | Thời lượng, frame hợp lệ, FPS và độ phân giải thực nhận |
| W03 | Chạy benchmark webcam không có model theo README | Log có cấu hình yêu cầu và kết quả thực nhận; mẫu số/thời gian đo rõ ràng | File benchmark gốc |
| W04 | Thoát bằng phím được hướng dẫn; chạy lại | Cửa sổ đóng, camera được giải phóng; lần mở tiếp theo hoạt động | Ghi kết quả hai lần chạy |
| W05 | Chọn một camera ID không tồn tại | Báo lỗi mở camera, kết thúc có kiểm soát, không báo thành công hoặc cấp quyền | Log lỗi |
| W06 | Ngắt hoặc làm camera mất khả dụng trong lúc đang đọc nếu thiết bị cho phép | Lỗi đọc được báo; tài nguyên được đóng; không có đầu ra lệnh | Log và mô tả thao tác |
| W07 | Thử môi trường không có màn hình hoặc chế độ không hiển thị nếu được hỗ trợ | Hành vi đúng theo hướng dẫn, lỗi thiếu GUI dễ hiểu hoặc benchmark headless chạy được | Lệnh và log |

Mốc 60 giây là cửa kiểm tra ổn định ban đầu của dự án, không phải chỉ tiêu FPS do giảng viên quy định. Không điền FPS mục tiêu tùy ý; lưu giá trị đo thực tế làm baseline để so với các giai đoạn có model.

Giai đoạn 0 chỉ đóng khi W01–W05 có kết quả thực tế cùng log và lỗi đã biết; ghi rõ W06/W07 không áp dụng hoặc chưa chạy nếu môi trường không hỗ trợ. Thử lại phần liên quan sau khi sửa lỗi. Lưu phiên bản mã/commit của lần chạy; không sửa AGENTS.md để tự đánh dấu đạt.

## Unit test Giai đoạn 0

Bộ test tự động nên dùng nguồn capture giả, không bắt buộc webcam/GPU/GUI. Kiểm tra đường đọc thành công, hết/không có frame, mở camera thất bại, đóng tài nguyên khi có lỗi hoặc người dùng thoát, cấu hình không hợp lệ và phép tổng hợp baseline. Kết quả test tự động do người triển khai cập nhật sau khi chạy, không điền sẵn số pass trong tài liệu này.

## Kiểm thử AI và phần cứng ở các giai đoạn sau

Các ca sau **chưa thực hiện trong Giai đoạn 0**. Giữ nguyên ID để đối chiếu AGENTS.md; đọc đầy đủ kỳ vọng ở tài liệu gốc trước khi nghiệm thu.

| Nhóm ID | Tình huống | Thời điểm |
|---|---|---|
| F01–F03 | Thành viên thật sau xác thực; từng outsider phải UNKNOWN/LOCKED | Sau Giai đoạn 2–4 |
| F04–F07 | Ba người, thành viên phía sau, che mặt, người lạ gần camera | Giai đoạn 1–4; kết luận quyền chỉ sau khi đủ mô-đun |
| F08–F10 | Ảnh điện thoại, giấy in, video phát lại | Giai đoạn 3 |
| F11–F12 | Challenge ngẫu nhiên hợp lệ và chưa thực hiện challenge | Giai đoạn 3–4 |
| G01–G02 | Cử chỉ thành viên đã xác thực và cử chỉ outsider | Giai đoạn 5–6 |
| G03–G06 | Outsider làm cử chỉ cạnh member; nhiều người cùng làm; chéo người/tay | Giai đoạn 5–6 |
| S01 | Log byte mô phỏng khi có mapping chính thức, chặn khi NOT_CONFIGURED | Giai đoạn 6 |
| S02 | Byte thật ở đúng chân SPI Jetson được chỉ định | Giai đoạn 7 |
| S03 | Mất camera/track, hết hạn, lỗi kết nối → khóa và trạng thái an toàn | Thử theo từng giai đoạn; thử phần cứng lại ở 7–8 |
| S04 | SPI → STM32 → PWM/động cơ | Giai đoạn 8 |

Mỗi lần thử thực tế ghi: `test_id`, `session_id`, ngày/giờ, cấu hình và phiên bản model/mã, subject ID, nhãn thật/giả, số người, chủ thể cử chỉ, kết quả kỳ vọng, kết quả thực tế, độ trễ nếu có, pass/fail và đường dẫn log/video. Dòng biểu mẫu không được tính là lượt thử.

Khi đủ mô-đun, báo cáo riêng nhận diện đúng, từ chối nhầm, cấp quyền nhầm, PAD theo từng loại tấn công, gán chủ thể cử chỉ, FPS và latency. Mọi tỷ lệ cần tử số/mẫu số và điều kiện thử; không báo FAR bằng 0 trong thực tế từ một tập negative nhỏ. Baseline đọc webcam, thời gian inference và độ trễ cuối–cuối là các phép đo khác nhau.
