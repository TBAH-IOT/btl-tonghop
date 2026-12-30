# Giai đoạn 1 — Phát hiện và theo dõi nhiều khuôn mặt

Bước này dùng webcam laptop để phát hiện các mặt quan sát được và gán `track_id` tạm thời theo thời gian. **Mọi khuôn mặt vẫn là `UNKNOWN`, quyền luôn `LOCKED`, quyết định luôn `DENY`.** Chưa có đăng ký thành viên, nhận diện danh tính, chống giả mạo, cử chỉ hoặc điều khiển phần cứng.

`UNKNOWN` ở bước này có nghĩa là chưa xác định danh tính. Nhãn này không chứng minh người xuất hiện là người ngoài nhóm: hệ thống chưa có template đăng ký hoặc bộ nhận diện thành viên.

## Chạy trên laptop

Sau khi đã cài môi trường và model theo [README](../README.md), chạy từ thư mục dự án:

```bash
bash scripts/run.sh faces --seconds 60
```

Hoặc dùng đường dẫn đầy đủ từ terminal ở thư mục bất kỳ:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/run.sh" faces --seconds 60
```

Ứng dụng dùng `config/faces.yaml`. Đặt đúng `camera.device` nếu webcam không dùng ID `0`. Quan sát số mặt, bbox, ID, chất lượng và trạng thái khóa trong cửa sổ hiển thị.

Để đo phiên chạy có phát hiện mặt/tracking mà không mở cửa sổ:

```bash
bash scripts/run.sh faces --seconds 60 --headless
```

Chế độ `--headless` vẫn đọc webcam thật và chạy AI; không thay camera bằng dữ liệu giả. FPS phiên này bao gồm đường xử lý đang chạy, khác baseline đọc webcam Giai đoạn 0 và khác phiên có hiển thị. Ghi rõ chế độ, cấu hình, máy và thời lượng khi so sánh; không lấy FPS của model do upstream công bố làm FPS laptop.

## Model và cấu hình

Model là **YuNet `face_detection_yunet_2023mar.onnx`**, ghim từ OpenCV Zoo tại commit `48b10fa505aeb51fbd127fc60a5c660040e823b7`, giấy phép MIT. Nguồn, URL bất biến, dung lượng và SHA256 nằm trong [manifest](../models/public_models/manifest.json); giấy phép upstream nằm tại [LICENSE đã ghim](https://raw.githubusercontent.com/opencv/opencv_zoo/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/face_detection_yunet/LICENSE). [README chính thức](https://raw.githubusercontent.com/opencv/opencv_zoo/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/face_detection_yunet/README.md) mô tả đây là bộ phát hiện mặt; không phải bộ xác thực người thật hoặc nhận dạng thành viên.

Các ngưỡng detection/NMS, kích thước mặt, độ nét, confidence chất lượng và IoU/độ mơ hồ của tracking được quản lý tại [config/faces.yaml](../config/faces.yaml). Đây là ngưỡng khởi đầu cần kiểm tra trên webcam thật; chưa được hiệu chỉnh bằng tập thực nghiệm của nhóm. Khi sửa ngưỡng, giữ cấu hình đi cùng log để có thể chạy lại.

Phát hiện mặt không có nghĩa phát hiện chắc chắn mọi người. Mặt quá nhỏ, mờ, lệch góc hoặc bị che có thể không được detector trả về. Nếu có detection nhưng chất lượng chưa đủ, hiển thị `UNCERTAIN` cùng lý do như `SMALL_FACE`, `BLUR`, `LOW_CONFIDENCE` hoặc `FRAME_EDGE`. Khi không còn nhìn thấy mặt, không tạo bbox hoặc danh tính bằng suy đoán.

`quality_status=GOOD` chỉ nghĩa các kiểm tra chất lượng ảnh hiện có không đánh dấu vấn đề. Nó không chứng minh mặt thuộc `member_001`, không chứng minh `LIVE`, và không cấp quyền.

## Cách hiểu ID và giới hạn tracking

Tracker dùng độ chồng lấn bbox (**IoU**) giữa các frame, theo hướng bảo thủ; chưa dùng embedding hoặc đặc trưng ngoại hình. `track_id` chỉ là ID của chuỗi quan sát hình học, không phải ID thành viên.

- Khi có một cặp khớp hình học rõ ràng và liên tục, tracker có thể giữ ID.
- Khi mất detection ngắn, có thể phục hồi **ID hiển thị** trong tối đa 300 ms từ lần thấy cuối, IoU ít nhất 0.5 và khớp duy nhất hai chiều. Lần phục hồi có `REACQUIRED/UNCERTAIN`. Quá hạn, vị trí không khớp hoặc mơ hồ thì cấp ID mới.
- `continuity_epoch` tăng ngay lần đầu mất dấu, không tăng lặp mỗi frame trống. Phục hồi giữ epoch mới. Mọi xác thực về sau phải dùng `(track_id, continuity_epoch)` và kiểm tra lại sau mất dấu; không kế thừa danh tính/quyền vì ID hiển thị giống nhau.
- Track đã tham gia ghép mơ hồ không được phục hồi sau mất dấu. Track mất giữ tối đa 500 ms để hiển thị; bbox cũ không chứng minh người vẫn đang được quan sát.
- Khi có nhiều cách khớp cạnh tranh/mơ hồ, tạo ID mới và đánh dấu `UNCERTAIN` thay vì khẳng định đã giữ đúng người.
- Quyền luôn khóa, kể cả mặt nét, bbox ổn định hoặc ID được giữ qua nhiều frame.

**BBox hình học không ngăn được mọi trường hợp đổi ID giữa người.** Nếu hai người hoán đổi hoàn toàn vị trí giữa hai frame, quan sát hình học có thể trông như hai bbox không đổi; tracker chưa có đặc trưng ngoại hình để phát hiện chắc chắn tình huống đó. Di chuyển nhanh, giao nhau hoặc che khuất cũng có thể làm đổi ID. Cần ghi nhận giới hạn và ca lỗi thực tế; không dùng tính liên tục IoU làm bằng chứng danh tính hay làm điều kiện cấp quyền ở các bước sau.

## Kiểm thử webcam cần thực hiện

Các ca dưới đây là kế hoạch nghiệm thu, chưa phải kết quả đã đạt. Chạy với ba người đã đồng ý tham gia; chưa cần thu dữ liệu đăng ký. Lưu cấu hình và log cho từng ca, ghi thời điểm xảy ra hiện tượng để đối chiếu các frame.

| ID | Thao tác | Kỳ vọng cần kiểm tra |
|---|---|---|
| M01 | Một người, mặt rõ, đứng trong khung rồi di chuyển chậm | Có bbox và ID tạm; chất lượng phản ánh ảnh; luôn `UNKNOWN/LOCKED` |
| M02 | Ba người cùng nhìn camera, mặt đủ rõ và tách nhau | Phát hiện nhiều mặt độc lập; mỗi mặt có ID, không chỉ xử lý một người |
| M03 | Một người ở hậu cảnh, hai người gần camera; thử đổi người ở hậu cảnh | Cố gắng phát hiện cả mặt nhỏ quan sát được; không chỉ chọn mặt lớn nhất; ảnh không đủ thì báo chất lượng hoặc ghi rõ bỏ sót |
| M04 | Từng người ra/vào khung, sau đó đổi thứ tự đứng | Không gán danh tính; gap ngắn chỉ phục hồi ID khi khớp rõ và tăng epoch; quá hạn/mơ hồ nhận ID mới; mọi track vẫn khóa |
| M05 | Thử mặt ở rìa hình, rung/mờ, che một phần và che hoàn toàn | Detection chất lượng kém có cờ phù hợp; khi không phát hiện thì không suy đoán mặt/danh tính; quyền luôn khóa |
| M06 | Hai người đi chéo nhau, che nhau và hoán đổi vị trí; người thứ ba đứng yên | Cặp khớp mơ hồ được xử lý bảo thủ bằng ID mới/`UNCERTAIN`; ghi mọi mất dấu hoặc đổi ID còn xảy ra, gồm giới hạn hoán đổi giữa hai frame |

Mỗi ca cần ghi thời gian, điều kiện ánh sáng/khoảng cách xấp xỉ, số mặt thực tế còn quan sát được, số detection, diễn biến ID, cờ chất lượng, kết quả quan sát và đường dẫn log. FPS phải lấy từ lần chạy thật, kèm số frame/thời gian đo. Không điền số pass hoặc FPS trước khi có kết quả.

## Log và cổng chuyển bước

Mặc định ứng dụng không lưu ảnh, crop mặt hoặc video. Audit hình học của phiên chạy nằm trong `logs/private`, gồm thông tin như bbox, ID và trạng thái để đối chiếu; giữ các log này cục bộ. Nếu cần video nghiệm thu, chỉ quay/lưu riêng khi người tham gia đã đồng ý và không đưa dữ liệu mặt lên repository công khai.

Unit test với detections giả kiểm tra được các nhánh hình học/xử lý lỗi, nhưng không thay thế kiểm thử detector thật. Smoke test chạy ONNX trên một ảnh hoặc ảnh ghép chứng minh đường suy luận hoạt động ở đầu vào đó; chưa chứng minh tracking ba người thật trên webcam.

**Giai đoạn 1 còn chờ thử ba người thật, log và ghi nhận lỗi đã biết.** Chỉ sau khi có kết quả các ca M01–M06, cấu hình, bằng chứng và phiên bản mã chạy lại được mới xét chuyển sang bước đăng ký `member_001` / nhận diện `UNKNOWN`. Tiến độ và báo cáo tổng được cập nhật riêng trong [progress.md](progress.md).
