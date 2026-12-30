# Giai đoạn 7–9 — hợp đồng tích hợp, nguồn ảnh và rubric

## Kết nối với phần việc nhóm

Repo baseline không có pose/hand/gesture model. Bổ sung `src/control/ownership.py`
và `transport.py` dưới dạng adapter contract, không xây model nhận cử chỉ khác.
Đầu vào phía nhóm phải cung cấp HandLink cùng frame: face(track,epoch) → person
→ skeleton → wrist → hand, confidence và continuity đã xác minh. Không gán tay
bằng nearest face. Không có pose/wrist hoặc có hai ứng viên: AMBIGUOUS_OWNER.
Geometry/threshold của adapter chỉ là điều kiện từ chối; không tự chứng minh
link đúng nếu backend pose cung cấp sai dữ liệu.

ActiveController chọn duy nhất một token `(track,epoch,member,deadline)` đang
ARMED. Khi nhiều người hợp lệ và chưa có controller: cần chọn rõ controller;
đổi epoch, mất quyền hoặc hết hạn không giữ token cũ. MockTransport kiểm lại
current token/deadline trước ghi byte. Đây là test adapter bằng fixture upstream,
chưa có luồng hand→motor trong realtime app. Không nhầm module có code với đã
nghiệm thu nhiều người thật.

CommandMapper đọc teacher_protocol.yaml; hiện NOT_CONFIGURED nên luôn DENY.
Khi nhận bảng thầy, team adapter chuyển bảng sang `gestures: {name: command_key}`
và `commands: {command_key: [byte,...]}` rồi review. Đây là schema nội bộ mapper,
không phải tự định nghĩa packet/header/STOP hoặc pin. Chưa có SPITransport thật;
không nối động cơ bằng byte fixture. Mock chỉ tạo file mới 0600 có scope MOCK_ONLY.

[Regression](evidence/team-adapters-tests.txt): chủ thể mơ hồ, sai epoch, stale,
quyền hết hạn, chọn controller và thiếu giao thức; cùng suite authorization cũ.
Fixture byte EXAMPLE_ONLY chỉ tồn tại trong test, không vào config thầy.

## Nguồn ảnh và Nano

`RTSPSource` tuân `VideoSource/Frame`, gọi FFmpeg timeout hints, không tự reconnect
hoặc giữ quyền cũ. URI nhận qua biến môi trường và info redacted. Timestamp là
host arrival sau read, không biết sensor exposure hoặc queue decoder. Backend
có thể không hỗ trợ timeout; phải xác minh trên thiết bị, không tuyên bố watchdog
native tuyệt đối. Không tái dùng frame sau lỗi.

`LatestFrameSource` tùy chọn dùng một slot, ghi số frame drop; đọc chỉ trả frame
chưa tiêu thụ, tuổi host <=500ms, timeout báo lỗi. Writer thread sở hữu camera
và đóng trong finally. Nếu native read bị treo và không join trong timeout,
close báo CameraError; cần kết thúc process, không khẳng định driver đã giải
phóng. Queue này không tự chứng minh stream không có trễ ở camera/network.

```bash
python3 tools/jetson_probe.py
bash scripts/run.sh doctor
bash scripts/run.sh faces --config config/faces.yaml --latest-frame --seconds 60
# Sau khi người vận hành đặt biến BTL_RTSP_URI trong terminal của thiết bị:
bash scripts/run.sh liveness --config config/team_liveness.yaml --gallery data/processed/gallery_team_v4/members.npz --rtsp-env BTL_RTSP_URI --latest-frame --temporal-profile temporal_rolling --seconds 60
```

Chỉ help và preflight đã chạy, chưa chạy camera/RTSP/Nano/SPI. Probe hiện tại
[ghi x86_64, L4T/model null](evidence/team-local-preflight.json), không có Jetson
được kết nối. Runtime repo hiện yêu cầu Python>=3.11 (`typing.Self`); môi trường
Nano JetPack/Python cũ có thể không tương thích. Không cài nguyên lock laptop
lên Nano. Thu model/RAM/JetPack/L4T, Python/OpenCV DNN/FFmpeg thật trước khi chọn
backend; đổi precision/backend cần so đầu ra cùng input và validation lại.

Thử 720p/1080p chỉ trên bản sao config bằng các khóa width/height loader đã hỗ
trợ; driver phải báo actual_size. Không hạ threshold/resize/crop cùng lượt so
resolution. Detector vẫn chạy từng frame; chưa thêm detection định kỳ hoặc
smoothing bbox vì chưa có annotation/jitter measurement để chọn thay đổi.

## Test bám rubric cần người bố trí

| Case | Đầu vào/thao tác | Kết quả cần kiểm và tình trạng |
|---|---|---|
| A | Thành viên thật làm cử chỉ | identity/PAD/challenge/auth, đúng byte; chờ source/member/gesture/giao thức |
| B | Outsider thật làm cử chỉ | identity UNKNOWN, PAD có thể LIVE, DENY; policy fixture đã kiểm; camera cần thử |
| C | Member đứng yên, outsider làm tay | không command từ tay outsider; adapter fixture đạt, pose thật còn thiếu |
| D | Hai người làm hai cử chỉ | owner độc lập; chờ hai người/pose/cử chỉ |
| E | Mặt thật cạnh ảnh giả của mình | log riêng PAD/identity/epoch; crop overlap khóa; cần manual mới |
| F | Outsider cầm ảnh member | ảnh không mượn LIVE từ người cầm; chờ source/pose và manual |
| G | Tay outsider vắt qua member | AMBIGUOUS_OWNER hoặc owner đúng, DENY; chờ pose/hand thật |
| H | Đi chéo/đổi vị trí | epoch/revalidate, không chuyển quyền; geometric tests đạt, người thật chưa thử |
| I | Member rời khung sau xác thực | khóa/safe-stop request; policy đã test, motor STOP chờ giao thức |
| J | Hai member hợp lệ xin quyền | active_controller duy nhất, không chọn ngẫu nhiên; contract test đạt |
| K | Mất camera/stale/backend error | DENY, revoke; tests fake source/policy đạt; IP/Nano chưa thử |
| L | Cử chỉ→byte tại chân SPI | CHƯA CÓ, chờ bảng thầy/pin/thiết bị và phép đo chân thật |

Các chỉ số cần lấy ở tầng tương ứng: identity confusion/UNKNOWN, false outsider
permission, APCER từng attack/BPCER/APNRR/BPNRR, ever_authorized attack, wrong-owner
commands, first authentication latency, gesture→command latency, pipeline FPS,
byte/pin SPI. Lớp chưa đo ghi N/A/NOT_MEASURED. Một người với điện thoại giúp
chẩn đoán nhiều mặt, chưa là nghiệm thu nhiều người thật cùng làm cử chỉ.

## Trạng thái yêu cầu 8/9/10 hiện tại

| Yêu cầu | Trạng thái |
|---|---|
| YuNet/SFace/PAD CPU, đăng ký legacy, thử nghiệm cũ | ĐÃ KIỂM CHỨNG trong phạm vi log lịch sử; không đủ cho bốn danh tính |
| Registry4/import file/temporal candidate/nguồn RTSP/latest | ĐÃ TRIỂN KHAI CHƯA THỬ với bốn người/camera đích; phần mềm có tests |
| PAD ảnh/print/replay | ĐÃ KIỂM CHỨNG một số lượt lịch sử; non-response và replay104 LIVE vẫn là lỗi mở |
| Hand/pose/gesture thực và đường đi đúng owner trong app | CHƯA CÓ backend; adapter contract đã triển khai và test fixture |
| Mapper/MockTransport | ĐÃ TRIỂN KHAI CHƯA THỬ với giao thức thật; hiện NOT_CONFIGURED |
| Jetson SPI chân thật, STM32, motor, nhiều người cùng làm tay | CHƯA CÓ kiểm chứng; cần thiết bị/giao thức/người và upstream module |

Không có đủ đầu vào để tuyên bố đạt toàn bộ mốc8/9/10 hoặc điểm tối đa.
