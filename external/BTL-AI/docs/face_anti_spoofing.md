# Bàn giao phần Face Anti-Spoofing

**Cập nhật 10/12/2026:** đã đo 80 lượt passive PAD + Temporal với P01, độc lập
danh tính/challenge: 19 LIVE, 55 SPOOF, sáu UNKNOWN; bảng binary riêng có 74 lượt.
[Kết quả và giới hạn](pad-solo-test-20261210.md),
[kịch bản demo theo đúng profile đã đo](pad-handoff-20261210.md).
Các phiên challenge và số liệu bên dưới thuộc lịch sử, có đường chạy khác;
không lấy 80 lượt này làm minh chứng cho challenge hoặc quyền điều khiển.

**Phạm vi hiện tại của người thực hiện: chống giả mạo khuôn mặt**, gồm passive
PAD, challenge ngẫu nhiên và liveness theo track. Quyền, cử chỉ, byte/SPI thuộc đội tích hợp.
LIVE không xác định danh tính và không tự cấp quyền; SPOOF/UNCERTAIN không được
dùng như bằng chứng người thật. Không có kết luận chống giả mạo tuyệt đối.

## Thành phần và hợp đồng tích hợp

| Module hiện có | Trách nhiệm |
|---|---|
| [passive_pad.py](../src/vision/passive_pad.py) | `PassivePAD.check(image, detection)` → `PADResult(status, live_score, reason)` |
| [active_challenge.py](../src/vision/active_challenge.py) | Chuỗi CENTER và ba lượt LEFT/RIGHT ngẫu nhiên xen CENTER; kiểm thứ tự, giữ tư thế, deadline |
| [liveness.py](../src/vision/liveness.py) | `evaluate(frame, detections, tracks, identities)` → các `TrackLiveness` |

Đầu vào là ảnh BGR uint8 H×W×3 và bbox/chất lượng trong `FaceDetection`; challenge cần thêm năm landmarks,
frame ID/timestamp monotonic ms, danh sách detection hiện tại và track có
`track_id`, `continuity_epoch`, chất lượng/trạng thái quan sát. Timestamp và clock
tiêu thụ deadline phải cùng miền monotonic, không trộn giờ UTC với thời gian này.
`PassivePAD` hoạt động độc lập nhận diện danh tính; nó không chứng minh ai là member.
`LivenessChecker` của demo nhận `identities` từ nhận diện và chỉ đánh giá member
đã khớp, track ACTIVE/GOOD; đội tích hợp cung cấp dữ liệu hiện tại theo hợp đồng.

Đầu ra theo track/epoch gồm `status=LIVE/SPOOF/UNCERTAIN`, `passive_status`,
`live_score` hoặc null nếu chưa chấm, `challenge_status`, `prompt`, `reason`,
`step_index/total_steps`, `valid_until_ms`. Giữ riêng **chưa chấm PAD** với điểm
PAD không chắc; log lý do như LOW_QUALITY, INSUFFICIENT_CONTEXT, UNKNOWN/mất track.
LIVE tổng hợp cần cả passive LIVE ổn định và challenge PASSED còn hạn. Bên nhận
phải kiểm `valid_until_ms`, kiểm lại danh tính/track/chất lượng/context/PAD và thu
hồi bằng chứng khi mất điều kiện; không tái dùng LIVE cũ sau mất dấu/đổi epoch.

Cấu hình tại [liveness.yaml](../config/liveness.yaml): passive LIVE ≥0.9, SPOOF
≤0.2, còn lại UNCERTAIN; ba passive LIVE liên tiếp mới bắt đầu challenge. Mỗi bước
cần ba frame và 250 ms, TTL PASSED 10 giây không tự gia hạn. Đây là ngưỡng ban đầu
chưa hiệu chỉnh; `live_score` không phải xác suất đã hiệu chỉnh. MiniFASNetV2 pretrained/Apache 2.0 và nguồn/hash được ghi trong
[manifest PAD](../models/public_models/pad_manifest.json); không huấn luyện lại model.

## Ví dụ API passive, không camera hoặc quyền điều khiển

Chạy tại thư mục dự án với model cục bộ hiện có, thay đường dẫn ảnh của mình:

```python
from pathlib import Path
import cv2
from src.config import load_config
from src.vision.face_detector import FaceDetector
from src.vision.passive_pad import PassivePAD
cfg = load_config(Path("config/liveness.yaml"))
detector, pad = FaceDetector(cfg.face_detector), PassivePAD(cfg.pad)
image = cv2.imread("data/raw/example_frame.png")
if image is None:
    raise ValueError("Cần một ảnh cục bộ hợp lệ")
for face in detector.detect(image):
    if face.quality_status == "GOOD":
        result = pad.check(image, face)
        print(result.status, result.live_score, result.reason)
```

Ví dụ chỉ cho kết quả **passive PAD**; chưa thực hiện challenge hoặc LIVE tổng hợp.

## Demo và thu bằng chứng

Từ thư mục dự án, dùng lại template và cấu hình hiện có:

```bash
bash scripts/run.sh liveness --case live --seconds 90
bash scripts/run.sh liveness --case replay_video --seconds 90
bash scripts/run.sh liveness --case phone_photo --seconds 90
bash scripts/run.sh liveness --case printed_photo --seconds 90
```

`--case` là nhãn người thử cung cấp, không ép đáp án model. Người thật làm theo
prompt hướng trên ảnh preview đã xử lý mirror, quay nhẹ và giữ đến khi đổi bước.
Khi thử ảnh/video trình chiếu, mặt thật ngoài khung; replay phải PLAY liên tục.
`LOCKED/DENY` thuộc phần điều khiển của demo; nhãn chống giả mạo cần đọc ở PAD/liveness.
Mặc định không lưu ảnh. Chỉ khi cần chẩn đoán mới thêm `--capture-private`: tối đa
60 PNG nguyên khung, cách ≥500 ms, chỉ frame có PAD score bất kể kết quả; giữ
trong `logs/private`, quyền riêng tư, Git bỏ qua, không upload. Xem [hướng dẫn](stage3.md).

## Bằng chứng và giới hạn hiện tại

| Ca đã thử | Quan sát, không phải số lần thử độc lập |
|---|---|
| Đối chứng người thật | Phiên đầu mất chất lượng/context dù PAD chủ yếu LIVE; retry có 852 passive LIVE, ba challenge PASSED/269 LIVE tổng hợp — [log](evidence/stage3-live-control.json) |
| Video điện thoại PLAY | 985 PAD SPOOF; 60 PNG offline đều SPOOF trong một video/cấu hình — [log](evidence/stage3-replay-confirmed.json) |
| Ảnh điện thoại | 330 SPOOF, 2 UNCERTAIN sau các retry chưa đủ dữ liệu — [log](evidence/stage3-phone-photo-retries.json) |
| Ảnh in | 449 SPOOF, 1 UNCERTAIN; ảnh không kính, giữ nguyên template — [log](evidence/stage3-printed-photo.json) |
| Điểm yếu còn mở | Replay trước có 104 passive LIVE; challenge bắt đầu muộn, hết phiên trước PASSED/FAILED — [log](evidence/stage3-replay-trials.json) |

Kết quả replay thành công ở một phiên không giải quyết điểm yếu cũ. Screen_photo
trên màn hình khác hoãn do hiện chỉ có laptop/điện thoại, không coi đã đạt. Số
frame, ảnh và lần challenge cùng phiên có tương quan; chưa có accuracy tổng quát,
APCER/BPCER độc lập hoặc căn cứ tự tuyên bố điểm số.

## Công việc bàn giao tiếp theo

- Chạy ma trận người thật/ảnh/video theo phiên độc lập, lưu cả lần không hoàn tất,
  điều kiện ánh sáng, thiết bị hiển thị, nhãn thủ tục thực tế và lý do chưa chấm PAD.
- Chốt hợp đồng input/output/deadline theo track với đội tích hợp; giữ liveness
  và quyết định cấp quyền ở các module riêng, ngoài phạm vi nhận diện cử chỉ/SPI.
- Benchmark detection/PAD/challenge/pipeline, báo FPS/latency đúng tải và thực nghiệm, tách test quyền bước 4.
