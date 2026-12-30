# Đề bài gốc

Nguồn: [ảnh đề bài được cung cấp](image.png), lưu nguyên trạng từ `image.png` ở thư mục gốc của dự án. Ảnh gốc là căn cứ khi có khác biệt về cách đọc chữ hoặc diễn giải. Phần sơ đồ ở đáy ảnh bị cắt; không suy đoán các nhãn hoặc dây nối ngoài vùng ảnh nhìn thấy.

## Bản chép nội dung chữ nhìn thấy

Phần dưới chép lại nội dung đề bài, giữ cách viết trong ảnh; các dòng dài được nối lại cho dễ đọc. Các yêu cầu triển khai bổ sung nằm ở mục tiếp theo, không thuộc bản chép này.

> **Nội dung bài tập lớn**
>
> Xây dựng hệ thống điều khiển động cơ bằng cử chỉ + nhận dạng khuôn mặt dựa trên IP camera + Jetson + Bluepill (STM32)
>
> Khung màu đỏ là nội dung của môn AI
>
> Khung màu xanh là nội dung của môn VXL
>
> Mô tả bài toán :
>
> Team members đứng trước camera thực hiện nhận diện khuôn mặt , đúng là Team members thì mới được phép điều khiển động cơ, sai thì sẽ có cảnh báo và ko cho phép điều khiển động cơ
>
> Sau khi qua vòng xác thực bằng khuôn mặt , User A thực hiện thao tác sẽ các kí hiệu trên không để chuỗi hình ảnh mô tả các kí hiệu đó được gửi về Jetson để phân tích xử lý . Nếu đúng với kí hiệu (thầy cho trước các nhóm) thì sẽ gửi chuỗi byte tương ứng (thầy cho trước chuỗi byte tương ứng) gửi về Bluepill qua SPI để xử lý điều khiển động cơ.
>
> Cách tính điểm :
>
> Thực hiện đầy đủ các bước trên phân tích hình ảnh + đẩy được chuỗi byte tương ứng ra đúng các chân dành cho SPI của Jetson - 8 điểm
>
> Xử lý được tình huống face anti spoofing - 9 điểm
>
> Xử lý được tình huống có nhiều người trong 1 khung hình cũng đang có thao tác cử chỉ tay - 10 điểm

## Diễn giải dùng để triển khai và nghiệm thu

Mục này tổng hợp từ ảnh và [AGENTS.md](../../AGENTS.md), không phải lời chép nguyên văn của giảng viên.

| Mốc trong ảnh | Công việc cần chứng minh | Minh chứng dự kiến |
|---|---|---|
| 8 điểm | Nhận diện thành viên, chỉ nhận cử chỉ từ người có quyền, chuyển sang đúng chuỗi byte và phát qua các chân SPI Jetson được chỉ định | Video luồng hoạt động, bảng cử chỉ–byte do thầy cung cấp, log và phép đo tín hiệu SPI thật |
| 9 điểm | Bổ sung xử lý giả mạo khuôn mặt | Các lượt thử người thật, ảnh điện thoại, ảnh giấy và video phát lại; ghi cả lượt vượt qua và bị từ chối |
| 10 điểm | Bổ sung nhiều người cùng khung hình, đồng thời làm cử chỉ | Video và log xác định đúng người sở hữu cử chỉ; người ngoài nhóm không được mượn quyền |

Đây là các mốc công việc theo đề bài, không phải kết luận đã đạt hay cam kết điểm số. Webcam laptop và log giả lập chưa thay thế phép đo SPI trên Jetson.

## Dữ liệu chưa có trong ảnh

- Định nghĩa từng cử chỉ chính thức và trạng thái động cơ tương ứng.
- Chuỗi byte, độ dài gói và thứ tự byte của từng lệnh, kể cả STOP.
- Số chân vật lý, dây nối Jetson–Bluepill và cấu hình SPI.
- Yêu cầu PWM, chiều quay, tốc độ và điều kiện dừng động cơ.
- Model Jetson, phiên bản JetPack và camera IP sẽ dùng.

Các mục này phải chờ tài liệu giảng viên/thiết bị thật. `config/teacher_protocol.yaml` giữ trạng thái `NOT_CONFIGURED` khi chưa có tài liệu; không tạo dữ liệu thay thế rồi coi là giao thức chính thức.
