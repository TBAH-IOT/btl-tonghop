# Kiến trúc và thứ tự triển khai

Tài liệu thiết kế theo [AGENTS.md](../AGENTS.md) và [đề bài gốc](de_bai_goc/de_bai.md).
Đã nghiệm thu nền tảng Giai đoạn 0. Theo yêu cầu người dùng, Giai đoạn 1 được chấp
nhận trong phạm vi hai người để chuyển sang Giai đoạn 2; ca ba người và outsider
thứ hai vẫn để lại. Giai đoạn 2 đã được chấp nhận cho một member và một outsider:
đã lưu 30 mẫu, nhận member trên webcam và có phiên outsider được chấm score dưới
ngưỡng. Giai đoạn 3 đã có mã PAD/challenge nhưng chưa nghiệm thu trên người thật
và các kiểu giả mạo thực tế. Tình trạng kiểm chứng nằm trong
[progress.md](progress.md), [báo cáo bước 1](stage1_report.md) và
[báo cáo bước 2](stage2_report.md), [hướng dẫn bước 3](stage3.md) và
[báo cáo bước 3](stage3_report.md).

## Phạm vi Giai đoạn 0

```text
config/laptop.yaml
        │
        ▼
WebcamSource → Frame(frame_id, timestamp_ms, image) → hiển thị / đo baseline
        │                                                │
        └──────── lỗi mở/đọc camera → dừng, đóng tài nguyên┘
```

Mọi khung hình ở Giai đoạn 0 đều chưa được nhận diện hay xác thực. Giao diện phải thể hiện trạng thái khóa, không bật quyền điều khiển vì đọc được camera. Chưa có phát hiện mặt, embedding, PAD, nhận diện cử chỉ, phát byte hoặc truy cập GPIO/SPI trong luồng này.

`VideoSource` tách thao tác camera khỏi nghiệp vụ tương lai. `Frame` mang số thứ tự, thời gian và ảnh; thời gian dùng đo khoảng thời gian phải dựa trên đồng hồ đơn điệu để tránh thay đổi giờ hệ thống làm sai phép đo. Cấu hình camera và đầu ra đo được quản lý tập trung, không rải địa chỉ camera trong các lớp AI.

Baseline webcam chỉ phản ánh đọc khung hình/hiển thị ở cấu hình đã chạy. Không dùng FPS baseline làm FPS của toàn bộ hệ thống AI.

## Các mô-đun đã triển khai đến Giai đoạn 3

| Mô-đun | Trách nhiệm thực tế | Giai đoạn |
|---|---|---|
| `VideoSource` / `WebcamSource` | Mở, đọc `Frame`, đóng nguồn và báo lỗi | 0 |
| `FaceDetector` | YuNet → danh sách detections, bbox, 5 landmarks và cờ chất lượng | 1 |
| `FaceTracker` | Detections + thời gian → ID hình học, trạng thái quan sát và `continuity_epoch` | 1 |
| `SFaceEncoder` | Căn chỉnh từ landmarks, trích xuất và chuẩn hóa embedding 128 chiều | 2 |
| `EnrollmentCollector` | Thu đủ mẫu đa tư thế của một người, kiểm chất lượng, khoảng thời gian và mẫu trùng | 2 |
| `load_gallery` / `save_gallery` | Đọc/ghi NPZ riêng tư; kiểm ID được phép, hình dạng dữ liệu và SHA256 model | 2 |
| `match_embedding` | So template theo cosine → candidate hoặc `UNKNOWN`, score và lý do | 2 |
| `PassivePAD` | MiniFASNetV2 với crop vùng quanh mặt → passive score, LIVE/SPOOF/UNCERTAIN | 3 |
| `ActiveChallenge` | Chuỗi quay đầu ngẫu nhiên, giữ tư thế theo frame/thời gian, timeout và hạn LIVE | 3 |
| `LivenessChecker` | Gate danh tính/track, kết hợp PAD với challenge và hủy bằng chứng khi mất điều kiện | 3 |
| `FacePipeline` | Ghép detector/tracker/encoder/gallery, lọc danh tính và gọi liveness theo chế độ | 1–3 |
| `OverlayUI` / audit | Bbox, danh tính, PAD, prompt/liveness và trạng thái luôn khóa | 0–3 |

Các lớp trên nằm trong `src/camera`, `src/vision`, `src/core` và `src/ui`.
`tools/enroll_member.py` điều phối phiên đăng ký; `src/session.py` điều phối phiên
camera/đo/log. Encoder không sở hữu camera, lịch sử tracking hoặc quyền điều khiển.
`FaceTracker` theo dõi mặt, chưa phải detector/tracker toàn bộ cơ thể.

```text
Đăng ký riêng member_001:
WebcamSource → FaceDetector → EnrollmentCollector + SFaceEncoder
            → đủ 10 LEFT + 10 CENTER + 10 RIGHT → members.npz riêng tư

Chế độ members:
Frame → FaceDetector → FaceTracker → từng track ACTIVE, chất lượng GOOD
      → SFaceEncoder → match_embedding với gallery
      → lịch sử (track_id, continuity_epoch) → FaceAnalysis → Overlay + audit
```

SFace dùng `alignCrop` với bbox/landmarks của YuNet rồi `feature`, không huấn luyện
lại encoder. `members.npz` chỉ chứa template/metadata đăng ký; dữ liệu mặt không
được lưu vào repository. Phiên đăng ký chỉ ghi khi thu đủ và hoàn tất hợp lệ;
việc thay template cũ đòi hỏi tùy chọn `--replace` rõ ràng. Kiểm tra giống mẫu đầu
giúp giảm trộn người trong phiên, chưa xác minh người đăng ký là thành viên/người thật.

Điểm của mỗi thành viên là trung bình tối đa ba template giống nhất. Cấu hình ban
đầu `similarity_threshold=0.5`, `match_margin=0.05` yêu cầu score ít nhất `0.55`;
nếu thêm thành viên còn cần margin giữa hai ứng viên. `FacePipeline` chỉ hiển thị
danh tính sau năm frame khớp hợp lệ liên tiếp. Đây là ngưỡng chưa hiệu chỉnh và
score không phải xác suất. Đã có bằng chứng ở phạm vi một member/một outsider;
chưa có kết luận độ chính xác tổng quát hoặc FAR/FRR theo nhiều phiên độc lập.

Lịch sử danh tính đã gắn vào `(track_id, continuity_epoch)`. Khi mất detection,
epoch tăng; ID hiển thị có thể được phục hồi sau gap ngắn nhưng không giữ chuỗi
nhận diện cũ. Track không ACTIVE, chất lượng kém, kết quả UNKNOWN hoặc quan sát
mơ hồ không duy trì lịch sử khớp. Tracker IoU chưa dùng ngoại hình, nên không bảo
đảm phát hiện đổi người nếu hai người hoán đổi hoàn toàn vị trí giữa hai frame.

Không có đường cấp quyền từ chất lượng ảnh, track ID hoặc kết quả SFace. Mặt khớp
member hiển thị vàng/cam và luôn `LOCKED/DENY`; ảnh giả mạo có thể vẫn khớp danh
tính. Chế độ `members` giữ liveness `NOT_IMPLEMENTED`; chế độ `liveness` mới chạy
các mô-đun Giai đoạn 3 bên dưới.

## Luồng liveness đã triển khai

```text
Frame → detection + tracking + danh tính ổn định
      → đúng member, track ACTIVE, chất lượng GOOD, một detection khớp rõ ràng
      → PassivePAD → passive LIVE liên tiếp
      → ActiveChallenge ngẫu nhiên → PASSED còn hạn
      → liveness LIVE → Overlay + audit, vẫn LOCKED/DENY
```

`PassivePAD` kiểm model/hash rồi tạo crop có ngữ cảnh quanh mặt cho MiniFASNetV2.
Crop không đủ vùng quanh mặt trả `INSUFFICIENT_CONTEXT`; giao diện hướng dẫn
MOVE BACK. Chất lượng ảnh kém có hướng dẫn MORE LIGHT. Ngưỡng ban đầu passive
LIVE ≥ 0.9, SPOOF ≤ 0.2, còn lại UNCERTAIN; cần ba frame passive LIVE liên tiếp
trước challenge. Đây là ngưỡng chưa hiệu chỉnh bằng dữ liệu người thật/tấn công
ở môi trường laptop, không phải xác suất bảo đảm người thật.

`ActiveChallenge` tạo CENTER rồi ba lần chọn ngẫu nhiên LEFT/RIGHT, mỗi lần xen
CENTER, tổng bảy bước. Mỗi tư thế phải có đủ ba frame và ít nhất 250 ms giữ liên
tục; có timeout từng bước/cả phiên. Giao diện đổi hướng prompt theo mirror, nên
người thử làm theo hướng mũi trên preview, không đổi hướng dữ liệu ảnh gốc.
Quay đầu đơn lẻ hoặc hoàn tất challenge mà thiếu passive PAD hợp lệ không tạo LIVE
tổng hợp.

`LivenessChecker` ràng buộc bằng chứng vào `(track_id, continuity_epoch)` và member
được nhận dạng. Mất track/epoch mới, UNKNOWN, chất lượng kém, quan hệ detection
mơ hồ, PAD SPOOF/UNCERTAIN hoặc gián đoạn quan sát quá hạn làm mất bằng chứng.
Kết quả PASSED có TTL 10 giây, vẫn cần đầu vào hợp lệ; thất bại/hết hạn yêu cầu thử
lại có cooldown theo cấu hình. Lỗi model/pipeline không giữ kết quả trước đó.

Kết quả LIVE chỉ là đầu ra liveness có thời hạn, không phải trạng thái cấp quyền.
Chế độ Giai đoạn 3 vẫn LOCKED/DENY khi vượt PAD/challenge. Giai đoạn 4 đã có
`AuthorizationPolicy` bên ngoài `FacePipeline`, dùng track/epoch/member và clock
monotonic mới sau suy luận để tạo VERIFIED rồi ARMED có hạn, thu hồi khi mất điều
kiện; xem [bước 4](stage4.md). Mọi command hiện tại vẫn DENY, 0 lệnh.
Nhãn `--case` được người thử cung cấp để phân loại log, không phải
ground truth do model suy ra. Cần chạy riêng người thật, ảnh điện thoại, giấy in,
ảnh màn hình và video phát lại; mã hoặc smoke test không chứng minh PAD hiệu quả.

## Các giao diện tương lai

| Giao diện | Đầu vào/đầu ra nghiệp vụ dự kiến | Giai đoạn triển khai |
|---|---|---|
| `GestureDetector` | Ảnh → nhiều tay/cử chỉ, độ tin cậy, ổn định thời gian | 5 |
| `HandPersonAssociator` | Tay, người/pose và lịch sử → owner hoặc không xác định | 5 |
| `CommandMapper` | Cử chỉ hợp lệ + giao thức thầy → `command_key`, byte hoặc `NOT_CONFIGURED` | 6 |
| `CommandTransport` / `MockTransport` | Lệnh đã được cho phép → log mô phỏng | 6 |
| `RTSPSource` / `SPITransport` | Cùng hợp đồng nguồn ảnh/lệnh, backend thiết bị thật | 7 |
| Phần nhận lệnh STM32 | Gói SPI hợp lệ → xử lý động cơ và timeout an toàn | 8 |

Quyền tạm theo track đã triển khai ở bước 4; detector người/pose/tay, cử chỉ,
command mapper và transport trong bảng vẫn là tương lai. Policy chưa quyết định
lệnh cử chỉ hoặc phát byte; ARMED chỉ là điều kiện tiếp nhận thao tác đúng người
ở các bước sau, không tự chạy động cơ.

## Luồng nghiệp vụ tương lai

```text
VideoSource → phát hiện nhiều mặt/người → tracking theo người
            → embedding + UNKNOWN → liveness theo track
            → nhiều tay/pose → gán chủ thể → lọc ổn định cử chỉ
            → AuthorizationPolicy → CommandMapper → CommandTransport
```

Quyền tương lai phải thuộc từng track/epoch, có thời hạn và mất hiệu lực khi mất
track, đổi người, lỗi, nghi ngờ giả mạo hoặc hết phiên. Sự xuất hiện của thành viên
không cấp quyền chung cho cả khung hình. Tay không gán chắc chắn cho người đã xác
thực không được tạo lệnh.

`AuthorizationPolicy` không đọc camera, không biết laptop/Jetson và không gọi SPI. `CommandMapper` chỉ dùng cấu hình giao thức đã xác nhận. `MockTransport` ghi rõ là mô phỏng; `SPITransport` về sau nhận cùng kiểu lệnh nhưng cần phép đo chân thiết bị thật để nghiệm thu.

Khi mất an toàn, khóa quyền ngay. Hành động dừng phần cứng chỉ dùng đúng byte STOP/giao thức đã được cung cấp; chưa có giao thức thì không bịa byte STOP.

## Các cổng nghiệm thu theo thứ tự

| Giai đoạn | Kết quả phải có trước khi chuyển tiếp |
|---|---|
| 0 — Môi trường/webcam | Mở webcam thật, chạy ổn định, baseline FPS/độ phân giải thực nhận, log lỗi đã biết và phiên bản mã có thể chạy lại |
| 1 — Nhiều mặt/tracking | Video ba người ra/vào, thay vị trí, mặt nhỏ/che khuất; bbox và ID độc lập, không chỉ chọn mặt lớn nhất |
| 2 — Thành viên/UNKNOWN | Template chỉ của `member_001`, phép thử phiên độc lập cho member và hai outsiders, ngưỡng có căn cứ |
| 3 — PAD/liveness | Log người thật, ảnh điện thoại, giấy in, video phát lại; challenge ngẫu nhiên và giới hạn được ghi nhận |
| 4 — Quyền theo track | Chưa vượt liveness không ARMED; mất track/hết hạn/lỗi khóa quyền; không chuyển quyền giữa người |
| 5 — Cử chỉ/chủ thể | Dùng nhãn chính thức khi được cung cấp; demo nhiều người làm cử chỉ, gán chủ thể đúng hoặc từ chối khi mơ hồ |
| 6 — Mô phỏng byte | Log quyết định và đối chiếu mapping chính thức; trạng thái chưa cấu hình chặn đầu ra lệnh |
| 7 — RTSP/Jetson/SPI | Benchmark thiết bị thật, giữ nguyên lõi nghiệp vụ, xác minh byte tại đúng chân SPI |
| 8 — STM32/động cơ | Video luồng đầy đủ và tình huống lỗi/timeout đưa động cơ về trạng thái an toàn |

Không chuyển sang giai đoạn tiếp theo chỉ vì giao diện hiển thị được. Mỗi giai đoạn cần kết quả test, log, lỗi đã biết và commit chạy lại được, theo điều kiện chặn trong AGENTS.md.

Phạm vi Giai đoạn 1/2 hiện được chấp nhận cho hai người đã thử: một member và một
outsider. Yêu cầu ba người, outsider thứ hai và số liệu nhiều phiên độc lập trong
bảng còn thiếu; không đánh dấu hoàn thành chúng bằng sự chấp nhận giới hạn này.

## Dữ liệu và khả năng chạy lại

Chỉ `member_001` được đăng ký; `outsider_001` và `outsider_002` chỉ dùng để kiểm thử khi đồng ý tham gia. Ảnh mặt, embedding và video lưu ở vùng dữ liệu riêng bị Git bỏ qua. Dữ liệu thu thập về sau cần metadata phiên, ánh sáng, vị trí và nhãn thật/giả; tách đăng ký/hiệu chỉnh/test theo phiên quay để tránh dùng các frame gần nhau cho nhiều tập.

Giai đoạn 1 dùng YuNet 2023mar từ OpenCV Zoo, ghim SHA256 và MIT license trong
`models/public_models`. Giai đoạn 2 dùng SFace 2021dec, Apache 2.0, cũng ghim
commit/SHA256 trong manifest. Binary SFace và `data/processed/members.npz` bị Git
bỏ qua; manifest/giấy phép vẫn theo dõi để khôi phục model đúng phiên bản.

Giai đoạn 3 dùng MiniFASNetV2 theo `pad_manifest.json`, giấy phép Apache 2.0 và
SHA256 đã lưu. Binary PAD bị Git bỏ qua, khôi phục bằng
`python -m tools.download_models --pad`; nguồn trọng số, nguồn export và giấy
phép được ghi riêng trong manifest.

Cấu hình Giai đoạn 0/1/2/3 lần lượt ở `config/laptop.yaml`, `config/faces.yaml`,
`config/members.yaml` và `config/liveness.yaml`. Audit không ghi ảnh/embedding;
kết quả danh tính và liveness trong log vẫn được giữ riêng tư. Kiểm thử mô-đun/
model trên fixture không thay thế thử nghiệm webcam và PAD theo phiên độc lập.
Các model về sau vẫn phải kiểm giấy phép, môi trường và đánh giá bằng dữ liệu thật.
