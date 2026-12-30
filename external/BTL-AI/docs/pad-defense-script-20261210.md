# Lời trình bày và câu hỏi bảo vệ phần PAD

Dùng cùng `PAD_thuyet_trinh.pptx` hoặc PDF trong
`outputs/pad_submission_20261210/`. Gợi ý khoảng 4–5 phút gồm video 66 giây;
điều chỉnh theo tốc độ nói. Nội dung dưới đây là lời dẫn, không phải bản ghi âm.

## Slide 1 — Phần việc của em

“Phần em thực hiện là Face Anti-Spoofing: kiểm tra khuôn mặt đang xuất hiện
trực tiếp hay được trình diện qua ảnh in, ảnh điện thoại hoặc video phát lại.
Em triển khai trên webcam laptop trước. Kết quả PAD có LIVE, SPOOF và trạng thái
chưa chắc; kết quả này không tự chứng minh danh tính hoặc cấp quyền điều khiển.”

## Slide 2 — Luồng xử lý

“YuNet phát hiện khuôn mặt. Hệ thống kiểm tra chất lượng và vùng crop trước khi
đưa vào MiniFASNetV2 pretrained. Em giữ đúng đầu vào 80×80 BGR, float32, miền
pixel 0–255. Score cao hơn nghiêng về LIVE, nhưng không phải xác suất đã hiệu
chuẩn. Temporal Decision dùng chuỗi bằng chứng theo thời gian để giảm rung.
Nếu có bằng chứng SPOOF đáng tin cậy hoặc mâu thuẫn chưa giải quyết, hệ thống
không tự chấp nhận LIVE theo đa số.”

## Slide 3 — Cách đo

“Em thử một người P01 với 80 lượt, mỗi loại 20 lượt, mỗi lượt khoảng tám giây.
Nhãn thật và điều kiện được khai trước khi đo, trạng thái được reset giữa các
lượt. Một frame không được coi là một lượt thử độc lập. Phiên test giữ riêng
với pilot; nguồn điện thoại chọn từ phiên T01 chưa dùng cho đăng ký/validation.
Ảnh in mới được xác nhận bởi người thử nhưng chưa có hash nguồn để đối chứng.”

## Slide 4 — Kết quả đủ 80 lượt

“Kết quả cuối có 19 LIVE, 55 SPOOF và sáu UNKNOWN. Em tách bảng binary gồm 74
lượt theo yêu cầu trình bày, nhưng vẫn báo riêng sáu lượt không phản hồi.
Vì vậy tỷ lệ có kết quả binary là 92,5%. Trong 60 lượt mang nhãn giả mạo, chưa
quan sát passive hoặc temporal LIVE. Một lượt ảnh điện thoại có điều kiện
nhiều mặt chưa xác minh, nên em giữ giới hạn đó trong báo cáo.”

## Slide 5 — Giải thích chỉ số

“APCER là giả mạo bị phân loại thành thật, BPCER là người thật bị phân loại
thành giả. Ở phần đã có kết quả binary, APCER ảnh in là 0/17, ảnh điện thoại
0/19, video 0/19; BPCER là 0/19. Sáu lượt UNKNOWN không biến thành lượt đúng:
APNRR là 5/60, tương đương 8,33%; BPNRR là 1/20, tương đương 5%. Tốc độ tổng
hợp của bộ 80 lượt là 19,10 FPS. Inference p95 4,489 ms chỉ là thời gian model,
không phải toàn bộ độ trễ camera đến quyết định.”

## Slide 6 — Mở video minh chứng

“Đây là phiên demo quay riêng với nguồn đã thử. Dòng GT là nhãn khai trước,
còn PAD và Temporal là dự đoán thực tế. Em giữ cả countdown và các đoạn UNKNOWN.
Video không được cộng thêm vào 80 lượt test.”

Mở `PAD_demo_4_tinh_huong.mp4` trong cùng thư mục slide. File có phụ đề tiếng
Việt có thể bật/tắt và không có âm thanh. Phát đủ khoảng 66 giây rồi quay lại
slide 7. Thứ tự: người thật, ảnh in, ảnh điện thoại, video phát lại.

## Slide 7 — Các lỗi còn lại

“UNKNOWN có nhiều nguyên nhân: mờ, mặt nhỏ, thiếu vùng crop hoặc nhiều mặt;
em chưa có phép đo để quy tất cả cho ánh sáng chói. Video phát lại ở phiên quay
có 124/132 frame temporal UNKNOWN dù kết quả cuối SPOOF. Điều này cho thấy
quality vẫn cần cải thiện. Em chưa hạ ngưỡng hoặc tune lại bằng test đã xem.
Một người, một webcam và phương tiện lặp lại chưa chứng minh tổng quát hóa.”

## Slide 8 — Bàn giao

“Em bàn giao module PAD/Temporal, cấu hình và hash model, log số liệu, báo cáo
và video. Bên tích hợp cần kiểm track/epoch, timestamp và thời hạn bằng chứng;
giữ UNKNOWN hoặc lỗi ở trạng thái không chấp nhận LIVE. Danh tính, cử chỉ,
SPI và động cơ là phần tích hợp riêng. Khi sang Jetson/IP camera phải đo lại
trên thiết bị thật; em chưa tuyên bố kết quả của webcam thay cho phép đo đó.”

## Câu hỏi có thể gặp

**Có train model không?** Không train/fine-tune MiniFASNetV2 trong đợt này.
Dùng pretrained, tích hợp quality/crop và temporal, rồi kiểm thử cục bộ.
Không có train loss để báo; ảnh/video người thật gốc cũng không tự thành
dữ liệu tấn công PAD.

**Tại sao không bỏ UNKNOWN để nói accuracy 100%?** Có thể trình bày riêng
74 lượt binary, nhưng phải ghi đây là tập đã có kết quả. Sáu non-response vẫn
ảnh hưởng trải nghiệm và khả năng xử lý; không được gọi là các lượt phân loại đúng.

**Vì sao không chỉ majority vote?** Một đa số LIVE có thể che mất bằng chứng
SPOOF đáng tin cậy. Policy hiện giữ veto/conflict gate và yêu cầu bằng chứng đủ
ổn định; khi thiếu chất lượng hoặc mâu thuẫn thì chưa chấp nhận LIVE.

**Video giả chuyển động thì sao?** Chuyển động không tự chứng minh LIVE.
Phép thử phải dùng màn hình phát video liên tục, mặt thật ngoài khung và ghi
kết quả PAD. Kết quả trên nguồn đã thử không chứng minh chặn mọi video giả.

**15 FPS hay 19,10 FPS?** 15 là tốc độ mã hóa video ghi cửa sổ. 19,10 là tốc
độ xử lý PAD tổng hợp trên bộ 80 lượt. Phiên có ghi video đo 17,43 FPS PAD dưới
tải khác, không dùng để tuyên bố thuật toán đã nhanh/chậm hơn.

**Đã đạt mốc 9 điểm chưa?** Em có minh chứng phần PAD trong phạm vi đã thử.
Điểm còn do giảng viên đánh giá theo đề bài đầy đủ và các phần tích hợp; em
không tự quy kết kết quả một module thành điểm toàn hệ thống.
