# Giai đoạn 0 — baseline ngày 09/12/2026

Repository sạch tại `deaa937`; chạy lại `bash scripts/test.sh`: 580 PASS,
0 failure, 0 skip. [Log](evidence/team-baseline-tests.txt),
[hash code/config/model và bốn input của mỗi run lịch sử](evidence/team-baseline.json).
Không mở camera hoặc suy luận ảnh riêng tư trong bước này.

| Đường gọi thật | Trạng thái baseline |
|---|---|
| `scripts/run.sh` → `src.app` → `run_capture` → `FacePipeline` | webcam; mirror chỉ sau phân tích trong overlay |
| detector → tracker → SFace alignCrop/feature → match | mọi mặt; xác thực theo `(track_id, continuity_epoch)` |
| `LivenessChecker` → PassivePAD → ActiveChallenge | chỉ PAD sau identity; ba LIVE liên tiếp; gray xóa challenge |
| `AuthorizationPolicy` stage4 | quyền theo member/track/epoch/TTL; không có cử chỉ hoặc lệnh |
| `scripts/eval_pad.sh` → `evaluation.cli` → `run_trial` | solo P01; mặc định last_frame_v1; multi-face làm UNKNOWN |
| `--optimization … --profile …` | adapter quality/temporal chỉ trong runner đánh giá |
| `scripts/pad_audit.sh` | audit khoảng cách riêng, temporal_negative_latch; không official |
| `ConfirmedTemporalDecision` | chỉ offline; probe nhận LIVE khi negative chưa giải quyết bị loại trước đây |
| đăng ký | `tools.enroll_member` chỉ webcam; chưa import từ manifest/file |
| pose/hand/gesture, mapper, SPI, RTSP | chưa có implementation tại baseline |

Mọi giá trị nêu trong yêu cầu đã đối chiếu với loader/YAML: camera640×480,
detector0.8/quality0.9/size48/blur40; SFace0.5+threshold cushion0.05,
đồng thời best-vs-second margin0.05, stable5; PAD crop2.7/min2.0,
class1 softmax LIVE≥0.9/SPOOF≤0.2. Gallery có member_001/30×128;
chưa xác nhận chủ sở hữu, không ánh xạ tên. Chưa có nhãn source xác thực cho
bốn thành viên trong repo. Giao thức giảng viên vẫn NOT_CONFIGURED.

## Các sửa đổi có căn cứ sẽ thực hiện

- `pipeline.py`, diagnostics/session: chặn frame ID/timestamp lặp, ngắt chuỗi
  identity qua gap; bổ sung log hình học/quality/crop và trạng thái temporal.
- Registry/config/import: hỗ trợ bốn ID, giữ legacy; kiểm tra source/split,
  nhập bằng encoder/gallery thật và preview trước publish.
- Liveness: adapter temporal tùy chọn riêng track/epoch; kiểm tra crop chứa
  mặt khác và khóa; challenge không được ghi đè negative PAD.
- Planner/CLI/journal: protocol50, source riêng theo identity, giữ CSV lịch sử,
  tách passive/temporal/authorized/command flags và đo overhead journal.
- Interface nhóm/transport: adapter chủ thể, active controller, mapper/mock;
  chặn lệnh khi chưa có pose/giao thức thật. Không xây model cử chỉ thay nhóm.
- Source/backend: chuẩn bị kiểm tra thiết bị/RTSP và độ phân giải; không báo
  số đo Nano/recall khi không có thiết bị hoặc annotation phù hợp.

Không có pixel lỗi và annotation face-box để đo recall/jitter detector hiện tại.
Số detection nhiều hơn không được coi là cải thiện. Các lỗi camera tồn đọng,
glare, góc/độ sáng là giả thuyết cho tới khi có quan sát phù hợp. Replay104 raw
LIVE vẫn là lỗi mở; clip người thật gốc không phải video webcam quay màn hình.
