# Giai đoạn 6 — protocol50 và journal

Tái sử dụng `run_trial`, `check_run`, `choose_trial`, CSV validator, metrics và
recover có sẵn. `plan-team` tạo manifest50, hỗ trợ schema lịch sử không đổi:
10 LIVE operator_001 (không suy membership), 5 PHONE_PHOTO và 5 REPLAY_VIDEO cho
mỗi ID nhóm. Source người nhận diện không phải người trình diện. PRINT=0,
NOT_TESTED, APCER PRINT=N/A. Protocol solo vẫn khóa cả trial khi multi-face,
giữ ngắt/lỗi và liên kết retry. Không tự mở webcam.

Planner cần ảnh gốc và video gốc đã review của cả bốn người ở split validation;
thiếu một người/loại thì báo thiếu, không tạo trial giả. `tools.collection_kit`
label file gốc; cần thêm ảnh gốc trong phiên V/T cùng clip để làm PHONE_PHOTO.
Nguồn được lặp5 lượt nếu ít file, giữ cùng source ID; các lượt có tương quan.

```bash
bash scripts/eval_pad.sh plan-team --output reports/team50_pilot_v1 --config config/team_liveness.yaml --assets data/manifests/remote_v1.json --root data/raw/remote_collection_v1 --operator-id operator_001 --operator-session op_V01 --camera-id laptop_webcam --display-id phone_01 --seconds 8 --profile temporal_negative_latch
bash scripts/eval_pad.sh trial --run-dir reports/team50_pilot_v1 --countdown 8
bash scripts/eval_pad.sh trial --run-dir reports/team50_pilot_v1 --repeat-of TRIAL_ID_THUC --countdown 8
bash scripts/eval_pad.sh recover --run-dir reports/team50_pilot_v1
bash scripts/eval_pad.sh report --run-dir reports/team50_pilot_v1 --no-plots
bash scripts/eval_pad.sh ablate --run-dir reports/team50_pilot_v1 --output reports/team50_ablation_v1
```

Đây là cú pháp đã triển khai; chưa chạy plan thật vì còn thiếu ba bộ source.
Test chỉ tạo plan trên EXAMPLE_ONLY asset ở thư mục tạm; không decode dữ liệu
đó thành kết quả PAD. CLI help được kiểm tra, trial thật cần người bố trí.

Sau review validation, freeze không tuyên bố accuracy pass. Test giữ riêng dùng
nguồn test cùng cấu hình/source code đã chốt và **phiên operator mới**:

```bash
bash scripts/eval_pad.sh freeze --run-dir reports/team50_pilot_v1 --note "REVIEW_THUC_VE_NHAN_LOI_POLICY"
bash scripts/eval_pad.sh plan-team --phase test --validation reports/team50_pilot_v1 --output reports/team50_test_v1 --config config/team_liveness.yaml --assets data/manifests/remote_test_v1.json --root data/raw/remote_collection_v1 --operator-id operator_001 --operator-session op_T01 --camera-id laptop_webcam --display-id phone_01 --seconds 8 --profile temporal_negative_latch
```

Test planner từ chối thiếu freeze, đổi fingerprint/cửa sổ hoặc trùng source ID,
content hash, source session/operator session với pilot. Không rename source cũ
thành source mới. Lịch sử đang có vẫn đọc để report, còn thu tiếp sau sửa code
phải tạo run validation mới thay vì ghi fingerprint cũ.

Metadata mới tách ever_passive_live/ever_temporal_live. ever_authorized và
 ever_command_emitted là null/NOT_MEASURED trong runner PAD. Recovery giữ sticky
flag đúng lớp từ journal, không lấy raw LIVE làm authorized hoặc temporal LIVE.
Report tái kiểm prefix Temporal như cũ và thêm per_person/all-attempt/planned-only;
UNKNOWN/ERROR/NO_FACE giữ non-response. Trial window ~8s không phải thời gian
đến LIVE đầu. Kết quả file hoặc displayed photo không là trực tiếp4người thật.

Journal gốc rewrite snapshot+fsync mỗi frame. Đã đo [480 lần ghi](evidence/team-journal-benchmark.json)
trên fixture numeric2KB/frame,160frame/lượt×3: p50~1.40ms,p95~2.90ms,max~4.73ms,
~83.6MB ghi. Đây là I/O cục bộ, không FPS camera/Nano. Chưa đủ bằng chứng nó là
bottleneck chính nên giữ durability/recovery, không thêm batch làm mất transient
acceptance. Nano cần benchmark đĩa thật; nếu tối ưu, phải test hard-kill/recovery.

[Regression](evidence/team-protocol-tests.txt) bao gồm legacy20, team50, nguồn
bị đổi, missingperson, retry/recover, thiếu PRINT, frame-prefix validation và
atomic derived-output bảo toàn CSV. Không có lượt thực nghiệm mới được tạo.
