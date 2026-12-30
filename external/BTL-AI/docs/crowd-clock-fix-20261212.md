# Kiểm tra webcam và sửa mốc thời gian challenge — 12/12/2026

Hai lượt đầu của luồng crowd đã đo với riêng người dùng, không có outsider,
ảnh/video giả mạo hoặc nhiều người thật. Chỉ lưu log, không ghi ảnh/video.
Chưa có TRUE trong hai lượt này; không sửa hoặc loại các kết quả đó.

| Lượt | Thời gian | Frame | FPS | TRUE | PENDING | UNKNOWN |
|---|---:|---:|---:|---:|---:|---:|
| C01 | 60,086 s | 921 | 15,328 | 0 | 252 | 669 |
| C01_R001 | 90,035 s | 1275 | 14,161 | 0 | 1271 | 4 |

C01 có 562 frame INSUFFICIENT_CONTEXT; challenge thường bị hủy. Lượt đo lại
người dùng lùi xa hơn: 1275/1275 raw PAD LIVE, 1271 frame nhận xuan_huan, bốn
frame ổn định danh tính ban đầu. Challenge hoàn tất bảy bước nhưng policy
khóa vì sai hợp đồng thời hạn, sau đó yêu cầu xác thực lại đúng cơ chế an toàn.
Những frame có tương quan này không phải các lượt độc lập hoặc accuracy.

## Lỗi tích hợp được tái lập

Frame đầu tiên PASSED của C01_R001 là frame 672: timestamp nhận frame
`3237010 ms`, deadline checker xuất `3247052 ms`. Policy yêu cầu deadline không
vượt timestamp nguồn + TTL 10000 ms = `3247010 ms`; chênh 42 ms. Checker dùng
thời điểm sau suy luận cho challenge, trong khi policy/luồng legacy dùng mốc
nhận frame. Vì vậy một challenge hợp lệ bị INVALID_LIVENESS_DEADLINE; token bị
chặn tiếp bằng REAUTH_REQUIRED. Policy không bị nới để bỏ qua lỗi này.

Sửa riêng TrackLivenessChecker: đưa timestamp nhận frame vào ActiveChallenge,
giữ kiểm tra độ cũ bằng đồng hồ sau inference. Deadline cố định từ bằng chứng
nguồn, không trượt theo frame mới. Nếu bằng chứng hết hạn trong thời gian xử
lý, xuất EXPIRED và thu hồi quyền thay vì nâng deadline hoặc làm crash phiên.
Mô hình, preprocessing, crop, quality gate, PAD/recognition threshold, temporal
veto, TTL và AuthorizationPolicy đều giữ nguyên.

## Kiểm thử trước/sau và giới hạn

Năm regression dùng ActiveChallenge/TemporalDecision/AuthorizationPolicy thật,
pose số học và PAD giả lập, không dùng chúng làm trial người thật:

- Trước sửa: hai test tái lập deadline dư 42 ms và vi phạm bound thất bại đúng
  lỗi đã quan sát. [Log trước sửa](evidence/crowd-clock-20261212-before-tests.txt).
- Sau sửa: delay 42 ms cho VERIFIED rồi ARMED khi đủ bằng chứng; deadline
  không trượt khi delay thay đổi; hết hạn đúng biên xử lý thành EXPIRED;
  deadline bị bơm vẫn bị policy từ chối; SPOOF sau xác thực vẫn veto/thu hồi.
- [Toàn bộ 676 test PASS](evidence/crowd-clock-20261212-tests.txt). Đây là kiểm
  chứng phần mềm; phép đo webcam riêng trên fingerprint mới được ghi bên dưới.

Log gốc hai lượt tại `logs/private/20261212T011940-038d3b30.*` và
`logs/private/20261212T012318-e6d68c99.*`. Setup và review riêng trong
`reports/crowd_self_pilot_20261212T011906656235Z/`; không chỉnh plan/fingerprint
hoặc CSV PAD 80 lượt cũ. Sau thay đổi runtime tạo run mới, không ghi đè lượt cũ.
FALSE outsider, nhiều người thật, cử chỉ, attack và camera IP chưa được đo ở đây.

## Đối chiếu webcam trên bản sửa

Run mới `reports/crowd_self_clockfix_20261212_v1/`, mã suy luận `9315ff8`, cùng
gallery/checkpoint/cấu hình. Người dùng xác nhận sẵn sàng và giữ bố trí người
thật, khoảng cách yêu cầu 100–120 cm (không đo độc lập). Chỉ lưu log.

Lượt C01: 1231 frame / 90,017 giây, 13,675 FPS; TRUE 409, PENDING 818, UNKNOWN 4,
FALSE/SPOOF 0. Nhận xuan_huan ở 1227 frame sau bốn frame ổn định ban đầu;
1231 raw PAD LIVE. Ba lần VERIFIED rồi ARMED, ba yêu cầu thu hồi an toàn khi
hết hạn, không còn INVALID_LIVENESS_DEADLINE hoặc REAUTH_REQUIRED. Camera đóng
sạch, không lỗi, không phát command. Frame cuối PENDING do đang xác thực lại;
không đổi frame cuối thành TRUE hoặc bỏ thời gian chờ khỏi log.

Đây là một phiên người thật với ba phiên quyền có hạn, không phải 409 lượt độc
lập. FPS trước/sau khác tải/bố trí/thời điểm; không suy cải thiện thuật toán
từ so sánh trực tiếp. Riêng C01 không có attack, outsider hoặc đám đông;
không suy tỷ lệ cấp nhầm quyền từ phiên này.
[Số liệu, biên deadline và hash các lượt](evidence/crowd-clock-20261212-summary.json).

Log mới: `logs/private/20261212T013019-da5cf8c5.*`. Kết quả quan sát TRUE xác
nhận sửa được lỗi tích hợp ở phiên này; các giới hạn PAD/identity/crowd vẫn còn
và cần các phép thử tiếp theo, không là bảo đảm chống giả mạo tuyệt đối.

## Ảnh điện thoại và tình huống hai mặt

C02 chỉ trình diện ảnh tĩnh theo xác nhận sau đo của người dùng: 1057 frame /
60,047 s, 17,603 FPS; 392 frame không phát hiện mặt, 665 frame có một mặt.
Có 679 quan sát track (gồm track được giữ khi mất dấu): SPOOF 286, UNKNOWN 393,
TRUE/FALSE/PENDING 0; không có passive/temporal LIVE hoặc ARMED. Không đổi các
frame không thấy mặt hoặc UNKNOWN thành SPOOF. Kết quả cuối SPOOF; đây chỉ là
một phiên ảnh điện thoại, chưa đánh giá khái quát các thiết bị/tấn công.

C03 đặt mặt thật cạnh ảnh điện thoại: 828 frame / 60,027 s, 13,794 FPS;
826 frame chỉ phát hiện một mặt, hai frame phát hiện hai mặt. Có bảy quan sát
TRUE trên ID 1; người dùng xác nhận ID 1 bám mặt thật, còn ảnh điện thoại nhỏ,
chói/mờ hoặc ra ngoài hình. Không có bản ghi pixel để đối chứng độc lập.
Vì ảnh chưa được quan sát đầy đủ, **chưa nghiệm thu ca hai mặt** hoặc kết luận
ảnh không mượn quyền trong tình huống tổng quát. Các kết quả gốc vẫn giữ.

Preview canh khung tiếp theo là stage 1, không chạy identity/PAD/challenge và
không thể hiển thị TRUE. [Chẩn đoán ID nhảy và chất lượng](crowd-framing-20261212.md)
tách riêng preview này khỏi các lượt xác thực.
