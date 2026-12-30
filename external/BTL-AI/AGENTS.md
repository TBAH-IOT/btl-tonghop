# ĐẶC TẢ VÀ KẾ HOẠCH TRIỂN KHAI BÀI TẬP LỚN

**Tên đề tài:** Hệ thống nhận diện thành viên nhóm, chống giả mạo khuôn mặt và điều khiển động cơ bằng cử chỉ tay trên nền tảng IP Camera – Jetson – STM32 Bluepill.

**Học phần:** Bài tập lớn AI kết hợp Kỹ thuật vi xử lý / Hệ thống nhúng (theo phân công của giảng viên)  
**Phiên bản tài liệu:** 1.0  
**Ngày lập:** 03/11/2026  
**Trạng thái:** Đặc tả yêu cầu và kế hoạch triển khai; **chưa phải báo cáo kết quả thực nghiệm**.

> **Nguyên tắc xuyên suốt:** Lập trình và kiểm thử toàn bộ logic AI trên webcam laptop trước. Camera IP, Jetson, SPI và STM32 là các bộ phận có thể thay thế hoặc bổ sung **mà không viết lại phần nghiệp vụ xác thực và nhận diện cử chỉ**. Không tuyên bố đạt tiêu chí điểm số khi chưa có phép thử và minh chứng thực tế.

---

## 1. Đề bài gốc và quy định tính điểm của giảng viên

### 1.1. Luồng hoạt động bắt buộc

1. Camera thu nhận video có các khuôn mặt và cử chỉ tay.
2. Hệ thống nhận diện khuôn mặt của các thành viên trong nhóm (**team members**).
3. Chỉ người được nhận diện đúng là thành viên và vượt qua xác thực mới được **cấp quyền điều khiển**; người ngoài nhóm bị từ chối và có cảnh báo.
4. Người được cấp quyền thực hiện các ký hiệu/cử chỉ theo **bộ cử chỉ giảng viên cung cấp**.
5. Jetson phân tích ảnh/video và chuyển cử chỉ được nhận diện thành **chuỗi byte do giảng viên quy định**.
6. Jetson gửi chuỗi byte qua giao tiếp **SPI đúng các chân được chỉ định** đến Bluepill STM32.
7. STM32 giải mã dữ liệu và điều khiển động cơ, ví dụ qua PWM, theo yêu cầu phần vi xử lý.

### 1.2. Các mốc chấm điểm phải chứng minh

| Mức | Yêu cầu từ đề bài | Minh chứng phải có |
|---|---|---|
| **8 điểm** | Hoàn thiện phân tích hình ảnh, xác thực thành viên, nhận diện cử chỉ và đẩy đúng chuỗi byte ra **các chân SPI của Jetson**. | Video chạy toàn hệ thống; bảng đối chiếu cử chỉ → byte; log dữ liệu; đo/quan sát tín hiệu SPI ở các chân yêu cầu. |
| **9 điểm** | Ngoài yêu cầu 8 điểm, **xử lý được face anti-spoofing**. | Các phép thử ảnh điện thoại, ảnh in/photo, video phát lại và người thật; kết quả chấp nhận/từ chối; số liệu. |
| **10 điểm** | Ngoài yêu cầu 9 điểm, xử lý được **nhiều người cùng ở một khung hình và cùng thực hiện cử chỉ tay**. | Video có thành viên và người ngoài nhóm đồng thời thực hiện cử chỉ; chỉ cử chỉ của đúng người có quyền mới được chuyển thành lệnh. |

**Lưu ý quan trọng:** Đây là mốc công việc theo đề bài, không phải cam kết điểm do giảng viên chấm. Chạy mô phỏng SPI trên laptop **chưa thay thế** cho yêu cầu phát tín hiệu SPI ở chân Jetson trong mốc 8 điểm.

### 1.3. Ranh giới hai phần việc

- **Khối AI:** đọc khung hình, phát hiện và theo dõi nhiều mặt, xác định thành viên, chống giả mạo, phân tích cử chỉ, xác định người sở hữu cử chỉ, quyết định có được phát lệnh hay không.
- **Khối vi xử lý/nhúng:** nhận chuỗi byte quy định từ Jetson qua SPI, kiểm tra dữ liệu và điều khiển các chân/động cơ bằng STM32.
- Hai khối phải thống nhất **hợp đồng dữ liệu**; tránh để giao diện AI tự ý tạo byte, hoặc STM32 tự suy đoán người đã được xác thực.

---

## 2. Hiện trạng thực tế và mục tiêu ưu tiên

| Tài nguyên hoặc điều kiện | Hiện trạng |
|---|---|
| Thành viên nhóm được đăng ký | **01 người: `member_001` (người thực hiện đề tài)** |
| Người không thuộc nhóm để kiểm thử | **02 người: `outsider_001`, `outsider_002`** |
| Đầu vào giai đoạn 1 | **Webcam có sẵn trên laptop** |
| Camera IP/RTSP | Chưa kết nối trong giai đoạn 1 |
| Jetson | Chưa cần sử dụng trong giai đoạn 1 |
| STM32 Bluepill, SPI, động cơ | Chưa cần sử dụng trong giai đoạn 1 |
| Bộ ký hiệu cử chỉ từ giảng viên | **Phải chờ/đối chiếu đúng tài liệu gốc**, không tự coi cử chỉ minh họa là cử chỉ chính thức |
| Các chuỗi byte và pin SPI từ giảng viên | **Chưa cung cấp trong yêu cầu này**; không tự bịa giá trị hoặc sơ đồ chân |

### Mục tiêu tổng quát

Xây dựng hệ thống **nhận diện mở (open-set recognition)**: nhận ra `member_001` giữa nhiều người lạ, đồng thời luôn có lựa chọn **UNKNOWN** thay vì bắt buộc gán bất cứ khuôn mặt nào thành thành viên. Hệ thống chỉ cho phép người thực, được đăng ký hợp lệ, điều khiển; không cho phép dùng ảnh, bản in hoặc video giả dạng.

### Thứ tự ưu tiên

1. **An toàn quyền điều khiển:** không cấp quyền cho người lạ, không có lệnh động cơ khi chưa xác thực hoặc khi đang nghi ngờ.
2. **Đúng danh tính:** nhận ra thành viên kể cả khi nhiều khuôn mặt cùng xuất hiện và vị trí thành viên thay đổi.
3. **Chống giả mạo:** tách kiểm tra danh tính khỏi kiểm tra người thật.
4. **Đúng chủ thể cử chỉ:** cử chỉ của người lạ không được mượn quyền của thành viên.
5. **Chính xác, ổn định, đáp ứng thời gian thực**, có đo lường bằng tập kiểm thử độc lập.
6. **Tính kế thừa:** đổi nguồn ảnh hoặc đích truyền dữ liệu mà không thay lõi nghiệp vụ.

---

## 3. Định nghĩa đúng của yêu cầu “phát hiện một thành viên giữa rất nhiều người”

- **Không đếm theo đa số:** chỉ cần **ít nhất một thành viên đã xác thực thành công** thì hệ thống có thể chuyển từ `LOCKED` sang `ARMED` (cho phép tiếp nhận cử chỉ), dù trong khung hình có nhiều người lạ.
- **Không đồng nghĩa tự chạy động cơ:** phát hiện thành viên chỉ **mở quyền**, động cơ chỉ thực thi khi nhận được cử chỉ hợp lệ của thành viên đó.
- **Không dùng “có thành viên trong hình” làm quyền toàn cục:** nếu 1 thành viên đứng cạnh 2 người lạ, cử chỉ của 2 người lạ vẫn bị từ chối.
- **Theo dõi từng người:** mỗi khuôn mặt/người có `track_id`, kết quả nhận dạng, trạng thái sống (liveness), trạng thái quyền và thời gian hiệu lực riêng.
- **Người ở phía sau:** hệ thống cố gắng phát hiện mặt nhỏ hoặc lệch góc nếu mặt còn đủ vùng nhìn thấy. Khi mặt bị che hoàn toàn, **không thể bảo đảm nhận ra ngay bằng camera 2D**; phải hiển thị `OCCLUDED/UNCERTAIN`, không gán danh tính bằng suy đoán.
- **Tránh nhận diện nhầm khi chuyển vị trí:** khi mất theo dõi hoặc hai người cắt ngang nhau, phải tái xác thực trước khi cho phát lệnh; không chuyển nhầm quyền từ track này sang track khác.

### Kịch bản đích tối thiểu

`member_001` đứng giữa hoặc phía sau `outsider_001`, `outsider_002` → phát hiện nhiều mặt → gán đúng `member_001` nếu mặt đủ rõ → xác thực người thật → mở quyền **chỉ cho track của `member_001`** → chỉ chấp nhận cử chỉ gắn với track của người đó.

---

## 4. Kiến trúc phần mềm: laptop trước, Jetson sau

```text
                  ┌─────────────────────────────────┐
                  │        VIDEO SOURCE              │
                  │ Webcam laptop / RTSP IP Camera   │
                  └────────────────┬────────────────┘
                                   │ frame + timestamp
                                   ▼
                  ┌─────────────────────────────────┐
                  │    FACE + PERSON DETECTION       │
                  │ phát hiện nhiều người, nhiều mặt │
                  └────────────────┬────────────────┘
                                   ▼
                  ┌─────────────────────────────────┐
                  │    MULTI-OBJECT TRACKING         │
                  │ track_id ổn định theo thời gian  │
                  └───────────────┬─────────────────┘
                                  ▼
           ┌───────────────────────────────────────────┐
           │         PER-TRACK AUTHENTICATION          │
           │ Face embedding → Member / UNKNOWN         │
           │ + Liveness/PAD → LIVE / SPOOF / UNCERTAIN │
           └───────────────────────┬───────────────────┘
                                   │ verified tracks
                                   ▼
          ┌─────────────────────────────────────────────┐
          │     HAND / POSE / GESTURE PIPELINE          │
          │ phát hiện nhiều tay → gán tay cho đúng người│
          │ → nhận diện bộ cử chỉ theo đề bài           │
          └────────────────────────┬────────────────────┘
                                   ▼
          ┌─────────────────────────────────────────────┐
          │          AUTHORIZATION POLICY               │
          │ người thật + team member + đúng người làm  │
          │ cử chỉ + lệnh ổn định → ALLOW; khác → DENY  │
          └────────────────────────┬────────────────────┘
                                   ▼
          ┌─────────────────────────────────────────────┐
          │         COMMAND MAPPER / TRANSPORT          │
          │    cử chỉ → byte theo đề bài → gửi lệnh     │
          └────────────────────────┬────────────────────┘
                   ┌───────────────┴─────────────────┐
                   ▼                                 ▼
       GIAI ĐOẠN 1: MockTransport          GIAI ĐOẠN 2: JetsonSPI
       log byte giả lập vào file           GPIO/SPI đúng đề bài
                   │                                 │
                   ▼                                 ▼
         giao diện webcam                       STM32 Bluepill
         + log kiểm thử                        → PWM → động cơ
```

### 4.1. Các giao diện tuyệt đối phải tách riêng

| Interface/module | Trách nhiệm | Bản laptop | Bản Jetson |
|---|---|---|---|
| `VideoSource` | Lấy `frame`, `timestamp`, trạng thái kết nối | `WebcamSource` | `RTSPSource` hoặc camera tương thích |
| `FaceDetector` | Trả về toàn bộ khung mặt + độ tin cậy | Cùng API | Cùng API; có thể đổi engine tăng tốc |
| `FaceRecognizer` | Tạo embedding, so danh sách thành viên, trả `UNKNOWN` | Cùng logic | Tận dụng model đã export/benchmark |
| `PersonTracker` | Theo dõi `track_id` qua các frame | Cùng logic | Cùng logic |
| `LivenessChecker` | Kiểm tra giả mạo / tương tác xác thực | Cùng logic | Cùng logic hoặc model tối ưu |
| `GestureDetector` | Phát hiện tay và cử chỉ | Cùng logic | Cùng logic |
| `HandPersonAssociator` | Liên hệ tay/cử chỉ với từng người | Cùng logic | Cùng logic |
| `AuthorizationPolicy` | Quyết định `ALLOW/DENY` | **Không thay đổi** | **Không thay đổi** |
| `CommandMapper` | Tra cứu mã byte chuẩn | Cùng cấu hình | Cùng cấu hình |
| `CommandTransport` | Gửi lệnh hoặc ghi log | `MockTransport` | `SPITransport` |
| `OverlayUI` | Hiển thị trạng thái, số người, người có quyền | Giao diện laptop | Giao diện Jetson hoặc stream |

**Quy tắc:** Không để code `cv2.VideoCapture(0)` nằm bên trong lớp nhận diện khuôn mặt. Không để lệnh gọi SPI nằm trong hàm phân loại cử chỉ. Không gắn quyền xác thực vào biến toàn cục `face_found = True`.

### 4.2. Hợp đồng dữ liệu nội bộ đề xuất

```yaml
Frame:
  frame_id: int
  timestamp_ms: int
  image: image_array

PersonTrack:
  track_id: int
  face_bbox: [x1, y1, x2, y2]  # có thể null khi khuất mặt
  body_bbox: [x1, y1, x2, y2]  # nếu detector cung cấp
  identity: member_001 | UNKNOWN
  face_score: float | null
  liveness_status: LIVE | SPOOF | UNCERTAIN
  auth_status: LOCKED | CHALLENGE | VERIFIED | EXPIRED
  last_seen_ms: int

GestureEvent:
  gesture_name: string
  hand_bbox: [x1, y1, x2, y2]
  owner_track_id: int | null
  confidence: float
  stable_frames: int

AuthorizedCommand:
  owner_track_id: int
  gesture_name: string
  command_key: string
  timestamp_ms: int
  decision: ALLOW | DENY
  reason: string
```

Đây là **định dạng nội bộ tham khảo**, không phải chuỗi SPI chính thức của thầy. Mọi tham số và cấu hình model cần đưa ra file cấu hình, không hard-code trong nhiều module.

---

## 5. Lộ trình triển khai tuần tự và có thể nghiệm thu từng bước

### Giai đoạn 0 — Chuẩn hóa đề bài và môi trường

- [ ] Xác nhận hệ điều hành laptop, Python, GPU/CPU, độ phân giải camera, FPS.
- [ ] Lưu nguyên văn hình đề bài và tách rõ tiêu chí 8/9/10 điểm.
- [ ] Khi có tài liệu giảng viên: nhập danh sách **cử chỉ, chuỗi byte, chân SPI, cấu hình SPI, yêu cầu PWM** vào `config/teacher_protocol.yaml`.
- [ ] Tạo Git repo, `README.md`, môi trường phụ thuộc, script khởi động, test runner.
- [ ] Kiểm tra thiết bị camera mở được; ghi lại baseline FPS trước khi dùng model.

**Kết quả bàn giao:** màn hình webcam hoạt động ổn định; repo có cấu trúc rõ ràng; chưa cần thiết bị ngoài.

### Giai đoạn 1 — Phát hiện và theo dõi nhiều khuôn mặt

- [ ] Phát hiện **tất cả khuôn mặt** trong frame, không chỉ khuôn mặt to nhất.
- [ ] Theo dõi mỗi khuôn mặt qua các frame với `track_id` tương đối ổn định.
- [ ] Hiển thị số mặt, bounding box, ID; kiểm thử khi 3 người lần lượt ra/vào khung hình.
- [ ] Thử thành viên đứng trước, giữa, sau 2 người khác, ở rìa hình, quay trái/phải.
- [ ] Đánh dấu `UNCERTAIN` khi mặt quá nhỏ, quá mờ hoặc bị che; tránh tự đoán danh tính.

**Hoàn thành khi:** hiển thị nhiều mặt độc lập, không đánh mất người chỉ vì có người khác đứng sát camera.

### Giai đoạn 2 — Đăng ký và nhận diện `member_001` / `UNKNOWN`

- [ ] Chỉ đăng ký dữ liệu của `member_001`; **không** thêm người ngoài nhóm vào danh sách được phép.
- [ ] Thu dữ liệu đa dạng: chính diện, quay trái/phải, khoảng cách, góc độ, ánh sáng, biểu cảm; loại ảnh mờ/trùng lặp.
- [ ] Dùng face embedding từ mô hình đã huấn luyện trước, xây dựng **template** danh tính thay vì tự train mạng nhận diện lớn với chỉ 1 người.
- [ ] So khớp bằng độ tương đồng; yêu cầu ngưỡng, khoảng cách phân biệt và nhiều frame ổn định; khi chưa chắc trả `UNKNOWN`.
- [ ] Đối chiếu `outsider_001`, `outsider_002`: cả hai đều phải ở trạng thái `UNKNOWN`.
- [ ] Bảo đảm người xuất hiện sau không chiếm mất identity của người trước.

**Hoàn thành khi:** nhận ra thành viên và từ chối 2 người lạ qua nhiều lần thử độc lập.

### Giai đoạn 3 — Chống giả mạo ảnh, ảnh photo/in và video phát lại

- [ ] Phân biệt **face match** và **face liveness**: giống mặt **không có nghĩa là người thật**.
- [ ] Có kiểm tra liveness **tương tác** theo yêu cầu ngẫu nhiên, ví dụ quay trái/phải hoặc chớp mắt theo chỉ dẫn (không dùng chuỗi cố định có thể dự đoán).
- [ ] Thêm mô-đun **passive PAD** (mô hình phân biệt ảnh người thật và phương tiện giả mạo) nếu phù hợp và kiểm thử với ảnh/video thực tế.
- [ ] Kiểm soát thứ tự và thời gian thử thách; tránh dùng chuyển động tự phát đơn lẻ để kết luận `LIVE`.
- [ ] Kiểm thử ít nhất: ảnh trên điện thoại, ảnh in/photo, ảnh trên laptop, video đã quay phát lại; mẫu người thật.
- [ ] Bất kỳ trạng thái `SPOOF`, `UNCERTAIN`, quá hạn hoặc lỗi model đều **không cấp quyền**.

**Hoàn thành khi:** có log riêng cho từng kiểu giả mạo và mô tả trường hợp thành công/thất bại. Không khẳng định chống giả mạo tuyệt đối: với camera RGB 2D, một số kiểu tấn công tinh vi có thể vẫn vượt qua.

### Giai đoạn 4 — Máy trạng thái xác thực và cấp quyền

```text
LOCKED
  │ nhận diện đúng thành viên + chất lượng đủ
  ▼
CHALLENGE
  ├── hết hạn / sai / nghi ngờ ───────────────▶ LOCKED
  │ vượt thử thách + anti-spoof hợp lệ
  ▼
VERIFIED
  │ quyền tạm thời còn hiệu lực, track còn ổn định
  ▼
ARMED
  ├── cử chỉ hợp lệ của đúng track ─────────▶ EMIT_COMMAND
  └── mất track / hết hạn / giả mạo / lỗi ──▶ LOCKED + SAFE_STOP
```

- [ ] Sau khi nhận diện đúng nhưng **chưa vượt liveness**, chỉ hiển thị `PENDING/CHALLENGE`, không bật điều khiển.
- [ ] Màu xanh **chỉ hiển thị khi thực sự đã VERIFIED/ARMED**; màu đỏ/khóa khi chưa xác thực.
- [ ] Quyền ràng buộc theo `track_id` và có hạn hiệu lực; phải tái xác thực khi mất track hoặc có rủi ro đổi người.
- [ ] Không yêu cầu liveness liên tục từng frame gây chậm không cần thiết; dùng phiên xác thực ngắn, làm mới có kiểm soát.
- [ ] Tất cả lỗi webcam, model, pipeline, kết nối hoặc thời gian chờ đều chuyển về trạng thái an toàn.

**Hoàn thành khi:** không có chuyển `ARMED` chỉ vì xuất hiện khuôn mặt giống thành viên.

### Giai đoạn 5 — Phát hiện cử chỉ và gán cử chỉ cho đúng người

- [ ] Tích hợp bộ cử chỉ **đúng định nghĩa giảng viên**; nếu chưa có, dùng nhãn `DEMO_GESTURE_*` và không coi là đáp án chính thức.
- [ ] Phát hiện nhiều tay và nhiều người đồng thời, không giới hạn cứng `num_hands=1`.
- [ ] Gán bàn tay cho đúng `owner_track_id` bằng thông tin người/cơ thể, vai–khuỷu–cổ tay, vị trí tương đối và tính liên tục theo thời gian (khi có dữ liệu).
- [ ] Không chỉ chọn “tay gần khuôn mặt nhất”: cách này dễ nhầm khi người đứng chồng lên nhau.
- [ ] Nếu quan hệ tay–người không đủ chắc chắn hoặc hai người giao nhau: **không phát lệnh**.
- [ ] Thêm lọc ổn định nhiều frame, khử lặp và thời gian chờ giữa các lệnh để tránh rung và gửi dồn dập.
- [ ] Thử `member_001` làm cử chỉ A, `outsider_001` làm B, `outsider_002` làm C cùng lúc. **Chỉ A được phép** nếu thành viên đã xác thực.

**Hoàn thành khi:** xác định được không chỉ *cử chỉ gì* mà còn *của ai*, và có video chứng minh.

### Giai đoạn 6 — Mô phỏng byte/SPI trên laptop

- [ ] Tạo `MockTransport`, chỉ **ghi log byte dự kiến**, không truy cập GPIO thật.
- [ ] `CommandMapper` đọc từ `teacher_protocol.yaml`; khi chưa có dữ liệu của thầy, giữ `NOT_CONFIGURED` và không phát command thực.
- [ ] Tạo bộ kiểm thử so cử chỉ → `command_key` → giá trị byte chuẩn được cung cấp sau.
- [ ] Log cần có: thời gian, track người thực hiện, cử chỉ, quyết định cấp quyền, lý do từ chối, byte dự kiến.
- [ ] Thêm `SAFE_STOP`/timeout ở lớp policy; nội dung byte STOP phải theo giao thức được quy định, không tự giả định.

**Hoàn thành khi:** laptop mô phỏng được toàn bộ đường đi logic và tạo log kiểm thử. **Chưa được đánh dấu hoàn thành mốc SPI của 8 điểm.**

### Giai đoạn 7 — Tích hợp camera IP/Jetson

- [ ] Thay `WebcamSource` bằng `RTSPSource`, giữ nguyên định dạng `Frame`.
- [ ] Kiểm tra phiên bản Jetson/JetPack, Python, thư viện và khả năng chạy từng model trên thiết bị thật; **không giả định môi trường laptop tương thích trực tiếp**.
- [ ] Ưu tiên mô hình xuất sang định dạng có thể chạy trên thiết bị (ví dụ ONNX khi tương thích), benchmark CPU/GPU/TensorRT khi có điều kiện.
- [ ] Đo FPS, bộ nhớ, độ trễ cuối–cuối sau khi chuyển; chỉ tối ưu phần backend/model nếu cần.
- [ ] Thay `MockTransport` bằng `SPITransport` và xác minh cấu hình SPI, chân vật lý, điện áp logic, dây nối **theo tài liệu và thiết bị thực tế**.
- [ ] Kiểm tra bằng log và thiết bị đo phù hợp rằng chuỗi byte ra **đúng các chân SPI do thầy yêu cầu**.

**Hoàn thành khi:** mã lõi `AuthorizationPolicy` và logic cử chỉ không cần sửa để chuyển từ laptop sang Jetson.

### Giai đoạn 8 — Tích hợp STM32 Bluepill và động cơ

- [ ] STM32 nhận, kiểm tra và phản hồi/trạng thái nhận lệnh nếu giao thức có hỗ trợ.
- [ ] Ánh xạ byte hợp lệ sang chức năng điều khiển và PWM đúng đề bài.
- [ ] Bỏ qua lệnh lỗi, lệnh sai định dạng, lệnh hết hạn; đưa động cơ về trạng thái an toàn khi không có lệnh hợp lệ.
- [ ] Thử luồng đầy đủ: người được xác thực → cử chỉ đúng → SPI → STM32 → động cơ.
- [ ] Thử ngược lại: người ngoài nhóm, giả mạo, mất hình, mất kết nối → **không tạo lệnh chuyển động ngoài ý muốn**.

**Hoàn thành khi:** có video, log và bảng kiểm thử toàn hệ thống.

---

## 6. Chiến lược AI để ưu tiên độ chính xác thực sự

### 6.1. Chọn phương pháp nhận diện hợp lý với lượng dữ liệu hiện có

Vì mới có **01 người được phép**, không nên huấn luyện từ đầu một mạng nhận diện mặt chỉ bằng ảnh của người đó. Đề xuất:

1. Mô hình phát hiện khuôn mặt phù hợp cho nhiều khuôn mặt ở các kích thước khác nhau.
2. Bước căn chỉnh/chuẩn hóa khuôn mặt nếu model yêu cầu.
3. Mô hình face embedding **pretrained** (ví dụ hướng tiếp cận ArcFace/SFace; phải kiểm tra giấy phép model).
4. Cơ sở dữ liệu chỉ chứa embedding/template của các thành viên đã được đăng ký.
5. So khớp cosine similarity (hoặc metric do model hướng dẫn) và cơ chế `UNKNOWN`.
6. Lọc theo thời gian, kiểm tra chất lượng ảnh, xác thực người thật và quyền riêng từng track.

**Có thể chạy thử và so sánh nhiều mô hình**, nhưng phải so sánh bằng dữ liệu kiểm thử, FPS và tỷ lệ sai; không mặc định model nặng nhất sẽ tốt nhất trên Jetson.

### 6.2. Huấn luyện, tinh chỉnh và `train loss`

- `Train loss` thấp **không bảo đảm** nhận diện chuẩn: mô hình có thể overfit và gán người lạ thành thành viên.
- Với mô hình nhận diện pretrained, ban đầu có thể **không cần bước train face encoder**. Khi đó phải báo cáo trung thực: sử dụng trọng số pretrained + đăng ký template + hiệu chỉnh ngưỡng.
- Chỉ fine-tune hoặc train mô hình phân loại cử chỉ/PAD khi có đủ dữ liệu được gắn nhãn hợp lệ; theo dõi đồng thời `train loss`, `validation loss`, các chỉ số tập test và learning curve.
- Chia dữ liệu theo **phiên quay/ngày/ngữ cảnh**, không chia ngẫu nhiên các frame liền kề vào cả train và test vì sẽ tạo kết quả ảo.
- Lưu cấu hình, seed, phiên bản model, tập dữ liệu và checkpoint tốt nhất theo validation; tránh lựa chọn checkpoint dựa trên tập test.
- Không đặt ngưỡng `loss < 0.1` tùy tiện: giá trị loss phụ thuộc hàm mất mát và mô hình.

### 6.3. Ngưỡng nhận diện

- Ngưỡng ban đầu là **tham số cần hiệu chỉnh**, không phải hằng số chung áp dụng mọi model.
- Mục tiêu là giảm **false accept** (nhầm người lạ thành thành viên), ngay cả khi cần tăng số lần yêu cầu thử lại.
- Với ảnh mờ/xa/che mặt, nên trả về `UNKNOWN/UNCERTAIN` để an toàn thay vì cố gán member.
- Khi mở rộng danh sách từ 1 thành viên lên N người, chỉ thêm đăng ký/template, không viết lại toàn bộ luồng xác thực.

### 6.4. Chống giả mạo theo hai lớp

| Lớp | Vai trò | Giới hạn phải báo cáo |
|---|---|---|
| **Passive PAD** | Phân tích dấu hiệu trong ảnh/video để ước lượng thật/giả | Dễ phụ thuộc chất lượng camera, ánh sáng, thiết bị trình chiếu và miền dữ liệu |
| **Active challenge-response** | Yêu cầu thao tác ngẫu nhiên trong thời gian xác định và kiểm tra chuyển động phù hợp | Làm tăng thời gian đăng nhập, và bản thân nó không bảo đảm chống mọi video giả hoặc cách tấn công tinh vi |

Đề xuất kết hợp hai lớp khi tài nguyên cho phép. Chống giả mạo ở giai đoạn đầu phải được **thử thực tế**; không coi việc quay trái/phải đơn thuần là bằng chứng chắc chắn. Các báo cáo NIST cũng nhấn mạnh khả năng PAD khác nhau đáng kể theo loại tấn công.

---

## 7. Dữ liệu hiện có: 1 thành viên và 2 người ngoài nhóm

### 7.1. Quy định danh tính

```yaml
registered_members:
  - id: member_001
    role: team_member

negative_test_subjects:
  - id: outsider_001
    role: outsider_test_only
  - id: outsider_002
    role: outsider_test_only
```

**Không đưa hai người ngoài nhóm vào `registered_members`.** Dữ liệu của họ chỉ có thể dùng cho phép thử từ chối người không đăng ký và để đánh giá nếu họ đồng ý tham gia. Không có quyền sử dụng nhận diện khuôn mặt của người khác mà chưa được cho phép.

### 7.2. Kế hoạch thu thập dữ liệu đề xuất

| Loại dữ liệu | Kịch bản | Mục đích |
|---|---|---|
| Ảnh/video đăng ký của `member_001` | Nhiều góc đầu, khoảng cách, ánh sáng; ảnh đủ nét và khác nhau | Tạo nhiều template chất lượng |
| Video test người thật của `member_001` | Quay **vào ngày/phiên khác** khi đăng ký | Đo tỷ lệ nhận đúng, tỷ lệ từ chối nhầm |
| Video test `outsider_001` và `outsider_002` | Từng người và đứng chung với member | Đo tỷ lệ cấp quyền nhầm |
| Video ba người | Người đi qua nhau, đổi vị trí, thành viên ở hậu cảnh, che khuất một phần | Đo theo dõi, nhận diện và quyền từng người |
| Ảnh/giấy in/video chiếu mặt `member_001` | Dùng theo đúng các kiểu giả mạo trong yêu cầu | Kiểm thử PAD |
| Các phiên nhiều tay | Người trong/ngoài nhóm cùng làm cử chỉ | Kiểm thử gán tay cho người và lọc quyền |

**Quy mô khởi đầu tham khảo:** chọn khoảng 50–100 ảnh **đa dạng, có chất lượng** của thành viên để thử đăng ký; ưu tiên nhiều hoàn cảnh hơn số frame gần giống nhau. Sau đó thiết lập **tập test độc lập theo phiên**, ghi số ca thử thực tế; không dùng cùng một clip để vừa chọn ngưỡng vừa báo cáo độ chính xác. Con số này là gợi ý bắt đầu, không phải điều kiện bắt buộc hay bảo chứng hiệu quả.

### 7.3. Quản lý dữ liệu và quyền riêng tư

- Thu hình những người tham gia test khi họ đã đồng ý; ưu tiên lưu máy cục bộ.
- Không đưa khuôn mặt thật, template nhận dạng hoặc video nhạy cảm lên repository công khai.
- Đặt `.gitignore` cho `data/raw`, `data/processed`, `models/private`, `logs/private`.
- Dùng ID thay tên thật trên giao diện test; có thể xóa dữ liệu cá nhân theo yêu cầu người tham gia.
- Lưu đủ metadata phiên thử: ngày, ánh sáng, vị trí, khoảng cách xấp xỉ, tình huống, nhãn thật/giả.

---

## 8. Bộ kiểm thử bắt buộc theo đúng mục tiêu và mốc điểm

### 8.1. Ma trận test nghiệm thu

| ID | Điều kiện | Kỳ vọng | Mốc |
|---|---|---|---|
| F01 | Chỉ `member_001`, mặt rõ, người thật, xác thực xong | `VERIFIED/ARMED`; cho phép **cử chỉ của người này** | 8 |
| F02 | Chỉ `outsider_001` | `UNKNOWN`, `LOCKED`, không có lệnh | 8 |
| F03 | Chỉ `outsider_002` | `UNKNOWN`, `LOCKED`, không có lệnh | 8 |
| F04 | `member_001` + 2 outsiders cùng khung | Member đúng; 2 người lạ bị khóa | 10 |
| F05 | Member đứng ở hậu cảnh, còn thấy mặt | Vẫn cố gắng nhận và theo dõi; nếu không đủ ảnh thì `UNCERTAIN` | 10 |
| F06 | Thành viên bị che mặt hoàn toàn | Không suy đoán danh tính; không cấp quyền mới | 10 |
| F07 | Người lạ đứng gần camera, member đứng sau | Không chỉ xử lý khuôn mặt lớn nhất | 10 |
| F08 | Ảnh mặt member trên điện thoại | `SPOOF/UNCERTAIN`, từ chối | 9 |
| F09 | Ảnh mặt member in trên giấy/photo | `SPOOF/UNCERTAIN`, từ chối | 9 |
| F10 | Video mặt member phát lại trên màn hình | `SPOOF/UNCERTAIN`, từ chối | 9 |
| F11 | Member thật thực hiện challenge ngẫu nhiên hợp lệ | Có khả năng vượt xác thực | 9 |
| F12 | Member thật chưa thực hiện challenge | Không bật quyền trước hạn | 9 |
| G01 | Member đã được xác thực thực hiện cử chỉ hợp lệ | Sinh đúng `command_key`, đối chiếu byte theo thầy | 8 |
| G02 | Outsider làm cử chỉ khi không có member | Không tạo lệnh | 8 |
| G03 | Member đã xác thực đứng yên; outsider làm cử chỉ | Không tạo lệnh từ outsider | 10 |
| G04 | Member và outsider cùng làm hai cử chỉ khác nhau | Chỉ lệnh của member được phép | 10 |
| G05 | Ba người đồng thời làm cử chỉ | Không nhầm chủ thể; trường hợp khó xác định thì từ chối an toàn | 10 |
| G06 | Người di chuyển chéo nhau, tay vắt qua người khác | Không chuyển quyền sang tay của người lạ | 10 |
| S01 | Mô phỏng lệnh ở laptop | Log chính xác `decision`, `reason`, `command_key`, `bytes` khi có cấu hình | Chuẩn bị 8 |
| S02 | Truyền SPI thật trên Jetson | Chuỗi byte và tín hiệu đúng **chân SPI giảng viên chỉ định** | 8 |
| S03 | Mất camera, mất track, timeout, mất kết nối | Khóa phát lệnh; thực hiện trạng thái an toàn khi có phần cứng | 8–10 |
| S04 | SPI → STM32 → PWM/motor | Phần nhúng thực thi đúng lệnh đã xác thực | Tích hợp BTL |

### 8.2. Chỉ số cần thống kê, không chỉ chụp màn hình đẹp

- **Face detection recall:** số mặt phát hiện đúng / tổng số mặt có thể quan sát và được gán nhãn.
- **Member recall / genuine accept rate:** số lần member thật được nhận đúng / tổng số lần member thật đủ điều kiện.
- **False accept rate (FAR) theo lần thử:** số lần người lạ được cấp quyền nhầm / tổng số lần người lạ thử; ghi cả số lần và mẫu số.
- **False reject rate (FRR):** số lần member thật bị từ chối / tổng số lần thử hợp lệ.
- **APCER:** tỷ lệ lần thử giả mạo vượt PAD trong nhóm tấn công thử nghiệm.
- **BPCER:** tỷ lệ lần thử người thật bị PAD từ chối.
- **Gesture precision/recall** và **tỷ lệ gán đúng chủ thể cử chỉ**, đặc biệt khi 3 người xuất hiện.
- **FPS thực đo, p50/p95 latency**, RAM/VRAM, thời gian xác thực và độ trễ từ cử chỉ đến lệnh.
- **Train/validation loss**, nếu thực sự có mô hình được huấn luyện hoặc fine-tune.

**Mốc mục tiêu nội bộ đề xuất cho thử nghiệm nhỏ (không phải chuẩn của thầy):** cố gắng có **0 lượt cấp quyền sai** trong toàn bộ ca negative/giả mạo đã thử; báo cáo đầy đủ mẫu số và các lỗi còn tồn tại. Không suy ra FAR = 0 trong thực tế chỉ vì 2 người lạ thử vài chục lần. Khi mở rộng số người và điều kiện, tiếp tục đo lại.

### 8.3. Mẫu ghi kết quả kiểm thử

```csv
test_id,session_id,subject_id,is_member,is_live,has_multiple_people,gesture_owner,expected_decision,actual_decision,latency_ms,pass,notes
F01,session_01,member_001,true,true,false,member_001,ALLOW,,,,
F02,session_02,outsider_001,false,true,false,outsider_001,DENY,,,,
F08,session_03,member_001,true,false,false,unknown,DENY,,,,
G04,session_04,mixed,true,true,true,outsider_001,DENY,,,,
```

Các dòng trên là **mẫu để điền sau khi chạy**, không phải kết quả đã đạt. Thống kê được tạo từ log thật, không điền sẵn chỉ số thành công.

---

## 9. Hành vi giao diện khi demo webcam laptop

### Các nhãn và màu theo trạng thái (gợi ý)

- `UNKNOWN / LOCKED` — đỏ; không được phát lệnh.
- `MATCHED, CHECKING LIVENESS` — vàng/cam; chưa có quyền.
- `VERIFIED / ARMED` — xanh; chỉ người này có thể cấp lệnh.
- `SPOOF DETECTED` — đỏ, hiển thị lý do từ chối.
- `OCCLUDED / LOW CONFIDENCE` — cam; không suy diễn kết quả.
- `GESTURE: ... / OWNER: track_...` — chỉ hiển thị lệnh khi gán chủ thể đủ tin cậy.
- `SIMULATED BYTE OUTPUT` — hiển thị rõ rằng đây là **giả lập**, chưa phải SPI thật.

Bảng trạng thái nên có: FPS, số khuôn mặt, số người đang được theo dõi, số thành viên đã xác thực, trạng thái anti-spoof, người vừa thực hiện cử chỉ, kết quả `ALLOW/DENY`, thông báo lý do. Cảnh báo người ngoài nhóm nên hiển thị trên giao diện/log; tránh báo động lặp quá nhiều lần cho cùng một track.

---

## 10. Cấu trúc thư mục dự án khuyến nghị

```text
BTL_Face_Gesture_Motor/
├── README.md
├── AGENTS.md                       # Tùy chọn: quy tắc cho trợ lý code
├── requirements-laptop.txt
├── docs/
│   ├── de_bai_goc/                 # Ảnh/PDF đề bài và yêu cầu thầy
│   ├── architecture.md
│   ├── test_plan.md
│   └── test_report.md
├── config/
│   ├── laptop.yaml
│   ├── jetson.yaml
│   └── teacher_protocol.yaml       # Cử chỉ/byte/SPI chỉ nhập khi đã được cung cấp
├── src/
│   ├── app.py
│   ├── camera/
│   │   ├── base.py
│   │   ├── webcam.py
│   │   └── rtsp.py
│   ├── vision/
│   │   ├── face_detector.py
│   │   ├── face_recognizer.py
│   │   ├── tracker.py
│   │   ├── liveness.py
│   │   ├── person_pose.py
│   │   ├── hand_gesture.py
│   │   └── hand_person_assoc.py
│   ├── core/
│   │   ├── types.py
│   │   ├── auth_state.py
│   │   ├── authorization.py
│   │   └── command_mapper.py
│   ├── transport/
│   │   ├── base.py
│   │   ├── mock_transport.py
│   │   └── spi_transport.py
│   └── ui/
│       └── overlay.py
├── models/
│   ├── public_models/              # Model có giấy phép sử dụng rõ ràng
│   └── private/                    # Không push Git công khai
├── data/
│   ├── raw/                        # Không push Git công khai
│   ├── processed/                  # Không push Git công khai
│   └── splits/
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── scenarios/
│   └── fixtures/
├── tools/
│   ├── enroll_member.py
│   ├── benchmark.py
│   ├── evaluate.py
│   └── export_model.py
├── logs/
└── outputs/
    ├── screenshots/
    └── demo_videos/
```

### Quy định chất lượng code

- Chỉ một nơi quản lý ngưỡng và cấu hình; mọi thay đổi phải có ghi chú trong log thử nghiệm.
- Module mới cần có ít nhất test đường đi thành công và test trường hợp từ chối/an toàn.
- Không sửa dữ liệu gốc hoặc mã/byte/chân SPI do thầy cung cấp nếu chưa được cho phép.
- Mỗi giai đoạn hoàn thiện thành một commit riêng, có thể khôi phục bản đang chạy tốt.
- Không loại bỏ mô-đun đang chạy tốt chỉ để cài lại mô hình mới; so sánh trước/sau bằng cùng bộ test.

---

## 11. Tương thích Jetson và phần cứng về sau

### 11.1. Những điều phải kiểm tra khi có Jetson

1. Model Jetson chính xác và phiên bản JetPack/L4T đang chạy; Jetson Nano đời cũ có giới hạn khác các dòng mới.
2. Python, kiến trúc ARM64, phiên bản PyTorch/OpenCV/ONNX Runtime/TensorRT thực sự cài được trên thiết bị.
3. Bộ nhớ, dung lượng lưu trữ và nhiệt độ khi chạy đồng thời face detection, tracking, PAD, pose, hand detection.
4. Có thể cần đổi **backend suy luận** hoặc giảm độ phân giải, sử dụng phát hiện định kỳ và tracking ở các frame xen kẽ; không đổi nguyên tắc authorization.
5. Camera RTSP có độ trễ, khung hình lỗi và tái kết nối: phải có timestamp, watchdog và hành vi khóa an toàn.
6. Pinout, chế độ SPI master/slave, clock, mode CPOL/CPHA, CS, tần số, dữ liệu byte và cách kiểm tra trên Jetson/STM32 phải theo đúng quy định được giao.

### 11.2. Nguyên tắc đảm bảo tính kế thừa

Chỉ chấp nhận thay đổi môi trường nếu các bài test sau còn đạt:

- `WebcamSource` và `RTSPSource` tạo đầu ra theo cùng hợp đồng `Frame`.
- Bộ video test cố định tạo ra kết quả nhận diện/cấp quyền tương đương giữa laptop và Jetson **trong giới hạn sai lệch được đo và báo cáo**.
- `AuthorizationPolicy` không biết đang chạy trên laptop hay Jetson.
- `MockTransport` và `SPITransport` nhận cùng một `AuthorizedCommand`.
- Tất cả lỗi backend mới đều rơi về `DENY/SAFE_STOP` chứ không cấp quyền mặc định.

**Không cam kết khả năng “vẫn tốt như ban đầu” khi chưa benchmark trên phần cứng thật.** Mục tiêu là giảm tối đa việc viết lại và phát hiện sớm sai lệch qua test hồi quy.

---

## 12. Danh sách đầu ra phải có trước khi báo cáo BTL

| Đầu ra | Nội dung | Thời điểm |
|---|---|---|
| D1 | Repo, sơ đồ kiến trúc, hướng dẫn chạy | Giai đoạn 0 |
| D2 | Video phát hiện/track nhiều người trên webcam | Giai đoạn 1 |
| D3 | Demo nhận đúng `member_001`, từ chối 2 outsiders | Giai đoạn 2 |
| D4 | Demo đối phó ảnh, ảnh in và video giả mạo, có log | Giai đoạn 3 |
| D5 | Demo trạng thái xác thực, cấp quyền theo người | Giai đoạn 4 |
| D6 | Demo ba người làm cử chỉ, chỉ đúng người có quyền | Giai đoạn 5 |
| D7 | Log mô phỏng chuyển cử chỉ sang dữ liệu lệnh | Giai đoạn 6 |
| D8 | Video + xác nhận tín hiệu byte tại chân SPI Jetson | Giai đoạn 7 |
| D9 | Video SPI – STM32 – động cơ, tình huống mất kết nối | Giai đoạn 8 |
| D10 | Bảng kết quả: FAR, FRR, spoofing, nhiều người, FPS, latency | Kết thúc |

### Checklist báo cáo trước khi xin đánh giá

- [ ] Dữ liệu, model, ngưỡng và phương pháp đo được mô tả đầy đủ.
- [ ] Chứng minh **không nhận nhầm người lạ là thành viên** với các ca đã thử.
- [ ] Có ít nhất 3 tình huống giả mạo tương ứng ảnh số, ảnh giấy và video phát lại.
- [ ] Có demo nhiều người **cùng** thực hiện cử chỉ và kiểm soát đúng chủ thể.
- [ ] Có log mô phỏng trước; sau đó có bằng chứng SPI thật trên Jetson.
- [ ] Có bảng cử chỉ và mã byte **đúng theo tài liệu thầy cho**.
- [ ] Có bảng thử nghiệm các trường hợp lỗi và trạng thái an toàn.
- [ ] Không báo cáo tỷ lệ 100% hay loss rất thấp nếu thiếu số lần thử và minh chứng.

---

## 13. Thứ tự công việc NGAY BÂY GIỜ (chỉ dùng webcam laptop)

Chỉ triển khai các công việc sau trước; **chưa cắm Jetson, camera IP, STM32**:

1. **Dựng khung project, cấu hình và webcam** với đầu vào `VideoSource`.
2. **Phát hiện nhiều mặt + theo dõi `track_id`** khi 3 người đứng chung trong khung.
3. **Đăng ký 1 thành viên (`member_001`)**, dựng hệ thống nhận diện `MEMBER/UNKNOWN`, test 2 người ngoài nhóm.
4. **Lắp lớp liveness độc lập**, test ảnh màn hình/ảnh in/video giả mạo; không bật xanh trước khi xác thực thành công.
5. **Bổ sung pose/hand association + gesture**, kiểm tra chỉ cử chỉ của đúng người được chuyển đến `CommandMapper`.
6. **Tích hợp `MockTransport`**, tạo video và báo cáo đánh giá định lượng trên laptop.
7. Sau khi toàn bộ test laptop đạt mức chấp nhận, **mới chuyển sang RTSP/Jetson/SPI/STM32** và chạy lại bộ test hồi quy.

**Điều kiện chặn bắt buộc:** Không sang bước tiếp theo chỉ vì màn hình hiển thị đẹp. Bước hiện tại phải có kết quả test, log, lỗi đã biết và commit có thể chạy lại.

### Phần việc ưu tiên số 1

> **Xây dựng webcam đa khuôn mặt và nhận diện 1 thành viên giữa 2 người lạ, với kết quả `UNKNOWN` rõ ràng và quyền xác thực gắn từng người.** Đây là nền móng cho chống giả mạo và bài toán 10 điểm, đồng thời giúp tránh phải viết lại khi chuyển lên Jetson.

---

## 14. Những đầu vào cần bổ sung từ giảng viên trước khi triển khai giao tiếp thật

- [ ] Hình/tài liệu **định nghĩa chính xác từng cử chỉ** và trạng thái động cơ tương ứng.
- [ ] **Chuỗi byte chính xác** cho từng cử chỉ, độ dài gói và thứ tự byte.
- [ ] **Sơ đồ chân SPI** sử dụng trên Jetson và Bluepill, nguồn điện và dây nối.
- [ ] Thông số SPI (master/slave, mode, clock, CS, cách kết thúc/đồng bộ gói).
- [ ] Yêu cầu PWM/chiều quay/tốc độ động cơ và điều kiện STOP.
- [ ] Loại Jetson cụ thể, nguồn và loại camera IP sẽ sử dụng.

Không đưa các giá trị tự đoán vào `teacher_protocol.yaml` rồi coi như đã đáp ứng đề bài. Với phần cứng, kiểm tra sơ đồ và cấp nguồn đúng thông số thiết bị dưới sự hướng dẫn của giảng viên.

---

## 15. Tài liệu kỹ thuật tham khảo

1. **MediaPipe Hand Landmarker (Python)** — cấu hình số tay, xử lý video/live stream, tracking: https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker/python
2. **MediaPipe Gesture Recognizer** — kết quả nhãn cử chỉ và landmarks, hỗ trợ nhiều tay khi cấu hình phù hợp: https://developers.google.com/edge/mediapipe/solutions/vision/gesture_recognizer
3. **NIST FATE PAD (NISTIR 8491)** — đánh giá chống giả mạo hình ảnh/video trên camera 2D và giới hạn phương pháp: https://www.nist.gov/publications/face-analysis-technology-evaluation-fate-part-10-performance-passive-software-based
4. **NIST Face in Video Evaluation (FIVE)** — vấn đề nhận diện đúng người hoặc bỏ qua người lạ trong luồng video: https://www.nist.gov/programs-projects/face-video-evaluation-five
5. **NVIDIA JetPack SDK 4.6.5** — tài liệu tham chiếu nếu sử dụng Jetson Nano với nhánh JetPack tương ứng: https://developer.nvidia.com/jetpack-sdk-465

**Lưu ý:** các đường dẫn là tài liệu tham khảo thiết kế, không thay thế tài liệu giáo viên hoặc kiểm tra tương thích trên phần cứng thực tế.

---

## 16. Tiêu chí thành công cuối cùng của đề tài

**Một người thuộc nhóm đứng trong đám đông, có khuôn mặt đủ quan sát để nhận diện và vượt qua kiểm tra người thật. Hệ thống gán danh tính và quyền cho đúng người đó. Khi nhiều người đồng thời làm cử chỉ, chỉ cử chỉ được gán chắc chắn cho người có quyền mới sinh ra chuỗi byte theo quy định. Chuỗi byte được Jetson phát ra đúng chân SPI; STM32 nhận và điều khiển động cơ. Ảnh giấy, ảnh màn hình, video giả mạo, người lạ và các tình huống không chắc chắn không thể tự tạo quyền điều khiển.**

Đây là **mục tiêu nghiệm thu**, không phải kết luận hệ thống đã đạt; mọi khẳng định hiệu quả phải dựa trên video, log và phép thử độc lập.
