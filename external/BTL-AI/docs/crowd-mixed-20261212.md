# Hai mặt cùng danh tính: phát hiện ổn định, PAD chưa đủ crop

Sau điều chỉnh phóng ảnh, preview `20261212T055601-cffc749d` có 667 frame /
30,008 giây, 22,228 FPS. Có 568 frame hai mặt, 550 frame cả hai mặt GOOD.
Đây là stage 1, không chạy PAD/xác thực và không phải thử nghiệm accuracy.

Lượt auth `C03_R001`, session `20261212T055703-38008d51`, chạy riêng 60,063
giây, 757 frame, 12,603 FPS. Có 680 frame hai mặt và 77 frame một mặt.
ID 1 hiện đủ 757 frame, ID 2 hiện 680 frame; cả hai giữ epoch 0. Người dùng
xác nhận ID 1 bám mặt thật, ID 2 bám ảnh tĩnh trong điện thoại khi cùng xuất hiện.
Không lưu pixel để kiểm chứng độc lập lời xác nhận này.

## Kết quả và nguyên nhân

Toàn bộ **1437 quan sát track UNKNOWN**, TRUE/FALSE/SPOOF/PENDING 0. Mẫu số này
khác 757 frame vì có hai mặt. Không có VERIFIED/ARMED hoặc command; camera đóng
sạch, không lỗi. Không chuyển UNKNOWN thành SPOOF dựa trên vật trình diện.

| Track | Kích thước mặt trung vị | Raw PAD score hợp lệ | Nguyên nhân raw PAD |
|---|---|---:|---|
| ID 1, mặt thật theo xác nhận | 175,84×247,65 px | 10/757 | INSUFFICIENT_CONTEXT 745; LIVE_THRESHOLD_MET 9; PAD_CROP_OTHER_FACE 2; INCONCLUSIVE_SCORE 1 |
| ID 2, ảnh tĩnh theo xác nhận | 114,89×158,44 px | 0/680 | PAD_CROP_OTHER_FACE 675; LOW_QUALITY 5 |

Detection GOOD chưa bảo đảm crop PAD hợp lệ. `_context_box` dùng crop 2,7,
tối thiểu 2,0. Với ảnh cao 480 và mặt cao trung vị 247,65, scale vừa ảnh tối đa
479/247,65 ≈ 1,934 < 2,0 nên thiếu context. Chỉ lùi xa hơn hoặc dùng nguồn có
vùng quan sát phù hợp mới giữ được preprocessing hiện tại mà đủ context.

Crop mở rộng của ảnh điện thoại giao với bbox mặt bên cạnh; gate
`crop_has_other_face` từ chối trước suy luận để tránh dùng bằng chứng PAD của
người khác. Vì vậy **chưa có score của ảnh điện thoại để kết luận SPOOF** trong
bố trí này. Không thể suy accuracy chống giả mạo từ việc không có TRUE.

Authorization còn ghi IDENTITY_COLLISION 1310, PAD_NOT_LIVE 98,
IDENTITY_NOT_CONFIRMED 24, LOW_QUALITY 5. Policy kiểm trùng danh tính trước
PAD, nên reason policy không phải toàn bộ lý do PAD bị chặn; bảng raw PAD ở
trên cho biết hai rào cản crop độc lập. Không thay policy để loại trùng một cách
phỏng đoán khi ảnh chưa có bằng chứng PAD hợp lệ.

## Lượt lùi xa và tách mặt: C03_R002

Sau xác nhận bố trí mới, session `20261212T060055-2056fec4` có 734 frame /
60,081 giây, 12,217 FPS: 712 frame hai mặt, 22 frame một mặt. Người dùng xác
nhận ID 1 vẫn là mặt thật, ID 2 vẫn là ảnh trên điện thoại. Hai ID giữ epoch 0.

| Track | Kích thước mặt trung vị | Raw PAD score hợp lệ | Nguyên nhân raw PAD |
|---|---|---:|---|
| ID 1, mặt thật theo xác nhận | 125,93×168,44 px | 92/734 | LIVE_THRESHOLD_MET 92; PAD_CROP_OTHER_FACE 642 |
| ID 2, ảnh điện thoại theo xác nhận | 186,51×265,98 px | 8/712 | INSUFFICIENT_CONTEXT 579; PAD_CROP_OTHER_FACE 74; LOW_QUALITY 51; SPOOF_THRESHOLD_MET 8 |

Lùi đã giải quyết thiếu context của mặt thật; ảnh trên điện thoại lại quá
lớn và hai crop còn giao nhau. Có 1393 quan sát UNKNOWN, 52 PENDING và một
SPOOF; TRUE/FALSE 0. Kết quả cuối cả hai UNKNOWN: ID 1 DUPLICATE_MEMBER_CLAIM,
ID 2 PAD_SPOOF_VETO. Không đổi UNKNOWN thành SPOOF hoặc suy một quan sát SPOOF
là cả lượt chống giả mạo thành công. Chưa có VERIFIED/ARMED, không command,
camera đóng sạch, không lỗi. Policy ghi IDENTITY_COLLISION 1258,
CHALLENGE_PENDING 60, LOW_QUALITY 51, PAD_NOT_LIVE 41, IDENTITY_NOT_CONFIRMED 36.

## Hướng điều chỉnh và giới hạn

Trong cả hai lượt không đổi runtime, checkpoint, chất lượng, crop, threshold
hoặc veto. Sau khi C03_R002 kết thúc mới sửa riêng UI: thêm kích thước mặt
theo pixel vào panel và lời nhắc THU NHO MAT/CHUA VUNG QUANH MAT, TACH XA HAI
MAT thay cho reason crop khó hiểu. Không sửa pixel đầu vào inference, crop
tính toán, policy hoặc kết quả đã đo. Những lượt tiếp theo phải có setup/hash
mới; JSON ghi rõ UI thay đổi sau phép đo, không giả rằng hash UI vẫn giữ nguyên.

Log, UNKNOWN và lượt trước thất bại vẫn giữ nguyên. Đã cập nhật test UI hiện
có để kiểm tra lời nhắc mới và kích thước mặt trong panel; toàn bộ
[676 regression PASS](evidence/crowd-mixed-20261212-tests.txt). Không thêm số
unit test vào số lượt webcam hoặc coi test phần mềm là chống giả mạo thực tế.

Đã kiểm tra **hình học giả lập**, không dùng hình người: ở 640×480, bbox
(90,150,210,330) và (450,160,550,300) có crop hợp lệ, không chứa mặt còn lại
với cùng cấu hình 2,7/min2,0. Đây chỉ cho thấy tồn tại bố trí phù hợp; không là
PAD inference, không chứng minh khuôn mặt trong bố trí đó sẽ LIVE/SPOOF.

Lượt tiếp giữ mặt thật nhỏ như C03_R002, thu nhỏ khuôn mặt trong ảnh điện
thoại để cả hai khoảng 140–180 px cao làm mục tiêu canh khung, giữ đủ trán/cằm
và tách xa; kích thước này không bảo đảm model dự đoán đúng. Đo PAD riêng từng track trước khi
xem xét thay đổi chặn trùng danh tính. Chưa công nhận TRUE mặt thật đồng thời
SPOOF ảnh, chưa có nhiều người thật/outsider FALSE hoặc kiểm thử đổi chỗ/cắt nhau.

[Số liệu, hash và hình học giả lập](evidence/crowd-mixed-20261212-summary.json).
Log cục bộ `reports/crowd_mixed_20261212T055702733252Z/` và
`reports/crowd_mixed_20261212T060055315453Z/` có setup, console và review.
Không gộp vào bộ PAD 80 lượt hoặc công bố APCER/BPCER cho ca mixed có hai loại
trình diện. Không lưu ảnh/video/âm thanh trong preview hoặc hai lượt auth mới.
