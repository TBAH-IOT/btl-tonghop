# Giai đoạn 4 — Quyền tạm thời theo từng người

Giai đoạn 3 đã lưu checkpoint `f3e5be3`; các bằng chứng gồm lần đối chứng hoàn
tất ba challenge và 269 quan sát LIVE. Bước 4 bổ sung `AuthorizationPolicy` bên
ngoài `FacePipeline` để biến bằng chứng hiện tại thành quyền tạm theo từng người.
**307/307 test đạt**, không skip, [log](evidence/stage4-tests.txt). Phần triển khai
sẵn sàng thử webcam; **chưa có nghiệm thu manual bước 4**. Xem
[báo cáo](stage4_report.md).

Đây mới là quyền tiếp nhận thao tác điều khiển trong các bước sau. Chưa có nhận
diện cử chỉ, mapper, transport hoặc SPI: mọi quyết định command vẫn DENY,
`commands_emitted=0`, giao thức `NOT_CONFIGURED`. Không phát byte STOP giả định.

## Lần thử webcam đầu tiên

Bộ kiểm thử tự động đã đạt; lần thử đầu chỉ `member_001` đứng trước webcam;
chưa cần outsider cho lần thử này. Dùng lại 30 template và các model hiện có:

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/run.sh" auth --case live --seconds 90
```

Chế độ `auth` dùng [config/auth.yaml](../config/auth.yaml). Đặt camera ngang mắt,
ánh sáng đều phía trước, đầu và vùng quanh mặt gọn trong hình. Quay đầu nhẹ theo
prompt và giữ đến khi UI đổi bước. Khi đã có nhãn xanh ARMED, chủ động ra khỏi
khung rồi quay lại để kiểm tra thu hồi và tái xác thực.

`--headless` được hỗ trợ để chẩn đoán, nhưng test prompt/người ra vào cần quan sát
cửa sổ. `--capture-private` chỉ dành cho chế độ `liveness` bước 3, mặc định tắt;
không dùng cùng `auth`. Chạy `auth` không tạo ảnh webcam mới, chỉ audit riêng tư.

## Chuyển trạng thái

```text
LOCKED → CHALLENGE → VERIFIED → ARMED
                           mất điều kiện / hết hạn / lỗi → LOCKED
```

Quyền ràng buộc với `(track_id, continuity_epoch, identity)`, không cấp chung
cho cả khung hình. Chỉ xét bằng chứng mới của cùng member: track ACTIVE, chất
lượng GOOD, danh tính MATCHED đủ frame ổn định, detection hiện tại khớp rõ ràng,
passive PAD LIVE và challenge PASSED còn hạn.

| Trạng thái | Ý nghĩa |
|---|---|
| LOCKED | Không có quyền; chưa đủ bằng chứng hoặc quyền đã bị thu hồi |
| CHALLENGE | Đang chờ hoàn tất liveness/challenge, chưa có quyền |
| VERIFIED | Lần đầu policy nhận token PASSED mới hợp lệ; chưa `can_control` |
| ARMED | Frame hợp lệ tiếp theo sau VERIFIED; `can_control=True` cho đúng người |

Màu xanh chỉ dùng cho VERIFIED/ARMED do policy bước 4 tạo ra. Liveness LIVE trong
chế độ bước 3 vẫn vàng/cam và LOCKED. ARMED không làm động cơ tự chạy và hiện
chưa sinh command vì chưa có pipeline cử chỉ/transport.

Quyền có hạn tối đa 10 giây theo cấu hình, không dài hơn TTL của bằng chứng
PASSED; các frame đến sau không gia hạn TTL. Frame cũ hoặc khoảng gián đoạn
quá giới hạn 500 ms không được dùng như quan sát mới hợp lệ.

UNKNOWN, chất lượng kém, thiếu vùng crop, PAD UNCERTAIN/SPOOF, mất track, epoch
mới, đổi người, lỗi hoặc hết hạn đều thu hồi quyền. `safe_stop_required` là yêu
cầu dừng **logic** để phần điều khiển sau này xử lý, chưa phải byte SPI hoặc tín
hiệu động cơ. Token PASSED cũ bị chặn sau thu hồi; cần challenge mới để cấp lại.

## Ma trận nghiệm thu đầu tiên

Các dòng dưới là phép thử cần thực hiện, chưa phải kết quả đã đạt.

| ID | Thao tác | Kỳ vọng |
|---|---|---|
| A01 | Member rõ mặt nhưng chưa làm xong prompt | LOCKED/CHALLENGE, không xanh hoặc ARMED sớm |
| A02 | Member vượt PAD và challenge | VERIFIED khi nhận PASSED mới; frame hợp lệ tiếp theo ARMED, chỉ track đó xanh |
| A03 | Sau ARMED, member ra khỏi hình | Thu hồi về LOCKED, có lý do và yêu cầu safe stop logic |
| A04 | Member quay lại, kể cả ID hiển thị được phục hồi | Không tái dùng quyền/token cũ; phải làm challenge mới |
| A05 | Giữ mặt trong hình sau ARMED, chờ hết TTL | Quyền không tự kéo dài; thu hồi và chỉ cấp lại sau challenge mới |
| A06 | Thoát Q/ESC, hết phiên hoặc gặp lỗi | Cleanup thu hồi toàn bộ quyền; cuối phiên LOCKED, command DENY và 0 lệnh |

Ghi diễn biến UI và ID/epoch theo thời điểm, đường dẫn log, cấu hình và lỗi đã
biết. Thử ARMED → ra khỏi hình → quay lại là điều kiện quan trọng hơn chỉ chụp
được một bbox xanh. Các ca outsider/giao nhau vẫn cần bổ sung sau lần thử đầu.

## Đọc log và summary

[Mô phỏng sáu log bước 3](evidence/stage4-policy-replay.json) cho log người thật
thành công ba VERIFIED/266 ARMED/ba safe stop logic; năm log khác không ARMED,
gồm log replay có 104 passive LIVE nhưng challenge chưa xong. Mô phỏng chỉ chạy
policy trên metadata, tái dựng detections từ track và kiểm số lượng; now giả lập
bằng timestamp nguồn, không thêm latency. Không chạy lại camera/model/challenge,
không là test webcam bước 4 hoặc phép đo độ chính xác. Mọi command vẫn DENY.

Audit chứa authorizations theo track, `authorization_transition`, lý do và
`safe_stop_required`. Summary sau cleanup **luôn LOCKED** vì quyền đã bị thu hồi;
điều này không phủ nhận phiên từng ARMED. Đối chiếu:

- `authorization.ever_armed` và `authorization.observations.ARMED`.
- Số transition, `authorization.safe_stop_requests` và lý do từng lần thu hồi.
- `decision=DENY`, `commands_emitted=0`, `protocol_status=NOT_CONFIGURED`.

Giữ log ở `logs/private`, không thêm dữ liệu khuôn mặt vào Git. Số quan sát ARMED
không phải số phiên xác thực độc lập. Các giới hạn PAD/replay đã ghi ở bước 3,
gồm 104 passive LIVE trước đây, vẫn còn hiệu lực; thêm policy không chứng minh
đã giải quyết chống giả mạo. Screen_photo màn hình khác vẫn hoãn theo thiết bị
laptop/điện thoại hiện có, chưa coi là pass hoặc đạt mốc điểm.
