# Kết quả triển khai bước 4 — 04/11/2026

**Đã triển khai và đạt 307/307 test, không skip. Sẵn sàng thử webcam;
chưa có nghiệm thu manual bước 4.** Giai đoạn 3 lưu tại checkpoint `f3e5be3`.

## Hành vi mới

`AuthorizationPolicy` nằm ngoài `FacePipeline`, ràng buộc quyền với
`(track_id, continuity_epoch, identity)`. Cần track ACTIVE/GOOD, member MATCHED
ổn định, detection hiện tại khớp rõ, passive PAD LIVE và challenge PASSED còn hạn.
Token PASSED mới tạo VERIFIED; frame hợp lệ tiếp theo mới ARMED/can_control.
UI chỉ xanh theo policy bước 4; LIVE ở bước 3 vẫn vàng/cam LOCKED.

Clock monotonic hiện tại được đọc sau suy luận để kiểm tuổi frame và bằng chứng,
không mặc định thời gian đến của ảnh là thời gian quyết định. Quyền có hạn tối đa
10 giây và không dài hơn TTL nguồn; frame tiếp theo không tự gia hạn.
UNKNOWN, đổi epoch/người, mất track/chất lượng/context, PAD nghi ngờ, lỗi hoặc
hết hạn thu hồi quyền và chặn token cũ đến khi có challenge mới.

Lỗi clock, camera, suy luận hoặc UI đều đi qua cleanup, thu hồi quyền, đóng tài
nguyên và ghi lỗi; hồi quy gồm lỗi clock khi tính FPS. SAFE_STOP chỉ là yêu cầu
logic. Chưa có cử chỉ/mapper/transport/SPI; mọi command DENY, 0 lệnh và
NOT_CONFIGURED. Summary sau cleanup LOCKED; audit lưu ever_armed và transitions.

## Kiểm chứng tự động

[Bộ test cuối: 307/307 PASS](evidence/stage4-tests.txt). Không coi số test là
số phiên người thật hoặc độ chính xác nhận diện/PAD.

[Mô phỏng policy](evidence/stage4-policy-replay.json) dùng sáu log Giai đoạn 3:

| Metadata nguồn | Kết quả mô phỏng |
|---|---|
| Genuine retry thành công | 3 VERIFIED, 266 ARMED, 3 yêu cầu dừng logic |
| Genuine chưa hoàn tất | 0 ARMED |
| Replay điện thoại được xác nhận PLAY | 0 ARMED |
| Replay cũ có 104 passive LIVE | 102 CHALLENGE, 0 ARMED |
| Phone photo và ảnh in | Cả hai 0 ARMED |

Chỉ policy được chạy, không có camera/encoder/PAD/challenge mới. Detections tái
dựng từ box/chất lượng của track hiện tại và kiểm số lượng với detected_faces.
now giả lập bằng timestamp nguồn, tức không có latency suy luận bổ sung. Đây là
kiểm tra logic trên metadata, **không phải nghiệm thu webcam bước 4 hoặc accuracy**.
Tất cả ca đều không phát command; trạng thái cuối LOCKED.

## Phép thử tiếp theo

Chỉ member làm prompt → VERIFIED/ARMED xanh → rời hình LOCKED → quay lại cần
challenge mới. Chưa cần outsider cho lần đầu, dùng lại 30 template:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/run.sh" auth --case live --seconds 90
```

Không dùng capture-private trong auth. Kiểm ever_armed/ARMED observations,
safe_stop_requests và lý do thu hồi theo [hướng dẫn](stage4.md). Điểm yếu PAD với
104 passive LIVE vẫn mở; screen_photo màn hình khác và ca ba người còn hoãn.
Không tuyên bố giải quyết PAD tổng quát hoặc đạt mốc điểm từ test/mô phỏng này.
