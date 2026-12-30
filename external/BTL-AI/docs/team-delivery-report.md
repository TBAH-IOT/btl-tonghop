# Bàn giao phần mềm và thu dữ liệu nhóm — 09/12/2026

Đã thực hiện các phần độc lập bằng source thật, lưu checkpoint theo giai đoạn.
Người dùng xác nhận mới có dữ liệu Huấn, thiếu ba người còn lại; chủ sở hữu
member_001 chưa được xác nhận. Bộ thu từ xa đã chuẩn bị cho cả bốn ID, chưa có
gallery bốn người hoặc camera trial mới. Ưu tiên tiếp theo là nhận đúng E/V/T,
đăng ký template SFace rồi validation; chưa train/fine-tune hay thay checkpoint.

## Baseline và kết quả sửa

Baseline `deaa937`, working tree sạch; [580 test đạt](evidence/team-baseline-tests.txt).
Kiểm cuối [620/620 PASS](evidence/team-final-tests.txt), 0 failure/skip,
19.100s cho toàn bộ test phần mềm. Không dùng số test làm số trial PAD.
Không mở camera/RTSP/SPI, không thu hoặc upload ảnh mặt. Ba model và bảy YAML
cũ giữ SHA256; 16 input lịch sử giữ từng byte: [integrity](evidence/team-history-integrity.json).
Baseline/gallery cũ 30×128 vẫn giữ, không tự gán danh tính.

| Giai đoạn/checkpoint | Thực hiện và kiểm chứng | Còn thiếu |
|---|---|---|
| 0 `e45a1ec` | map đường gọi, config/model/source/hash, test baseline thật | thiết bị target |
| 1–2 `a0a89e7` | duplicate/out-of-order frame bị chặn; gap reset identity; log hình học/quality/crop ảnh gốc | annotation/pixel để đo recall/jitter hoặc chọn detector smoothing |
| 3–4 `f365c68` | registry4+legacy, loader team config, kiểm split/source/hash, prepare/review/publish gallery mới, eval file | ba bộ dữ liệu và review danh tính/người đồng ý |
| 5 `a1b027b` | candidate realtime temporal riêng track/epoch, challenge song song, crop-other-face gate | webcam validation/replay nguồn đã lọt trước đây |
| 6 `75cf789` | planner50, retry/recover, lớp acceptance riêng, per_person/PRINT N/A, đo journal | nguồn ảnh/video4 người; chưa tạo pilot giả để bù |
| 7–8 `562d326` | explicit pose/wrist ownership contract, active controller, mapper/mock; RTSP/latest source và probe Nano | pose/gesture model nhóm, giao thức thầy, Jetson/camera/STM32 thật |
| 9 | matrix A–L/rubric, regression và hướng dẫn vận hành | manual nhiều người và đo SPI chân thật |

## Nguyên nhân đã xác minh và giả thuyết

[Numeric diagnosis](evidence/team-observation-diagnosis.json), không chạy lại model:

- Pilot cũ3.377 frame:1.917 có score,1.131 LOW_QUALITY,111 context,218 NO_FACE.
  Không có subreason/pixel đầy đủ ở pilot; không quy mọi lỗi cho detector.
- Audit khoảng cách2.968 frame đã lưu:928 LOW_QUALITY,58 NO_FACE,5 MULTI_FACE,
  1.977 score (829 LIVE/739 SPOOF/409 gray). Quality subreasons theo detection:
  SMALL_FACE720,LOW_CONFIDENCE295,BLUR5,FRAME_EDGE23; các lý do có thể trùng.
  Đây là chẩn đoán frame lịch sử, không thêm trial/accuracy mới.
- Lỗi phần mềm tái lập: stage2 trước đây nhận cùng frame nhiều lần mà vẫn cộng
  identity stability. Nay duplicate ID/timestamp bị từ chối trước inference và
  xóa bằng chứng. Gap retention không giữ chuỗi identity cũ. Test before/after
  ở [observation report](team-observation.md).
- Luồng PAD mới chỉ dùng trong eval trước đây; realtime dùng counter liên tiếp
  và bỏ challenge khi gray, chỉ đo PAD khi identity đã được xác nhận. Candidate
  mới cho phép chẩn đoán raw PAD mọi current face, challenge tiến hành song song
  trên member phù hợp; vẫn cần current temporal LIVE để trả LIVE tổng hợp.
- Crop scale2.7 chứa lân cận có thể lấy bằng chứng mặt khác: đã thêm geometric
  guard trước inference. Đây là chặn tình huống rõ ràng và test fixture, chưa là
  phép đo APCER đám đông hoặc giải pháp segmentation tối ưu.
- Glare, camera native buffer, NMS mất mặt đứng sát, bbox/landmark jitter thật,
  hoán đổi người hoàn toàn giữa hai frame còn thiếu pixel/annotation. Không tự
  hạ ngưỡng, upscale, EMA, bỏ veto hoặc thay model dựa trên giả thuyết.

SFace hiện áp cả threshold cushion0.05 (ngưỡng score thực0.55) và inter-identity
margin0.05. Đã làm rõ hai nghĩa, test tie/UNKNOWN; không đổi matcher trên test.
MiniFASNet vẫn BGR float32 NCHW1×3×80×80 raw0–255, crop2.7/min2.0,
softmax class1; không dùng crop align của SFace hoặc score lớp thắng thay LIVE.

## So sánh trước/sau trong phạm vi dữ liệu hiện có

| Mục | Trước | Sau | Bằng chứng/giới hạn |
|---|---|---|---|
| Cùng frame cộng stable identity | được nhận ở stage2 | từ chối, không gọi encoder, reset | integration fixture |
| Registry/parser | chỉ member_001 | 4 ID ổn định và legacy | config/import tests |
| Import file | chưa có | review/split/provenance/atomic version | 44 regression chuyên biệt; chưa có source4 thật |
| Temporal realtime | eval-only candidate | CLI explicit, state riêng per-track | 58 regression, chưa đo camera BPNRR mới |
| Protocol solo | P01 pilot20/test80 | thêm protocol50 nhiều face_identity, operator riêng | legacy giữ; test thiếu nguồn/PRINT/recovery |
| Ownership/bytes | chưa có contract | ambiguity/controller/mapper/mock | fake pose và byte EXAMPLE_ONLY; không SPI thật |
| RTSP/latest | chỉ webcam đồng bộ | tùy chọn một-slot/age/timeout | fake source35 regression; driver/RTSP thật chưa thử |
| APCER/BPCER/APNRR/BPNRR mới | chưa đo | **chưa đo** | không công bố giảm lỗi từ unit test |
| FPS/latency camera/Nano mới | chưa đo | **chưa đo** | journal I/O p95~2.90ms không là pipeline benchmark |

[Baseline map](team-baseline.md), [data guide](remote-data-collection.md),
[temporal](team-temporal.md), [protocol](team-protocol.md),
[adapter/Nano/rubric](team-integration.md) ghi lệnh thật và giới hạn mỗi giai đoạn.
Model replay104 passive LIVE vẫn chưa tái kiểm chứng; không được coi đã sửa.

Các nhóm file đã sửa/thêm:

- Core: `src/config.py`, `src/app.py`, `src/session.py`,
  `src/vision/pipeline.py`, `liveness.py`, `observation.py`, `track_liveness.py`.
- Dữ liệu: `src/registry.py`, `src/dataset.py`, `config/team_*.yaml`,
  `tools/collection_kit.py`, `tools/member_files.py`.
- Đánh giá: `evaluation/team_protocol.py`, `cli.py`, `pad_protocol.py`,
  `pad_runner.py`, `pad_report.py`, `tools/benchmark_journal.py`.
- Tích hợp: `src/control/ownership.py`, `transport.py`, `src/camera/latest.py`,
  `rtsp.py`, `tools/jetson_probe.py`, `tools/diagnose_observations.py`.
- Tests: observation guard, member files, track liveness, team protocol,
  control contracts, stream sources; báo cáo/log và README/REPORT/progress.

Kiểm tra cuối bổ sung chặn bool làm confidence, hai authorization cùng identity
và việc dùng planner P01 để promote team50; hai regression mới nằm trong620.
Không thay các file model, config baseline hoặc manifest đã chốt.

## Lệnh vận hành và trạng thái chạy

Đã thực thi: `bash scripts/test.sh`, các suite giai đoạn; help của app/eval/import;
`tools.collection_kit create`; manifest trên bộ trống báo thiếu nguồn đúng kỳ vọng;
`tools.diagnose_observations`; `tools.benchmark_journal`; `python3 tools/jetson_probe.py`.
Import/plan/recover/report end-to-end đã chạy trong test bằng EXAMPLE_ONLY numeric
hoặc image fixture. Chưa chạy những lệnh cần gallery4/người/camera thực.

```bash
# Môi trường (chưa mở camera)
bash scripts/run.sh doctor
python3 tools/jetson_probe.py
# Sau khi nhận và review source
.venv/bin/python -m tools.collection_kit manifest --root data/raw/remote_collection_v1 --output data/manifests/remote_v1.json
.venv/bin/python -m tools.member_files validate --root data/raw/remote_collection_v1 --manifest data/manifests/remote_v1.json
```

Các lệnh import từng người/eval file ở data guide; plan50/trial/retry/recover/
ablate/report/freeze/held-out test ở protocol guide; integration/RTSP/Nano ở
adapter guide. Sau sửa source, tạo run validation mới; không tiếp tục run cũ
bằng cách sửa fingerprint/manifest. Ngưỡng/profile cần review validation trước
freeze; test giữ riêng cần source và session mới, nếu tune trên test phải thu lại.

## Người dùng cần bố trí

1. Gửi đúng gói zip cho từng người, nhận file gốc và phiếu session; review đúng
   identity/consent. Xác nhận legacy member_001 riêng nếu muốn ánh xạ sau này.
2. Thu ảnh và clip gốc V/T của cả4 cho photo/replay; chỉ có một người vận hành
   thì LIVE group chỉ mô tả người đó, không chứng minh bốn người trực tiếp qua camera.
3. Bố trí camera/điện thoại, trial mới; mặt thật ngoài hình khi thử attack,
   video PLAY liên tục. Chưa có giấy thì giữ PRINT NOT_TESTED trong protocol50.
4. Nhận pose/gesture interface/model từ thành viên phụ trách; nhận bảng cử chỉ,
   byte, SPI mode/clock/pins/packet/STOP từ giảng viên và thông tin Nano/JetPack.
5. Test nhiều người thật/tay và đo SPI/motor cần người, phần cứng, giao thức.
   Status chi tiết mốc8/9/10 ở [bảng rubric](team-integration.md).

Không có căn cứ cam kết điểm hoặc chống giả mạo tuyệt đối. Chất lượng source,
test giữ riêng, xử lý failure và minh chứng trên thiết bị thật quyết định phần
có thể nghiệm thu; số frame hoặc train loss đơn lẻ không thay những bằng chứng đó.
