# Giai đoạn 5 — candidate temporal trong realtime

`FacePipeline(..., optimization=record)` nối profile có sẵn với
`TrackLivenessChecker`; CLI `--temporal-profile temporal_rolling` hoặc profile
Temporal khác chọn tường minh. Không bật candidate ngầm ở liveness/auth legacy.
Record cấu hình hiệu lực được ghi trong observation diagnostics.

Mỗi `(track_id, continuity_epoch)` sở hữu TemporalDecision và ActiveChallenge
riêng. PAD được đo cả trên ứng viên UNKNOWN để chẩn đoán người thật cạnh ảnh
điện thoại; challenge chỉ mở cho identity được xác nhận. Mặt khác lọt vào crop
ngữ cảnh PAD khiến PAD_CROP_OTHER_FACE và khóa trước inference. Tái sử dụng crop
checkpoint gốc; không căn chỉnh bằng crop SFace, không lấy bằng chứng mặt cạnh.

Challenge bắt đầu ở raw LIVE đầu tiên của ứng viên hợp lệ, cùng thời gian
Temporal đang tích lũy. Gray có score và chất lượng hiện tại có thể tiếp tục
challenge; kết quả tổng hợp vẫn UNCERTAIN nếu Temporal hiện tại không LIVE.
SPOOF/veto hoặc mất quality/track/epoch/identity/freshness hủy tiến độ phù hợp.
Không ghép thao tác giữa người. Deadline challenge cố định, không dùng deadline
rolling của temporal làm token xác thực mới ở mỗi frame. Policy authorization
vẫn kiểm chính frame hiện tại; không có gesture/motor trong module này.

```bash
bash scripts/run.sh liveness --config config/team_liveness.yaml --gallery data/processed/gallery_team_v4/members.npz --temporal-profile temporal_rolling --seconds 60
```

Lệnh trên cần gallery thật và người bố trí; mới kiểm cú pháp/help và test phần
mềm, chưa chạy webcam theo candidate. [58 regression PASS](evidence/team-temporal-tests.txt)
kiểm per-track/unknown/spoof-veto/gray/crop-other-face/stale/backend-error cùng
suite auth/challenge hiện có. Fixture EXAMPLE_ONLY không là PAD trial. Không
chọn profile tốt nhất từ vài lượt, không sửa threshold/model. Độ trễ/BPNRR mới
cần phiên validation; replay104 LIVE chưa tái tạo bằng clip nguồn được xác nhận.
