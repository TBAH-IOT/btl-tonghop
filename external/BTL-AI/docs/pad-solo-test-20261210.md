# Đánh giá Face Anti-Spoofing — 80 lượt P01, ngày 10/12/2026

**Bảng phân loại sau lọc có 74 lượt: 19 LIVE, 55 SPOOF.** Theo yêu cầu sau khi
đo, tách sáu lượt UNKNOWN khỏi bảng phân loại và lưu riêng lý do loại. Bộ nguồn
có đủ 80/80 ID kế hoạch, không retry; tỷ lệ có kết quả binary là 74/80 = 92,5%.
Không quan sát lượt giả mạo nào được passive hoặc temporal classifier chấp nhận
LIVE. Hoàn tất lịch thử không phải xác nhận đạt chuẩn hoặc đạt điểm của giảng viên.

Phạm vi theo [TEST.md](../TEST.md): **một người P01, passive PAD + Temporal
Decision**. Không đo danh tính, active challenge, quyền điều khiển, cử chỉ hoặc
phần cứng. Không train/fine-tune hoặc thay checkpoint, ngưỡng, quality gate,
crop/preprocessing trong đợt đo này.

[Số liệu và mẫu số đầy đủ](evidence/pad-solo-test-20261210-summary.json) ·
[Số liệu sau lọc và danh sách loại](evidence/pad-solo-test-20261210-binary-summary.json) ·
[Đối chiếu log](evidence/pad-solo-test-20261210-checks.json).

Bước bàn giao: [kịch bản demo, nội dung trình bày và hồ sơ](pad-handoff-20261210.md).
[Bốn lượt diễn tập webcam](pad-demo-20261210.md) lưu riêng, không cộng vào 80 lượt này.
[Video minh chứng quay trong phiên riêng](pad-recorded-demo-20261210.md) cũng không
được cộng vào mẫu số của bộ test này.

## Bảng phân loại sau khi tách UNKNOWN

| Loại trình diện | Lượt được phân loại | LIVE | SPOOF |
|---|---:|---:|---:|
| Người thật | 19 | 19 | 0 |
| Ảnh in | 17 | 0 | 17 |
| Ảnh điện thoại | 19 | 0 | 19 |
| Video phát lại | 19 | 0 | 19 |
| Tổng | 74 | 19 | 55 |

Quy tắc lọc: chỉ lấy trial có `final_decision` là `LIVE` hoặc `SPOOF`, không
lọc theo việc dự đoán đúng hay sai. Đây là **lọc theo kết quả sau đo**, không
phải một tập 74 mẫu đã được xác nhận chất lượng độc lập trước khi đo. Các frame
UNKNOWN bên trong 74 trial vẫn được giữ để kiểm tra diễn biến theo thời gian.

APCER theo loại lần lượt 0/17, 0/19, 0/19; BPCER 0/19. Binary accuracy là
74/74 = 100% **trên phần đã có kết quả phân loại**. Sáu lượt bị loại không biến
thành lượt đúng; chỉ số này không phải accuracy trên toàn bộ 80 lần thử.
APNRR 5/60 = 8,33% và BPNRR 1/20 = 5% của bộ nguồn vẫn được báo riêng bên dưới.

Bản CSV riêng tư trong thư mục run: `binary_only/trials.csv` chứa 74 lượt,
`binary_only/excluded_trials.csv` chứa sáu lượt bị loại, giữ nguyên giá trị các
trường. Không sửa `trials.csv` hoặc `frame_predictions.csv` gốc. Danh sách ID,
hash nguồn và hash các bản xuất nằm trong JSON sau lọc được liên kết ở trên.

## Protocol và phiên bản đã cố định

Run `pad_test_20261210T080254_5c124bd3`, mã đo tại commit `e856e18`.
Pilot riêng `pad_pilot_20261210T071701_b088a361` đã được review và freeze trước
khi lập test; 29 attempt pilot không cộng vào 80 lượt này. Không dùng các metric
pilot lịch sử làm kết quả của test mới hoặc làm ablation trước/sau.

- MiniFASNetV2 ONNX: SHA256
  `b32929adc2d9c34b9486f8c4c7bc97c1b69bc0ea9befefc380e4faae4e463907`.
- YuNet: SHA256
  `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4`.
- Profile `temporal_negative_latch`; LIVE threshold 0.9, SPOOF threshold 0.2;
  crop scale 2.7, minimum crop scale 2.0 như cấu hình đã freeze. Score tăng theo
  lớp LIVE, không được diễn giải là xác suất đã hiệu chuẩn.
- Webcam laptop V4L2, khung hình 640×480, yêu cầu/driver báo 30 FPS; FPS xử lý
  thực đo ở phần hiệu năng. Mỗi lượt countdown 5 giây, đo khoảng 8 giây, reset
  trạng thái riêng; chỉ lưu log số liệu, không lưu ảnh/video webcam.
- Mỗi loại có 20 lượt. Các block bốn lượt được ấn định trước khi đo:

| Số cuối ID mỗi loại | Ánh sáng | Khoảng cách kế hoạch | Góc kế hoạch |
|---|---|---:|---:|
| 001–004 | normal | 60 cm | 0° |
| 005–008 | bright | 60 cm | -15° |
| 009–012 | low | 60 cm | +15° |
| 013–016 | normal | 45 cm | -15° |
| 017–020 | normal | 80 cm | +15° |

Người thử xác nhận bố trí trước từng block. Khoảng cách/góc/ánh sáng là khai báo
xấp xỉ, chưa đo độc lập bằng thước/góc/lux. Không suy ra đường cong hiệu năng
chính xác theo khoảng cách từ bảng kế hoạch này.

## Nguồn test và điều kiện cần lưu ý

Ảnh/video điện thoại lấy từ phiên T01 giữ riêng của P01; chọn theo tên file
trước khi chạy PAD, không chọn theo score test. Đã kiểm tra không trùng session,
source ID hoặc byte hash với E/V. Không decode file test để chọn template hoặc
điều chỉnh tham số. Chỉ webcam quan sát các lượt trình diện thực tế mới tạo
log PAD; video gốc không tự trở thành một lượt tấn công.

Video test 120 giây được lặp bằng stream copy từ cùng clip T01, không mã hóa
lại/resize; ba packet đầu có hash khớp nguồn. Nó giúp tránh clip kết thúc giữa
block, **không tạo nguồn độc lập mới**. Cả 20 lượt video đã được người thử xác
nhận sau từng block: có chuyển động liên tục, mặt thật ngoài khung. Đây là lời
xác nhận của người thử; không có raw recording để kiểm chứng độc lập.

Tờ ảnh in được người thử khai là mới, chưa dùng trong pilot. Chưa có file/hash
ảnh gốc của tờ giấy để chứng minh độc lập nguồn; giới hạn này áp dụng cho cả
20 lượt PRINT.

**T03_P01_018 có một frame detector báo hai mặt ở giây 5,304.** Người thử trả lời
“Không chắc hoặc không nhớ” liệu mặt thật có lọt vào. Giữ nguyên ground truth
SPOOF do khai báo trước đo và final UNKNOWN/MULTI_FACE_CONTAMINATION; đánh dấu
`PROTOCOL_UNVERIFIED`. Không suy rằng đó chắc chắn là mặt thật hoặc chắc chắn là
false positive của detector. Chưa có 80 lượt đều xác minh được điều kiện.

## Đối chiếu bộ nguồn: đủ 80 lượt, gồm phần đã loại

| Loại trình diện | Lượt | LIVE | SPOOF | UNKNOWN | NO_FACE | ERROR |
|---|---:|---:|---:|---:|---:|---:|
| Người thật | 20 | 19 | 0 | 1 | 0 | 0 |
| Ảnh in | 20 | 0 | 17 | 3 | 0 | 0 |
| Ảnh điện thoại | 20 | 0 | 19 | 1 | 0 | 0 |
| Video phát lại | 20 | 0 | 19 | 1 | 0 | 0 |
| Tổng | 80 | 19 | 55 | 6 | 0 | 0 |

![Kết quả đủ 80 lượt, giữ non-response](evidence/pad-solo-test-20261210-outcomes.png)

| Chỉ số | Tử số/mẫu số | Kết quả |
|---|---|---:|
| APCER PRINT, chỉ binary | 0/17 | 0% |
| APCER PHONE_PHOTO, chỉ binary | 0/19 | 0% |
| APCER REPLAY_VIDEO, chỉ binary | 0/19 | 0% |
| BPCER, chỉ binary | 0/19 | 0% |
| APNRR, giả mạo không phản hồi | 5/60 | 8,33% |
| BPNRR, người thật không phản hồi | 1/20 | 5% |
| Từng temporal LIVE khi nhãn thật SPOOF | 0/60 | 0% |
| Non-response toàn bộ | 6/80 | 7,5% |

Không có frame passive LIVE trong 60 lượt mang nhãn SPOOF. Sticky
`ever_accepted_live` của temporal classifier cũng bằng false cho cả 60 lượt.
Các con số này chưa đo quyền điều khiển của hệ thống đầy đủ.

Confusion trên **74 lượt binary**, positive=SPOOF: TP=55, FN=0, FP=0, TN=19;
loại riêng 6 non-response. Precision/recall/F1/accuracy binary đều 100% có điều
kiện trên 74 lượt; APCER_worst/mean và ACER nội bộ bằng 0%. **Đây không phải
accuracy 100% trên 80 lượt hoặc ngoài thực tế.** Số mẫu nhỏ, lặp cùng người và
cùng phương tiện tấn công không chứng minh chống giả mạo tuyệt đối.

Cả 20 lượt người thật từng có temporal LIVE, nên metric sticky
`bona_fide_denial_rate` là 0/20. Tuy vậy, T01_P01_013 cuối lượt là UNKNOWN, vẫn
được tính vào BPNRR 1/20 và tỷ lệ người thật không có final LIVE 1/20. Không dùng
sticky flag để đổi nhãn cuối hoặc suy rằng đã được cấp quyền điều khiển.

### Thống kê phụ khi tách lượt chưa xác minh điều kiện

JSON kèm có thêm một view 79 lượt, chỉ tách T03_P01_018 khỏi mẫu số phân tích:
19 LIVE, 55 SPOOF, 5 UNKNOWN; APNRR 4/59 = 6,78%, BPNRR 1/20 = 5%; APCER/BPCER
binary giữ các mẫu số như trên. **Chênh lệch do cách xét điều kiện, không phải
cải tiến thuật toán.** Bảng đối chiếu/CSV gốc/biểu đồ vẫn giữ đủ 80 lượt và cả
6 UNKNOWN; bảng phân loại sau lọc ở đầu báo cáo chỉ có 74 lượt.

## Hiệu năng và độ trễ

Đã ghi **12.267 frame / 642,260 giây đo thực tế**. Countdown và warmup không
thuộc thời gian này. Có 10.248 frame được chấm PAD score; các frame bị quality,
context hoặc detection từ chối không bị gán inference time bằng 0.

| Phép đo | Mẫu | p50 | p95 |
|---|---:|---:|---:|
| PAD inference | 10.248 frame có score | 3,023 ms | 4,489 ms |
| Detection/PAD pipeline | 12.267 frame | 24,949 ms | 33,130 ms |
| Hàm temporal decision | 12.267 frame | 0,445 ms | 0,543 ms |
| Cửa sổ trial | 80 trial | 8027,709 ms | 8058,067 ms |

FPS tổng hợp **19,10**; theo nhóm: người thật 22,26, PRINT 17,88, PHONE_PHOTO
18,63, REPLAY_VIDEO 17,64. FPS bao gồm acquisition/UI/I/O; pipeline không gồm
các phần đó và hàm decision. Không đổi FPS thành latency bằng phép nghịch đảo.

Độ trễ quyết định binary đầu tiên, tính từ host arrival của frame đầu đủ
quality, được báo riêng:

| Nhóm | Có quyết định binary trong lượt | p50 | p95 |
|---|---:|---:|---:|
| Người thật | 20 | 327 ms | 373,8 ms |
| PRINT | 17 | 319 ms | N/A |
| PHONE_PHOTO | 20 | 323,5 ms | 2112,85 ms |
| REPLAY_VIDEO | 19 | 349 ms | N/A |

p95 chỉ báo khi có ít nhất 20 mẫu theo policy của bộ đo. N bao gồm các lượt từng
có binary rồi cuối UNKNOWN; các lượt không từng có binary không bị gán latency
bằng 0. Đây không phải sensor-to-command latency. T01_P01_013 có frame đủ quality
đầu ở khoảng 1641 ms từ frame đầu và từng LIVE ở 1917 ms; cuối lượt vẫn UNKNOWN.
PHONE_PHOTO010 mất 6974 ms sau frame đầu đủ quality; REPLAY_VIDEO013 mất 3647 ms.
Chưa thể coi mọi lượt đều xác nhận nhanh chỉ vì median thấp.

## Sáu lượt loại khỏi bảng phân loại và bằng chứng

| Trial | Nhãn thật | Lý do cuối và bằng chứng |
|---|---|---|
| T01_P01_013 | LIVE | INSUFFICIENT_CONTEXT: 160/199 frame; chỉ 39 frame có score. Mặt đủ nét nhưng crop tối thiểu không vừa khung. Từng LIVE không thay final UNKNOWN. |
| T02_P01_001 | SPOOF/PRINT | 152/152 frame BLUR, không có PAD score; có 1 frame đồng thời LOW_CONFIDENCE. |
| T02_P01_006 | SPOOF/PRINT | SMALL_FACE 132/133 frame, BLUR 75 frame; không có score. |
| T02_P01_008 | SPOOF/PRINT | SMALL_FACE 144/146 frame, BLUR 13 frame; không có score. |
| T03_P01_018 | SPOOF/PHONE_PHOTO | Một frame báo nhiều mặt; final MULTI_FACE_CONTAMINATION. Người thử không nhớ rõ, điều kiện chưa xác minh. |
| T04_P01_001 | SPOOF/REPLAY_VIDEO | NO_FACE 48 frame, LOW_QUALITY/SMALL_FACE 80 frame; chỉ 2/130 frame có score. Không đủ bằng chứng ổn định để final SPOOF. |

Các cờ quality có thể chồng nhau; không cộng thành số frame độc lập. Không hạ
ngưỡng, ép crop hoặc chuyển UNKNOWN thành SPOOF để giảm non-response. Các frame
gray/quality skip trong những lượt cuối SPOOF vẫn còn trong log.

Log xác nhận các vấn đề mờ, mặt nhỏ, thiếu vùng crop, mất phát hiện và nhiều
mặt. **Chưa có phép đo chói/phơi sáng để khẳng định ánh sáng quá chói gây ra
cả sáu lượt.** Đặc biệt, T01_P01_013 đủ nét nhưng thiếu vùng crop;
T03_P01_018 có điều kiện nhiều mặt chưa xác minh. Việc tách UNKNOWN chỉ thay
đổi cách trình bày, không chứng minh chất lượng thuật toán đã cải thiện.

## Kiểm tra, nguồn bằng chứng và khả năng chạy lại

- Bản lọc: kiểm tra đủ 74 ID được chọn và 6 ID bị loại, không trùng/thiếu ID;
  từng trường CSV xuất khớp nguồn. Tính lại metric/mẫu số, kiểm tra hash dữ liệu
  gốc và cấu hình không đổi. Kết quả PASS lưu ở `binary_only/view_checks.json`.
- Replay nhân quả đủ 12.267 frame: đối chiếu từng prefix, track/epoch, score gate,
  sticky acceptance và trạng thái cuối với Temporal Decision gốc, đều khớp.
- Đủ 80 ID kế hoạch, không retry, không pending trial. Giữ các nhãn/thất bại và
  nguyên giá trị số; fingerprint code/config/model/environment khớp khi kết thúc.
- Kiểm tra 20 snapshot block: frame CSV khớp byte prefix chính xác. Trial writer
  lưu lại CSV atomically và chuẩn hóa distance/angle sang float ở lượt kế tiếp;
  tái tạo riêng cách ghi số của dòng cuối trong bộ nhớ để đối chiếu hash lịch
  sử. Cả 20 hash khớp, giá trị số không đổi. Không chỉnh CSV gốc để làm khớp hash.
- Hash pilot đã freeze, file nguồn test và helper đều khớp. Báo cáo chỉ chứa số
  liệu, không chứa ảnh mặt, template, đường dẫn cá nhân hoặc khóa truy cập web.
- Regression phần mềm gần nhất của cùng mã suy luận: [640 test PASS](evidence/collection-quality-tests.txt).
  Đợt này không sửa mã suy luận nên không chạy lại bộ đó; bằng chứng mới là đo
  webcam và kiểm tra log nêu trên, không lấy unit test thay nghiệm thu PAD.

Bằng chứng cục bộ riêng tư nằm trong
`reports/pad_single_member_test_20261210T080253Z/`: `config.json`, `manifest.json`,
`trials.csv`, `frame_predictions.csv`, 20 snapshot block, 5 xác nhận video,
`phone_photo_018_operator_review.json`, `final_reviewed_metrics.json`,
`final_integrity_checks.json` và `completion_review.json`. `metrics.json`/`REPORT.md`
tự động dùng nhãn gốc; cần đọc cùng báo cáo này để biết lượt chưa xác minh.

Lệnh báo cáo đã kiểm tra, không mở webcam hoặc sửa CSV:

```bash
bash scripts/eval_pad.sh report --run-dir reports/pad_single_member_test_20261210T080253Z --no-plots
```

Commit bàn giao báo cáo sau đợt đo không sửa fingerprint lịch sử `e856e18`.
Fingerprint có commit nên không thêm lượt vào run cũ bằng commit bàn giao mới;
nếu cần đo thêm, lập run mới và review cấu hình tương ứng.

## Kết luận trong phạm vi phần PAD

Có log thật cho đủ bốn nhóm và không quan sát giả mạo được classifier chấp nhận
LIVE trong các trường hợp đã thử. Còn sáu non-response, một điều kiện chưa xác
minh, các lượt chậm và giới hạn một người/phương tiện lặp lại. Chưa đo active
challenge, thiết bị màn hình khác hoặc Jetson/IP camera, không suy ra mốc điểm.

Bước tiếp theo là đóng gói báo cáo/demo phần PAD với giới hạn này. Nếu cải thiện
Quality/Crop/Temporal, dùng validation mới, ablation từng yếu tố và test chưa
được xem của phiên bản mới; không tune checkpoint/threshold bằng bộ test vừa đo.
Không có raw camera crops trong đợt này để tự chuyển thành dữ liệu train.
