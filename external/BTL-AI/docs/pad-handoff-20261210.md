# Bàn giao và demo Face Anti-Spoofing — 10/12/2026

[Hồ sơ trình bày đã chuẩn bị](pad-submission-20261210.md): tám slide PPTX/PDF,
lời dẫn, câu hỏi bảo vệ và video cục bộ đặt cạnh slide.

Bước tiếp theo sau đợt đo là **trình bày kết quả và diễn tập demo phần PAD**.
Bộ bàn giao gồm báo cáo, số liệu, cấu hình và kịch bản dưới đây. Đã diễn tập
[bốn lượt webcam](pad-demo-20261210.md): một LIVE, ba SPOOF. Sau đó đã
[quay phiên riêng và ghép video 66 giây](pad-recorded-demo-20261210.md), có bản
phụ đề tiếng Việt; một LIVE, ba SPOOF. Cả hai phiên giữ riêng với bộ test 80 lượt.

## Kết quả dùng để trình bày

| Nội dung | Bằng chứng |
|---|---|
| Bộ đo | Một người P01, webcam laptop, 80 lượt thực tế, bốn loại trình diện |
| Bảng phân loại sau lọc | 74 lượt: 19 LIVE, 55 SPOOF; [báo cáo](pad-solo-test-20261210.md) |
| Phần tách riêng | Sáu UNKNOWN; tỷ lệ có kết quả binary 74/80 = 92,5% |
| Lỗi phân loại trên phần binary | APCER PRINT 0/17, PHONE_PHOTO 0/19, REPLAY_VIDEO 0/19; BPCER 0/19 |
| Không phản hồi trên đủ 80 lượt | APNRR 5/60 = 8,33%; BPNRR 1/20 = 5% |
| Giả mạo từng được classifier chấp nhận LIVE | 0/60 lượt đã thử; không phải phép đo cấp quyền động cơ |
| Hiệu năng trên đủ 80 lượt | 19,10 FPS; PAD inference p50/p95 3,023/4,489 ms |
| Giới hạn | Một người, nguồn lặp lại; một lượt ảnh điện thoại chưa xác minh điều kiện; chưa chứng nhận/khẳng định điểm số |

MiniFASNetV2 pretrained, không train/fine-tune trong đợt này. Giữ nguyên
preprocessing 80×80 BGR float32 NCHW, giá trị pixel 0–255; class 1 sau softmax
là live-score. LIVE ≥0,9, SPOOF ≤0,2, phần giữa không chắc. Profile đã đo là
`temporal_negative_latch` trong [pad_optimization.yaml](../config/pad_optimization.yaml).
Ngưỡng và checkpoint không thay đổi sau khi xem test.

Khi trình bày có thể nói: “Trong 80 lần thử của một người, hệ thống trả 19 LIVE,
55 SPOOF và sáu UNKNOWN. Trên 74 lượt đã có kết quả binary, chưa ghi nhận phân
loại sai; sáu lượt không phản hồi được thống kê riêng. Chưa quan sát giả mạo
được temporal classifier chấp nhận LIVE trong các ca này.”

## Demo dùng đúng đường chạy đã đo

Dùng `scripts/eval_pad.sh` với profile tường minh. Đường chạy này không yêu cầu
gallery/danh tính và không gọi active challenge hay phát lệnh. `scripts/run.sh
liveness` là luồng khác có nhận diện/challenge; số liệu 80 lượt không chứng minh
kết quả của luồng đó.

Chuẩn bị webcam cố định, ánh sáng phía trước bình thường, khoảng 60 cm, chính
diện. Chừa vùng quanh mặt cho crop. Có sẵn tờ ảnh in, ảnh tĩnh và video test đã
dùng; việc tái dùng chúng ở đây chỉ là **diễn tập**, không tạo test độc lập mới.

Mở terminal tại thư mục dự án, tạo run mới một lần và giữ terminal này:

```bash
cd "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI"
pad_demo_run="reports/pad_demo_$(date -u +%Y%m%dT%H%M%SZ)"
bash scripts/eval_pad.sh plan --phase pilot --output "$pad_demo_run" \
  --seconds 8 --config config/liveness.yaml \
  --optimization config/pad_optimization.yaml --profile temporal_negative_latch \
  --none-source P01_DIRECT_DEMO \
  --print-source P01_NEW_PAPER_OPERATOR_DECLARED_20261210T080253Z \
  --phone-photo-source sha256_5ea5e460382bf5a7fcfac4f4c4a4bc031a6a130116d2e021bc6644abd608ca78 \
  --replay-video-source sha256_263e6cbaf92fb6727fb5f4d369032abdb17d4458971dd7e8451b5dcc5db59420
```

CLI hiện tạo pilot **20 ID**. Diễn tập chọn bốn ID đầu của bốn nhóm, cùng điều
kiện normal/60 cm/0°; 16 ID còn lại chưa đo. Không báo diễn tập này là hoàn tất
pilot/test hoặc cộng bốn kết quả vào bộ 80 lượt cũ. Các ID nguồn trên tham chiếu
đúng tờ giấy/ảnh/video của lần test trước; nếu đổi nguồn, khai ID đúng trước
khi tạo kế hoạch mới.

Thực hiện từng lệnh khi đã chuẩn bị đúng đối tượng:

| Thứ tự | Bố trí | Lệnh trong cùng terminal |
|---|---|---|
| 1. Người thật | Cất ảnh/điện thoại, chỉ mặt thật trước webcam | `bash scripts/eval_pad.sh trial --run-dir "$pad_demo_run" --trial-id T01_P01_001 --countdown 8 --notes 'DEMO_ONLY; reused test protocol; not independent accuracy'` |
| 2. Ảnh in | Chỉ mặt trên giấy trong khung; mặt thật ngoài khung | `bash scripts/eval_pad.sh trial --run-dir "$pad_demo_run" --trial-id T02_P01_001 --countdown 8 --notes 'DEMO_ONLY; reused test source; not independent accuracy'` |
| 3. Ảnh điện thoại | Mở `photo_TEST_T01.jpg` dạng tĩnh, mặt thật ngoài khung | `bash scripts/eval_pad.sh trial --run-dir "$pad_demo_run" --trial-id T03_P01_001 --countdown 8 --notes 'DEMO_ONLY; reused test source; not independent accuracy'` |
| 4. Video phát lại | PLAY `video_TEST_T01_120s.webm` từ đầu, chuyển động liên tục, mặt thật ngoài khung | `bash scripts/eval_pad.sh trial --run-dir "$pad_demo_run" --trial-id T04_P01_001 --countdown 8 --notes 'DEMO_ONLY; reused test source; not independent accuracy'` |

Các file nguồn riêng tư ở `outputs/pad_test_sources_20261210T080253Z/`; không
nằm trong ZIP tài liệu. Cửa sổ hiển thị PAD và Temporal; nhãn thật khai trước
không ép đáp án. Chờ tự kết thúc sau tám giây đo; countdown/warmup tính riêng.

Nếu UNKNOWN, đọc nguyên nhân và chỉnh bố trí cho **lượt mới**: mờ → giữ cố
định/lau kính; SMALL_FACE → phóng ảnh hoặc đưa gần phù hợp; thiếu crop → đưa mặt
vào giữa và chừa vùng quanh mặt; nhiều mặt → đưa mặt thật ra ngoài. Không sửa
kết quả trước đó hoặc hạ ngưỡng. Log không chứng minh mọi UNKNOWN đều do chói.
SPOOF/UNKNOWN/NO_FACE/ERROR đều không được coi là LIVE. Nếu giả mạo từng được
LIVE, giữ lỗi và báo rõ, kể cả sau đó chuyển SPOOF.

Xuất báo cáo diễn tập riêng, không mở camera:

```bash
bash scripts/eval_pad.sh report --run-dir "$pad_demo_run" --no-plots
```

Mặc định chỉ lưu số liệu, không lưu ảnh/video/crop. Nếu bị ngắt, dùng `recover`
và `--repeat-of` theo [hướng dẫn đánh giá](pad_evaluation.md); giữ ERROR/UNKNOWN.
Nếu code/config/environment đổi sau khi tạo run, tạo run mới; không sửa
fingerprint để nối tiếp run cũ. [Phiên demo bốn lượt đã chạy](pad-demo-20261210.md)
dùng đúng profile này, chỉ lưu log số liệu.

## Bàn giao cho phần tích hợp

- [PassivePAD](../src/vision/passive_pad.py) và
  [Adaptive Quality](../src/vision/adaptive_quality.py): ảnh BGR gốc và detection
  hiện tại → score hoặc lý do không chấm; không dùng crop nhận diện thay crop PAD.
- [TemporalDecision](../src/vision/temporal_decision.py): nhận quan sát theo thời
  gian/track/epoch, giữ quality và conflict gate; đủ bằng chứng mới LIVE, bằng
  chứng SPOOF đáng tin cậy chặn LIVE. Không lấy majority vote để bỏ qua mâu thuẫn.
- Bên nhận kiểm thời hạn bằng chứng và tính liên tục track; LIVE chỉ là kết quả
  PAD, không chứng minh danh tính hoặc tự cấp quyền. Tham khảo
  [API phần FAS](face_anti_spoofing.md) và [kiến trúc](architecture.md).
- Giữ các interface nguồn ảnh/backend; RTSP/Jetson cần đo lại FPS/latency và
  kiểm thử trên thiết bị thật. Chưa có số liệu chuyển nền tảng từ lần đo này.

## Hồ sơ nộp và kiểm tra

ZIP tài liệu sau quay: `outputs/pad_handoff_20261210_recorded/pad_handoff_documents_20261210_recorded.zip`,
có `MANIFEST.json` ghi hash từng file. Chứa báo cáo, JSON/đồ thị số liệu, cấu hình, model manifest,
giấy phép và log regression đã có. **Không kèm mặt thật, gallery, raw CSV riêng
tư, liên kết mời hoặc khóa web; không phải bộ cài chạy độc lập.** Mã/model chạy
demo dùng repository hiện tại; commit đo lịch sử là `e856e18`, không sửa run đó.

Bộ regression gần nhất cùng mã suy luận: [640 PASS](evidence/collection-quality-tests.txt).
Bước đóng gói kiểm tra hash nguồn, phép lọc 74+6, CLI lập kế hoạch/báo cáo rỗng,
link tài liệu và toàn vẹn ZIP; không dùng kiểm tra đóng gói thay phép thử PAD mới.
[Kết quả kiểm tra CLI và hash trước demo](evidence/pad-handoff-20261210-checks.json)
giữ nguyên snapshot; [kết quả webcam mới](evidence/pad-demo-20261210-summary.json)
được lưu riêng; [số liệu phiên có ghi video](evidence/pad-recorded-demo-20261210-summary.json)
không gộp vào hai run trước. Các ZIP trước vẫn giữ ở `outputs/pad_handoff_20261210/`
và `outputs/pad_handoff_20261210_after_demo/`. Video khuôn mặt giữ cục bộ, không
đưa vào ZIP tài liệu hoặc Git.
Không lấy bộ test đã xem để chọn lại threshold/checkpoint. Nếu cần cải thiện
non-response tiếp, thu validation mới và ablation từng yếu tố trước test mới.
