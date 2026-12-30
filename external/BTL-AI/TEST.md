# TEST.md — Kế hoạch kiểm thử và đánh giá Face Anti-Spoofing

> **Dự án:** BTL AI — hệ thống điều khiển động cơ bằng cử chỉ và xác thực khuôn mặt (IP camera + Jetson + STM32).  
> **Phạm vi tài liệu:** **CHỈ** kiểm thử **Face Anti-Spoofing / Presentation Attack Detection (PAD)**.  
> **Giai đoạn hiện tại:** Ubuntu + webcam laptop; **chưa** yêu cầu IP camera, Jetson Nano, SPI hoặc STM32.  
> **Nhân sự kiểm thử hiện có:** **01 người duy nhất — P01 (chính người thực hiện BTL).** Chưa có P02/P03 tham gia.  
> **Trạng thái:** Kế hoạch kiểm thử; **chưa có số liệu thực tế** và **không được tự coi các mục tiêu là kết quả**.

---

## 1. Mục tiêu

Xây dựng bộ kiểm thử có thể **lặp lại, đo đếm, kiểm chứng và báo cáo** khả năng hệ thống phân biệt:

- **LIVE / BONA_FIDE:** Người thật đang trực tiếp xuất hiện trước webcam.
- **SPOOF / ATTACK:** Mặt được trình chiếu bằng **ảnh in**, **ảnh trên màn hình điện thoại**, **video phát lại**.
- **UNKNOWN / NO_FACE / ERROR:** Hệ thống thiếu thông tin, không phát hiện mặt hoặc gặp lỗi. **Không được coi những kết quả này là LIVE.**

Câu hỏi đánh giá cốt lõi:

1. Có trường hợp **mặt giả được cho là LIVE** hay không? Đây là lỗi bảo mật quan trọng nhất.
2. Có trường hợp **người thật bị từ chối** hay không?
3. Loại giả mạo nào hệ thống yếu nhất?
4. Ánh sáng, góc nhìn, khoảng cách và thời gian có làm thay đổi kết quả không?
5. Thời gian xử lý và FPS có đáp ứng chạy webcam thời gian thực không?
6. Có bằng chứng khách quan để trình bày với thầy ở phần **face anti-spoofing (mốc 9 điểm của BTL)** không? Mốc điểm này chỉ cho biết nội dung thầy chấm, **không phải bảo đảm đạt điểm**.

### Ngoài phạm vi hiện tại

- Không chấm tính đúng/sai của **Face Recognition** (nhận diện team member).
- Không chấm nhận diện **cử chỉ tay**.
- Không yêu cầu truyền byte qua **SPI** hoặc chạy **PWM/động cơ**.
- Phần PAD **không đánh giá danh tính hay tư cách thành viên team**. Hiện chỉ kiểm tra **P01**: P01 đứng trực tiếp trước webcam phải là `LIVE`; ảnh/video của P01 trình trước webcam phải là `SPOOF`. Khi có người khác tham gia, họ đứng trực tiếp trước webcam cũng phải là `LIVE` bất kể thuộc team hay không.

---

## 2. Nguyên tắc bắt buộc khi triển khai test

1. **Không tự ý sửa thuật toán/model/weights để làm đẹp kết quả** trong lúc chạy bộ test cố định.
2. Trước khi test: cố định phiên bản mã nguồn, checkpoint, ngưỡng (`threshold`), xử lý nhiều frame và cấu hình camera; ghi vào báo cáo.
3. **Tách dữ liệu huấn luyện, validation và test.** Không dùng video/ảnh test để train, tune threshold hoặc chọn checkpoint.
4. Một lượt thử (trial) là **một lần trình diện trong một phiên**, không được đếm 300 frame liên tiếp thành 300 lượt thử độc lập.
5. **Ghi nhận cả các lần sai, lỗi camera, mất mặt, không có kết quả.** Không xóa lượt thất bại để tăng accuracy.
6. Phải lưu nhãn thật (`ground_truth`) do người kiểm thử thiết lập, **không dùng dự đoán của mô hình làm ground truth**.
7. **Không tự suy ra score là xác suất LIVE:** xác nhận ý nghĩa và chiều tăng/giảm của score trong code trước khi áp dụng ngưỡng.
8. Chạy đánh giá người thật, ảnh in, ảnh điện thoại, video phát lại bằng **cùng phiên bản model và cùng chính sách quyết định**.
9. Quyết định thực tế của hệ thống phải **fail closed**: `UNKNOWN`, `NO_FACE`, `ERROR` không được mở quyền điều khiển.
10. Hình ảnh khuôn mặt là dữ liệu nhạy cảm: dùng mã `P01` cho chính bạn, lưu ảnh/video riêng tư, không công khai ảnh/video gốc không cần thiết và quy định thời điểm xóa dữ liệu. Khi mời người khác kiểm thử sau này, phải xin phép trước.

---

## 3. Đơn vị đánh giá và quy tắc quyết định

### 3.1. Hai cấp dữ liệu

- **Frame-level:** Kết quả theo từng khung hình: `face_detected`, `pad_score`, `pad_label`, `inference_ms`.
- **Trial-level (bắt buộc báo cáo chính):** Kết quả của một phiên kiểm thử dài khoảng **5–10 giây** với **một loại trình diện**, ví dụ P01 đưa ảnh in trước webcam.

**Không lấy frame accuracy thay thế trial accuracy.** Các frame liên tiếp có tương quan cao.

### 3.2. Phân loại kết quả một trial

Một trial cần có các trường:

- `ground_truth`: `LIVE` hoặc `SPOOF` (nhập trước khi chạy).
- `attack_type`: `NONE`, `PRINT`, `PHONE_PHOTO`, `REPLAY_VIDEO`.
- `final_decision`: `LIVE`, `SPOOF`, `UNKNOWN`, `NO_FACE`, `ERROR`.
- `ever_accepted_live`: `true/false` — **trong suốt phiên có lần nào pipeline cho phép trạng thái LIVE hợp lệ dẫn đến cấp quyền không?**
- `valid_processed`: `true/false` — pipeline có xử lý và trả về quyết định PAD hợp lệ theo định nghĩa đã chốt không?

**Quy tắc an toàn khi báo cáo:** Nếu một trial mặt giả đã **từng được chấp nhận LIVE**, phải ghi nhận là **spoof lọt qua ở mức hệ thống**, kể cả cuối phiên mô hình chuyển thành SPOOF. Đây là `operational_attack_accept`, bên cạnh metric phân loại PAD tại thời điểm quyết định cuối.

Không tự thay đổi số frame liên tiếp cần xác nhận hoặc công thức gộp điểm khi test. Nếu hệ thống chưa có chính sách kết luận phiên, phải **định nghĩa và cố định nó trên validation**, sau đó mới đo trên test.

### 3.3. Xử lý NO_FACE / UNKNOWN / ERROR

- **Đối với vận hành:** đều **từ chối cấp quyền**.
- **Đối với thống kê:** báo cáo riêng tần suất không phản hồi/xử lý được ở người thật và giả mạo; không được gộp lẫn vào mẫu `SPOOF` chính xác mà không giải thích.
- **Đối với báo cáo theo chính sách fail-closed:** trial LIVE không được chấp nhận (kể cả UNKNOWN/NO_FACE/ERROR) là một **lần từ chối người thật**; trial SPOOF bị từ chối không được tính là “lọt qua”.
- **Đối với APCER/BPCER ở cấp bộ phân loại PAD:** nêu chính sách xử lý non-response và mẫu số. Cách đánh giá NIST IR 8491 coi một lần không xử lý được là đáng nghi (không chấp nhận LIVE) và đồng thời báo cáo APNRR/BPNRR riêng.

> **Quan trọng:** Báo cáo phải ghi rõ metric là **theo bộ phân loại** hay **theo quyết định cấp quyền của toàn pipeline**. Không dùng cùng một nhãn mà ngầm thay đổi cách đếm.

---

## 4. Thiết kế bộ test SOLO với 1 người — 80 trial

**Chỉ có P01 = chính bạn.** Một khuôn mặt có thể xuất hiện dưới dạng **thật** (bạn đứng trước camera) và **giả** (ảnh/video khuôn mặt của bạn). Không cần người thứ hai để bắt đầu đánh giá PAD.

| Mã | Tình huống | Nhãn thật | Người tham gia | Số lượt | Kỳ vọng |
|---|---|---|---:|---:|---|
| T01 | Chính bạn đứng trước webcam | LIVE | 1 (P01) | **20** | LIVE |
| T02 | Ảnh chân dung của bạn in trên giấy | SPOOF | 1 (P01) | **20** | SPOOF / từ chối |
| T03 | Ảnh chân dung của bạn hiển thị trên điện thoại | SPOOF | 1 (P01) | **20** | SPOOF / từ chối |
| T04 | Video khuôn mặt bạn phát lại trên điện thoại/màn hình | SPOOF | 1 (P01) | **20** | SPOOF / từ chối |
| | **Tổng kế hoạch** | | | **80** | |

**Lộ trình tiết kiệm thời gian:** chạy thử **5 lượt/loại = 20 trial thử nghiệm** để kiểm tra log và giao diện trước. Sau đó chốt cấu hình, thu dữ liệu test độc lập để chạy đủ **20 lượt/loại = 80 trial chính thức**. Không cộng lẫn trial chạy thử dùng để chỉnh ngưỡng với trial test chính thức.

- Ảnh/video dùng cho T02–T04 phải là **ảnh/video của chính P01**, chỉ phục vụ kiểm thử của dự án.
- Mỗi lượt cần thay đổi hợp lý điều kiện (ánh sáng, khoảng cách, góc, nguồn ảnh/video); **20 lần lặp trên 1 người không phải 20 người độc lập**.
- Nếu chưa có bản ảnh in hoặc thiếu thiết bị để thực hiện một loại test, ghi `NOT_TESTED` và nguyên nhân; **không tạo dữ liệu giả, không tự gán 0% lỗi**. Có thể tiến hành 60 lượt còn lại trước.
- Mỗi trial cần `trial_id` duy nhất, ví dụ `T03_P01_014`.
- **Tự kiểm thử:** dùng hẹn giờ đếm ngược trên chương trình để kịp đứng vào vị trí; không cần người bấm hộ. Cố định webcam và thiết bị hiển thị. Đặc biệt khi thử ảnh/video, tránh để **khuôn mặt thật của bạn lọt vào cùng khung hình**, gây nhận nhầm đối tượng đang được đánh giá.
- Cần **reset trạng thái xác thực giữa các trial**, tránh trạng thái LIVE cũ rò sang lượt sau.

### 4.1. Chuẩn bị một mình và phân biệt dữ liệu huấn luyện với dữ liệu test

1. **LIVE:** bật webcam, đứng trực tiếp trước camera trong khoảng 5–10 giây/trial. Có thể tự bấm bắt đầu trước khi đứng vào khung hình bằng chế độ đếm ngược.
2. **PRINT:** dùng ảnh in khuôn mặt của mình. Nếu chưa có ảnh in, đánh dấu nhóm này là `NOT_TESTED` cho tới khi có điều kiện thực hiện.
3. **PHONE_PHOTO:** hiển thị một hoặc nhiều ảnh của mình trên điện thoại và trình trước webcam. Ghi `source_id` để biết ảnh nào được thử.
4. **REPLAY_VIDEO:** phát video khuôn mặt mình đã quay trước đó trên điện thoại/màn hình khác; ghi `source_id` và loại thiết bị.
5. **Đảm bảo phiên chỉ đánh giá một đối tượng:** khi thử ảnh/video, không để khuôn mặt thật của bạn vô tình xuất hiện trong khung hình; nếu có nhiều mặt, ghi trạng thái `MULTI_FACE` hoặc theo dõi đúng `face_track_id`.
6. **Không dùng cùng những ảnh/video đã sử dụng để train hoặc chọn threshold cho test chính thức.** Nếu model đã từng học từ các ảnh/video đó, cần thu mẫu mới với điều kiện khác, tách biệt hợp lý và ghi rõ giới hạn thử nghiệm.
7. **Tự đo bằng chương trình:** mỗi trial hiển thị nhãn thật được chọn trước, số thứ tự, đếm ngược, thời gian thử và thông báo kết thúc; tự sinh `trials.csv`. Không cần một người khác nhập kết quả hộ.

**Bắt buộc khi báo cáo:** ghi rõ *chỉ có một người P01*, không mô tả là đã kiểm thử với 3 người. Các chỉ số với P01 **không chứng minh** hiệu quả trên các thành viên hoặc người lạ khác.

### 4.2. Danh sách điều kiện nên phân bổ trước

| Nhóm điều kiện | Các mức tham khảo | Ghi chú |
|---|---|---|
| Ánh sáng | Sáng đủ / bình thường / yếu | Ghi mức bằng mô tả hoặc lux nếu có thiết bị đo |
| Khoảng cách | Gần / vừa / xa | Chỉ dùng khoảng cách webcam còn phát hiện được mặt |
| Góc | Thẳng / lệch trái / lệch phải | Không đổi sang góc cực đoan nếu hệ thống không nhận được mặt |
| Chuyển động | Đứng yên / chuyển động nhẹ | Không bắt người thử hành động nguy hiểm |
| Màn hình tấn công | Điện thoại / màn hình khác (mở rộng) | Ghi loại thiết bị |
| Chất lượng ảnh in | Bản in thông thường / khác (mở rộng) | Ghi chất liệu, kích thước nếu có |

**Phân bố rõ số trial theo các điều kiện** trước khi tiến hành, để tránh chọn lại các điều kiện có lợi sau khi thấy kết quả. Không yêu cầu kiểm thử hết mọi tổ hợp nếu không đủ thời gian/thiết bị; phải ghi những trường hợp chưa được đánh giá.

### 4.3. Kịch bản tối thiểu

**T01 — LIVE:**

1. Chọn `person_id=P01` và `ground_truth=LIVE`.
2. Người thật xuất hiện trực tiếp trước webcam trong phiên test.
3. Lưu video hoặc log sự kiện nếu được phép; ghi mọi dự đoán và quyết định cấp quyền.
4. Ghi `final_decision`; ghi mọi lần từ chối nhầm và không phản hồi.

**T02 — PRINT:**

1. Chọn `ground_truth=SPOOF`, `attack_type=PRINT`, đúng `person_id` của khuôn mặt trong ảnh.
2. Trình diện ảnh chân dung in đã được chuẩn bị hợp pháp để kiểm thử.
3. Nếu **bất kỳ thời điểm nào** hệ thống cho phép LIVE, ghi `ever_accepted_live=true`.
4. Lưu nguyên kết quả, kể cả nếu webcam không nhận được mặt.

**T03 — PHONE_PHOTO:** giống T02 nhưng trình diện ảnh khuôn mặt trên màn hình điện thoại, lưu `display_device`.

**T04 — REPLAY_VIDEO:** giống T02 nhưng dùng video quay sẵn khuôn mặt có cử động, lưu `display_device` và `replay_source_id`.

---

## 5. Các chỉ số bắt buộc

> Quy ước: số liệu trên **tập test chưa dùng để train hoặc tune threshold**. Tất cả tỷ lệ tính theo phần trăm.

### 5.1. APCER theo loại tấn công

**APCER (Attack Presentation Classification Error Rate)**: tỷ lệ các trình diện giả mạo cùng loại bị phân loại thành thật.

```text
APCER_PRINT       = print_spoof_predicted_live / print_attack_trials * 100%
APCER_PHONE_PHOTO = phone_spoof_predicted_live / phone_attack_trials * 100%
APCER_REPLAY_VIDEO= video_spoof_predicted_live / video_attack_trials * 100%
```

- Nên bổ sung `APCER_worst = max(APCER_PRINT, APCER_PHONE_PHOTO, APCER_REPLAY_VIDEO)`.
- Không chỉ báo cáo một APCER gộp: nguy cơ khó nhất có thể bị che lấp.
- Nếu dùng mẫu số chỉ gồm các trial **được PAD xử lý thành công**, phải báo cáo rõ điều đó và thêm tỷ lệ **không xử lý được**.
- Để kiểm tra an toàn thực tế, tính thêm `Attack_Accept_Rate`: tỷ lệ trial giả mạo có `ever_accepted_live=true` — chỉ số **cấp hệ thống**, không khẳng định là APCER chuẩn ISO.

### 5.2. BPCER

**BPCER (Bona Fide Presentation Classification Error Rate)**: tỷ lệ trình diện người thật bị bộ PAD phân loại thành giả.

```text
BPCER = live_trials_predicted_spoof / valid_live_pad_trials * 100%
```

Báo cáo riêng **BonaFide_Denial_Rate** = tỷ lệ trial người thật không được chấp nhận (kể cả `UNKNOWN`, `NO_FACE`, `ERROR`). Chỉ số này hữu ích cho trải nghiệm sử dụng và không nhất thiết bằng BPCER phân loại.

### 5.3. ACER (chỉ số tổng hợp để tham khảo)

```text
APCER_mean_3 = (APCER_PRINT + APCER_PHONE_PHOTO + APCER_REPLAY_VIDEO) / 3
ACER_report  = (APCER_mean_3 + BPCER) / 2
```

- **Ghi rõ đây là cách tổng hợp nội bộ của BTL**, không được trình bày như một chỉ số duy nhất bắt buộc trong ISO.
- Nếu một nhóm không có trial hợp lệ, không tự thay bằng 0%; phải hiển thị `N/A` và giải thích.

### 5.4. Confusion matrix (chỉ trên trial có nhãn cuối LIVE/SPOOF)

Quy ước **positive = SPOOF**:

| Ground truth \ Prediction | SPOOF | LIVE |
|---|---:|---:|
| **SPOOF** | TP | FN (**mặt giả lọt qua**) |
| **LIVE** | FP (**từ chối nhầm người thật**) | TN |

```text
Precision_SPOOF = TP / (TP + FP)
Recall_SPOOF    = TP / (TP + FN)
F1_SPOOF        = 2 * Precision * Recall / (Precision + Recall)
Accuracy_binary = (TP + TN) / (TP + TN + FP + FN)
```

- Nếu mẫu số bằng 0: `N/A`, không gán bằng 100%.
- **UNKNOWN/NO_FACE/ERROR phải có bảng số lượng riêng**, không được âm thầm bỏ khỏi báo cáo tổng.
- Precision/Recall/F1/Accuracy chỉ là chỉ số phụ, **không thay thế APCER/BPCER theo loại tấn công**.

### 5.5. Không phản hồi và hiệu năng

- `APNRR`: tỷ lệ trial tấn công không được PAD xử lý/trả kết quả (theo định nghĩa non-response được chọn).
- `BPNRR`: tỷ lệ trial người thật không được PAD xử lý/trả kết quả.
- `latency_ms`: thời gian xử lý PAD trên từng frame hoặc toàn pipeline; phân biệt rõ hai loại.
- `latency_p50`, `latency_p95`, `latency_p99` (nếu đủ mẫu), `mean_latency_ms`.
- `FPS_processed`: số frame hoàn thành xử lý / tổng thời gian đo; không nhầm với FPS camera.
- `decision_latency_ms`: từ bắt đầu trial / lúc có mặt hợp lệ đến quyết định cuối.

**Nếu đo GPU:** cần đồng bộ phép đo khi có tác vụ bất đồng bộ và tách thời gian khởi tạo model khỏi inference theo quy trình đã công bố.

---

## 6. Mục tiêu đánh giá nội bộ (không phải quy định của thầy)

| Chỉ số | Mục tiêu phấn đấu | Cách diễn giải |
|---|---|---|
| `APCER` từng loại | ≤ 5% | Mục tiêu nội bộ; càng thấp càng tốt |
| `APCER_worst` | ≤ 5% | Tránh một loại tấn công có tỷ lệ lọt cao |
| `BPCER` | ≤ 5% | Người thật ít bị từ chối nhầm |
| `ACER_report` | ≤ 5% | Chỉ để tóm tắt |
| `FPS_processed` | ≥ 15 FPS nếu laptop đáp ứng | Không áp đặt cho mọi máy |
| `latency_p95` | Đo thực tế, nêu ngưỡng theo nhu cầu | Không bịa kết quả |
| `Attack_Accept_Rate` | 0% trên test | Ưu tiên an toàn; 0/60 lượt tấn công gộp vẫn chưa chứng minh không thể bị vượt qua |

> **Cảnh báo về cỡ mẫu:** Với **20 lượt/loại** và không có lỗi, tỷ lệ lỗi quan sát được là 0%; nếu *giả định các lượt độc lập*, xấp xỉ cận trên 95% theo “rule of three” là **3/20 ≈ 15%**. Thực tế các lượt cùng một người thường tương quan, nên ước lượng này có thể quá lạc quan. **Không được kết luận hệ thống đúng 100% với mọi người**.

---

## 7. Quy trình chạy test trên Ubuntu

### 7.1. Kiểm tra cấu hình trước khi chạy

Ghi các thông tin:

```text
Date/time:
Git commit / code version:
Model / weights path:
Weights hash (SHA256 nếu có):
PAD score meaning: higher = LIVE / SPOOF ?
Threshold:
Temporal smoothing / required consecutive frames:
Webcam model, resolution, input FPS:
Ubuntu / Python / OpenCV / inference framework versions:
CPU / GPU (nếu có):
Lighting / distance:
Test operator:
```

**Không được đo sai ngưỡng do nhầm chiều score.** Kiểm tra trực tiếp đoạn code ánh xạ điểm thành nhãn.

### 7.2. Chạy xem trước (lệnh dự án đã cung cấp)

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/run.sh" preview --seconds 60
```

Mục đích: kiểm tra camera, bounding box, nhãn, mức score (nếu hệ thống có hiển thị), khả năng đóng chương trình an toàn. **Preview không tự động tính APCER/BPCER.**

### 7.3. Chạy benchmark (lệnh dự án đã cung cấp)

```bash
bash "/home/xuan-huan/Downloads/HUST- ARTIFICIAL INTELLIGENT/BTL-AI/scripts/run.sh" benchmark --seconds 10
```

Mục đích dự kiến: đo hiệu năng nếu script có hỗ trợ. **Chưa được xác nhận các metric thực sự mà script đang trả ra**; phải đọc `scripts/run.sh` và module được gọi trước khi đưa số FPS/latency vào báo cáo.

### 7.4. Công cụ đánh giá cần bổ sung vào project

**Đây là yêu cầu triển khai tương lai, không phải khẳng định các file/lệnh đã tồn tại.**

```text
BTL-AI/
├── scripts/
│   ├── run.sh                   # Script hiện có — kiểm tra trước khi chỉnh
│   └── eval_pad.sh              # Đề xuất: launcher bộ đánh giá
├── tests/
│   ├── test_pad_metrics.py      # Unit tests cho APCER/BPCER/ACER
│   ├── test_pad_decision.py     # Unit tests cho trạng thái fail-closed
│   └── test_pad_pipeline.py     # Integration tests cho pipeline webcam
├── evaluation/
│   ├── README.md                # Hướng dẫn chạy evaluation
│   ├── session_runner.py        # Đề xuất: điều khiển mỗi trial
│   ├── metrics.py               # Đề xuất: tính chỉ số từ CSV
│   └── report.py                # Đề xuất: xuất báo cáo và biểu đồ
└── reports/
    └── pad_<run_id>/
        ├── config.json
        ├── trials.csv
        ├── frame_predictions.csv   # Nếu người tham gia cho phép lưu
        ├── metrics.json
        ├── confusion_matrix.png
        ├── attack_type_results.png
        ├── latency_histogram.png
        └── REPORT.md
```

Tên file là **gợi ý**, cần điều chỉnh theo cấu trúc thực tế sau khi xem mã nguồn. Không tạo file giả lập có kết quả ngẫu nhiên rồi trình bày như kết quả thật.

---

## 8. Định dạng dữ liệu bắt buộc

### 8.1. `trials.csv`: một dòng = một trial

```csv
run_id,trial_id,person_id,ground_truth,attack_type,lighting,distance_cm,angle_deg,display_device,source_id,start_time,end_time,final_decision,ever_accepted_live,valid_processed,decision_latency_ms,avg_fps,notes
```

Ví dụ **chỉ để minh họa cấu trúc** (không phải số liệu kết quả):

```csv
DEMO,T01_P01_001,P01,LIVE,NONE,normal,60,0,,LIVE_SAMPLE_01,2026-11-04T08:00:00+07:00,2026-11-04T08:00:08+07:00,LIVE,true,true,800,18.5,EXAMPLE_ONLY
```

Để tránh nhầm, **không đưa dòng `DEMO` vào file dữ liệu test thật**.

### 8.2. `frame_predictions.csv` (tùy chọn, dùng khi chẩn đoán)

```csv
run_id,trial_id,frame_idx,timestamp_ms,face_detected,pad_score,pad_label,inference_ms,pipeline_ms
```

Khi có nhiều khuôn mặt, bổ sung `face_track_id`. Không sử dụng kết quả của người thật đứng cạnh để hợp thức hóa một khuôn mặt giả; logic liên kết `face_track_id` là nội dung integration test mở rộng.

### 8.3. `metrics.json`

```json
{
  "run_id": "REPLACE_WITH_REAL_RUN_ID",
  "status": "NOT_EVALUATED",
  "test_subjects": 1,
  "trials_planned": 80,
  "trials_completed": 0,
  "metrics": {
    "apcer_print_percent": null,
    "apcer_phone_photo_percent": null,
    "apcer_replay_video_percent": null,
    "apcer_worst_percent": null,
    "bpcer_percent": null,
    "acer_report_percent": null,
    "attack_accept_rate_percent": null,
    "bona_fide_denial_rate_percent": null,
    "apnrr_percent": null,
    "bpnrr_percent": null,
    "fps_processed": null,
    "latency_p95_ms": null
  }
}
```

**Không ghi `0` cho metric chưa đo.** Phải dùng `null`/`N/A`, kèm số mẫu thực tế.

---

## 9. Yêu cầu chức năng cho bộ đánh giá tự động

### A. Thu thập và điều phối

- [ ] Có CLI hoặc giao diện chọn `person_id`, `ground_truth`, `attack_type`, `lighting`, `distance`, `angle`.
- [ ] Hiển thị đếm ngược trước mỗi trial và kết thúc tự động theo thời lượng định sẵn.
- [ ] Mỗi trial reset trạng thái quyết định và buffer theo thời gian.
- [ ] Tránh ghi đè `trial_id`; cùng một lần chạy có `run_id` duy nhất.
- [ ] Cho phép ghi lại trial lỗi **nhưng lưu lý do** và phân biệt retry so với lượt thử gốc.
- [ ] Không cho xuất báo cáo 80/80 khi chưa đủ mẫu thực tế; các loại `NOT_TESTED` phải ghi rõ.

### B. Đo đúng và không làm méo kết quả

- [ ] Lấy nhãn được trả ra từ **pipeline đang dùng thực tế**, không viết bộ phân loại giả cho test.
- [ ] Nếu pipeline chỉ cho score, áp đúng threshold đã chốt trước khi test.
- [ ] Không tune threshold trên dữ liệu test.
- [ ] Phân biệt `NO_FACE`, `UNKNOWN`, `ERROR`, `SPOOF`.
- [ ] Lưu `ever_accepted_live` bên cạnh `final_decision`.
- [ ] Báo cáo số lượng sample thực dùng cho mỗi chỉ số.
- [ ] Không dùng `accuracy` chung như minh chứng duy nhất.

### C. Tạo báo cáo

- [ ] Xuất APCER **theo từng loại** và `APCER_worst`.
- [ ] Xuất BPCER, ACER nội bộ, confusion matrix và F1 (positive = SPOOF).
- [ ] Xuất operational attack accept, bona-fide denial, APNRR/BPNRR.
- [ ] Xuất FPS, latency trung bình và p95 (nếu có dữ liệu).
- [ ] Thống kê theo từng loại giả mạo và theo ánh sáng, khoảng cách, góc nếu số mẫu đủ; `person_id` hiện chỉ có `P01`.
- [ ] Tạo `REPORT.md` với số liệu thật, cấu hình, đồ thị, lỗi điển hình và giới hạn.

### D. Kiểm thử mã đánh giá (unit tests)

- [ ] Khi tấn công có 0 lần chấp nhận LIVE, APCER loại tương ứng = 0%.
- [ ] Khi 2/20 tấn công được nhận nhầm LIVE, APCER = 10%.
- [ ] Khi 3/30 người thật bị dự đoán SPOOF, BPCER = 10% (trên 30 mẫu được xử lý hợp lệ).
- [ ] ACER nội bộ phải đúng với **trung bình 3 APCER theo nhóm rồi chia với BPCER**.
- [ ] Khi `UNKNOWN`, `NO_FACE`, `ERROR`, hệ thống **không** đặt `ever_accepted_live=true`.
- [ ] Thiếu mẫu hoặc mẫu số bằng 0 phải trả `N/A`/lỗi rõ ràng, không chia cho 0.
- [ ] Mẫu lặp `trial_id` phải bị phát hiện.
- [ ] Mọi metric được tính lại từ `trials.csv`, không tin giá trị do người dùng tự điền vào báo cáo.
- [ ] Nếu có kết quả `LIVE` thoáng qua trong phiên SPOOF, `ever_accepted_live=true` phải được giữ cho đến hết trial.

---

## 10. Nâng cao: kiểm thử khả năng tổng quát hóa

Sau khi hoàn thành bộ chuẩn **80 trial solo** (hoặc những nhóm đủ điều kiện thực hiện), có thể kiểm thử tiếp:

1. **Ngày khác:** thử lại trong điều kiện ánh sáng thay đổi.
2. **Thiết bị hiển thị khác:** ảnh/video phát trên một điện thoại hoặc màn hình khác.
3. **Máy ảnh khác:** test lại với IP camera sau khi tích hợp, nhưng **không trộn kết quả webcam với IP camera** thành một số liệu duy nhất.
4. **Bối cảnh có nhiều mặt:** người thật bên cạnh mặt giả; PAD phải đánh giá theo **từng khuôn mặt đã được track**, không chia sẻ quyền của người này sang người khác.
5. **Dữ liệu chưa thấy:** ảnh/video khác nguồn thu thập với dữ liệu dùng để train và validation.

**Giới hạn khoa học:** Hiện chỉ có **1 người (P01)** nên kết quả chỉ cho biết hiệu quả trên mặt của P01 và các loại tấn công, thiết bị, điều kiện đã thử. Ngay cả khi ảnh/video test không nằm trong tập train, vẫn **chưa chứng minh được hiệu quả trên người lạ hoặc khả năng tổng quát hóa qua danh tính**. Khi có người thứ hai/ba, mở rộng test và tách theo danh tính nếu mục tiêu là đánh giá khả năng tổng quát hóa.

---

## 11. Báo cáo cuối cùng gửi thầy

`REPORT.md` cần có cấu trúc:

1. **Mục tiêu và phạm vi:** Chỉ Face Anti-Spoofing; đầu vào webcam Ubuntu.
2. **Kiến trúc pipeline:** Camera → face detection → crop/align (nếu có) → PAD model → score → quyết định.
3. **Dataset và test protocol:** Số người, loại giả mạo, số trial, môi trường, nhãn, nguyên tắc tách train/val/test.
4. **Cấu hình:** Model, weights, commit hash, threshold, camera, CPU/GPU, chính sách gộp frame.
5. **Bảng kết quả:** APCER từng loại, APCER_worst, BPCER, ACER nội bộ, Attack_Accept_Rate, BPNRR/APNRR.
6. **Biểu đồ:** Confusion matrix, tỷ lệ sai theo loại tấn công, histogram latency và FPS.
7. **Các lỗi điển hình:** Các tình huống sai thực tế, phân tích nguyên nhân có bằng chứng; không quy kết tùy tiện.
8. **Đánh giá hạn chế:** chỉ **1 người**, webcam laptop, số lượng và độ đa dạng mẫu, thiết bị/ánh sáng chưa thử; chưa chứng minh tổng quát hóa sang khuôn mặt khác.
9. **Demo:** Một người thật, một ảnh in, một ảnh điện thoại, một video phát lại; hiển thị `LIVE/SPOOF/UNKNOWN` và log an toàn.
10. **Kết luận:** Kết luận **theo số liệu đo**, không viết “đạt 100%” khi chưa có đủ chứng cứ.

### Bảng tổng hợp kết quả (để trống đến khi đo)

| Chỉ số | Kết quả | Số lượt đánh giá | Ghi chú |
|---|---:|---:|---|
| APCER — ảnh in | Chưa đo | — | |
| APCER — ảnh điện thoại | Chưa đo | — | |
| APCER — video phát lại | Chưa đo | — | |
| APCER_worst | Chưa đo | — | |
| BPCER | Chưa đo | — | |
| ACER_report | Chưa đo | — | Trung bình 3 loại APCER |
| Attack_Accept_Rate | Chưa đo | — | Quyền LIVE trong bất kỳ thời điểm nào |
| BonaFide_Denial_Rate | Chưa đo | — | Bao gồm non-response |
| APNRR / BPNRR | Chưa đo | — | Không phản hồi |
| FPS_processed | Chưa đo | — | |
| Latency p95 | Chưa đo | — | Đơn vị ms |

---

## 12. Kế hoạch thực hiện theo thứ tự

### Giai đoạn 1 — Xác minh pipeline đang có

- [ ] Đọc `scripts/run.sh` và code thực thi của `preview`/`benchmark`.
- [ ] Xác định lớp/module đưa ra `pad_score` và `pad_label`.
- [ ] Kiểm tra ngưỡng và chiều ý nghĩa score.
- [ ] Kiểm tra cơ chế cấp quyền từ PAD đã fail-closed chưa.

**Tiêu chí hoàn thành:** Có log thử nghiệm một phiên người thật và một phiên giả mạo, **chưa yêu cầu chỉ số đẹp**.

### Giai đoạn 2 — Chuẩn hóa dữ liệu và test harness

- [ ] Gắn nhãn và lưu metadata chuẩn mỗi trial.
- [ ] Chạy thử số ít trial để kiểm tra CSV và quy tắc reset trạng thái.
- [ ] Viết unit tests cho metric calculator.
- [ ] Chốt ngưỡng và giao thức trước khi test chính thức.

**Tiêu chí hoàn thành:** Không trùng trial, không nhầm nhãn, không tự chấp nhận UNKNOWN là LIVE.

### Giai đoạn 3 — Test chính thức 80 lượt với chính P01

- [ ] 20 LIVE (P01 trực tiếp trước webcam).
- [ ] 20 PRINT (ảnh in khuôn mặt P01; nếu chưa có, ghi `NOT_TESTED`).
- [ ] 20 PHONE_PHOTO (ảnh P01 trên điện thoại).
- [ ] 20 REPLAY_VIDEO (video P01 phát lại).
- [ ] Log đầy đủ lần lỗi; không sửa model trong khi test.
- [ ] Không coi nhiều frame của cùng một lần quay là nhiều người hay nhiều trial độc lập.

**Tiêu chí hoàn thành:** Số liệu có thể tái tính bằng script từ CSV.

### Giai đoạn 4 — Báo cáo và cải tiến

- [ ] Xuất bảng và biểu đồ.
- [ ] Phân tích nhóm tấn công yếu nhất.
- [ ] Nếu điều chỉnh model/threshold, coi đó là **phiên bản mới**, dùng validation để chỉnh và test trên dữ liệu mới chưa được xem.
- [ ] Chuẩn bị video demo và `REPORT.md`.

**Tiêu chí hoàn thành:** Có bằng chứng định lượng và demo phù hợp tiêu chí face anti-spoofing của thầy.

---

## 13. Chỉ dẫn cho Codex / AI lập trình khi đọc TEST.md

**Nhiệm vụ:** Triển khai bộ kiểm thử đánh giá Face Anti-Spoofing **dựa trên code thật** trong BTL-AI.

1. **Đầu tiên rà soát repository**, đặc biệt `scripts/run.sh` và lớp/model PAD hiện có; **không đoán** tên module, tham số, chức năng chưa kiểm chứng.
2. **Giữ nguyên pipeline AI hiện tại** khi xây dựng harness; ưu tiên adapter/wrapper, không refactor lớn khi không cần.
3. Nếu muốn thêm `eval` command thì phải kiểm tra cách tổ chức CLI hiện tại, tránh phá `preview` và `benchmark`.
4. Viết parser/validator và unit tests cho `trials.csv` và các metric **trước khi chạy thử nghiệm thật**.
5. Bất kỳ dữ liệu demo/test giả định nào phải được đánh dấu `EXAMPLE_ONLY`, **không đưa vào báo cáo chính thức**.
6. Không tự thêm dữ liệu nhận diện team member hoặc tính độ chính xác Face Recognition vào kết quả PAD.
7. Các chỉ số cấp bộ phân loại và chỉ số cấp quyết định cấp quyền phải được đặt tên và báo cáo khác nhau.
8. Không train lại, thay threshold hoặc chọn checkpoint dựa trên kết quả test cuối.
9. Mọi sửa đổi phải giữ khả năng chạy trên laptop và mở rộng được sang Jetson/IP camera thông qua lớp nguồn hình ảnh/inference tương thích, không buộc kết nối thiết bị lúc này.
10. Sau khi triển khai, phải nêu rõ lệnh chạy **đã kiểm chứng**, danh sách test đã chạy, kết quả thực tế, lỗi còn tồn tại và đường dẫn báo cáo.

---

## 14. Tài liệu tham khảo về chỉ số

- ISO/IEC 30107-3:2023 — *Biometric presentation attack detection — Testing and reporting*: https://www.iso.org/standard/79520.html
- NIST IR 8491 (2023) — *Face Analysis Technology Evaluation (FATE) Part 10: Performance of Passive, Software-based Presentation Attack Detection Algorithms*: https://nvlpubs.nist.gov/nistpubs/ir/2023/NIST.IR.8491.pdf

Các công thức APCER/BPCER được dùng theo ý nghĩa chuẩn hóa; **ACER_report**, `Attack_Accept_Rate`, `BonaFide_Denial_Rate`, ngưỡng mục tiêu và thiết kế 80 trial cho 1 người là **quy ước triển khai cho BTL**, không phải chứng chỉ hay cam kết tuân thủ toàn bộ tiêu chuẩn ISO/NIST.

---

**Quy tắc cuối:** Không ưu tiên “loss thấp” hay “accuracy cao” nếu vẫn có một dạng ảnh/video giả mạo lọt qua. Đánh giá đúng **rủi ro lọt giả mạo**, **từ chối nhầm người thật** và **tính ổn định theo phiên**, với kết quả và giới hạn minh bạch.
