# BTL tổng hợp — khuôn mặt → khung người → viết chữ trên không → SPI

Ghép hai repo của nhóm thành một chương trình chạy được:

- [BTL-AI](https://github.com/Qoquetoi666666/BTL-AI): nhận diện khuôn mặt, chống giả mạo, nhãn TRUE/FALSE/SPOOF theo từng mặt.
- [airwrite-ai-spi](https://github.com/TBAH-IOT/airwrite-ai-spi): theo dõi ngón trỏ, nhận dạng chữ S/G/R/T, xuất hai byte SPI.



```
Camera ─► [BTL-AI] khuôn mặt: TRUE / FALSE / SPOOF
            │
            ▼
        Tầng 1: MediaPipe Pose ─► keypoint cơ thể ─► bounding box từng người
            │      gắn mặt TRUE với đúng một khung người (mũi nằm trong khung mặt)
            ▼
        Tầng 2: MediaPipe Hand chỉ chạy trong khung của người điều khiển
            │      chọn bàn tay nằm ở cổ tay phải của chính người đó
            ▼
        [airwrite] ngón trỏ ─► nét vẽ ─► model chữ S/G/R/T/UNKNOWN
            │
            ▼
        [airwrite] SpiEngine ─► 2 byte trên MOSI 
```

## Chạy thử trên Windows

Cần Python 3.11–3.13. Bản Git đã kèm mã khuôn mặt trong `external/BTL-AI`; phần airwrite được script tải nếu còn thiếu, khi đó cần Git.

1. Bấm đúp `CHAY_THU.bat`. Lần đầu script tự tạo `.venv`, cài thư viện, tải hai repo vào `external/`
   và tải hai model MediaPipe vào `models/` (cần mạng, mất vài phút).
2. Trình duyệt tự mở `http://127.0.0.1:8770/`.
3. Đứng trước webcam sao cho thấy đầu, hai vai và tay phải.

`CHAY_THU.bat` chạy **chế độ thử**: bỏ qua khuôn mặt, người to nhất trong khung là người điều khiển.
Dùng chế độ này để thử phần khung người, bàn tay, viết chữ và byte SPI mà không cần có mặt trong gallery.

`CHAY_XAC_THUC.bat` chạy **đầy đủ**: chỉ thành viên có trong gallery của BTL-AI và vượt chống giả mạo mới được điều khiển.
Bản mã AI trong `external/BTL-AI` không kèm gallery cá nhân. Máy chạy cần gallery đã đăng ký hợp lệ;
trỏ `face.gallery` trong `config/system.json` tới file gallery cục bộ. Không dùng ảnh/video test làm template.

Linux/Jetson: `./setup.sh` rồi `./run.sh --face off` hoặc `./run.sh --face passive`.

## Bản AI tối ưu cho Jetson

Đã tích hợp gói bàn giao `btl-jetson-toi-uu`: model chữ dùng ONNX Runtime, mặt và Pose chạy ở luồng nền,
và chỉ bám một bàn tay khi đang viết. Chạy bằng `chay_jetson.py` để bật các tối ưu này.
Model ONNX và dữ liệu cá nhân hoá được quản lý tại `models/jetson/personalized_v5/`,
không phụ thuộc vào việc chép model vào thư mục `external/` đang bị Git bỏ qua.

Với môi trường đã cài theo `setup.sh` (Python ≥ 3.11):

```bash
git pull --ff-only
.venv/bin/python -m pip install 'onnxruntime>=1.16.3,<2'
.venv/bin/python kiem_tra.py
.venv/bin/python chay_jetson.py --source 0 --face off --host 0.0.0.0
```

`kiem_tra.py` phải kết thúc bằng `DAT`. Có thể dùng `--chi-chu` để chỉ đối chiếu 36 mẫu chữ,
không chạy MediaPipe. Sau khi thử ổn, đổi `--face off` thành `--face passive`.
Mở `http://<IP-Jetson>:8770/` trên laptop. `requirements-jetson.txt` cung cấp các thư viện chạy
cho Python ≥ 3.11 khi không cần cài PyTorch; vẫn cần tải hai repo và model MediaPipe theo `setup.sh`.

Với camera GStreamer đã thiết lập trên Jetson:

```bash
export BTL_GST='rtspsrc location=rtsp://... ! rtph264depay ! h264parse ! nvv4l2decoder ! nvvidconv ! video/x-raw ! appsink'
.venv/bin/python chay_jetson.py --face off --host 0.0.0.0
```

Cũng có thể dùng `BTL_GST_FILE` trỏ tới file Python chứa chuỗi `appsink`, hoặc file sẵn có `~/test_cam.py`.
`--source` nhận webcam, video, RTSP hoặc chuỗi GStreamer; nếu không chỉ định, launcher dùng nguồn camera
từ cấu hình/biến môi trường như chương trình gốc. Bộ giải mã NVIDIA cần GStreamer/JetPack phù hợp trên Jetson.

Wheel trong `wheels/` chỉ dành cho **Linux aarch64, CPython 3.8** và môi trường Jetson Python 3.8 đã được điều chỉnh riêng.
Repo hiện vẫn yêu cầu Python ≥ 3.11; wheel đó không làm bản cài mới tương thích Python 3.8.
Xem [BAN_GIAO.md](BAN_GIAO.md) để cài vào môi trường cũ, đọc kết quả đo và các biến tuỳ chỉnh.

SPI thật vẫn cần các xác nhận trong cấu hình, model đã nghiệm thu và xác thực khuôn mặt.
`BTL_CHU_NHO=1` chỉ dùng thử nghiệm, bị chặn khi bật `--spi`.
Kết quả mặt/Pose ở luồng nền được dùng tối đa 700 ms mặc định; cần đo lại độ trễ và độ chính xác
trên Jetson/camera thật trước khi nối động cơ.

## Thao tác viết

| Cử chỉ tay phải | Tác dụng |
|---|---|
| Giơ riêng ngón trỏ, giữ yên khoảng 0,65 giây | Bắt đầu ghi nét |
| Di chuyển ngón trỏ | Viết |
| Chụm ngón cái và ngón trỏ | Nhấc bút (để viết nét rời, ví dụ chữ T) |
| Nắm tay 0,6 giây | Kết thúc, nhận dạng và gửi lệnh |
| Mở bàn tay 0,8 giây | Sang chữ tiếp |
| Dấu V 0,7 giây | Huỷ nét, gửi STOP |

Hình hiển thị được lật gương để chữ bạn viết hiện đúng chiều. Model vẫn xử lý ảnh gốc.

## Luật khi có nhiều người

- Mỗi khung người có một mã theo dõi. Quyền điều khiển gắn với **một khung người**, không chuyển sang người khác.
- Mặt TRUE phải gắn được với đúng một khung người; mơ hồ thì không cấp quyền.
- Model bàn tay chỉ chạy trong khung của người điều khiển. Mỗi bàn tay mang nhãn tay phải được chấm riêng:
  - **Cỡ bàn tay** phải tương xứng với vai, hai tai và khung mặt của người điều khiển. Tay của người ở xa phía sau nhỏ hơn nên bị loại.
  - **Cổ tay của Pose** chỉ được tin khi cẳng tay Pose vẽ ra có độ dài hợp với cỡ bàn tay (`hand.min_hand_forearm_ratio`).
    Pose hay "vẽ" tay người điều khiển lên cánh tay người khác khi tay thật bị khuất; lúc đó cẳng tay dài bất thường và bị coi là không khớp.
  - Bàn tay được Pose xác nhận cần tỉ lệ cỡ ≥ `hand.min_scale_ratio` (0,7); không được xác nhận thì cần ≥ `hand.min_scale_ratio_unconfirmed` (0,85) và nằm trong tầm với tính từ vai phải.
  - Bàn tay sát cổ tay của một người khác (khi Pose tách được người đó), hoặc khớp cỡ với một khuôn mặt khác hơn (kể cả mặt vừa bị che trong 4 giây gần nhất) thì bị loại.
- Khi có nhiều bàn tay hợp lệ: ưu tiên bàn tay đang **giơ riêng ngón trỏ**. Hai bàn tay cùng cử chỉ và điểm gần bằng nhau thì chưa chọn, nhưng không huỷ gì.
- **Khoá bàn tay**: từ lúc bắt đầu giữ ngón trỏ cho tới khi xong chữ, hệ thống bám theo đúng bàn tay đó qua từng frame và bỏ qua mọi bàn tay khác.
  Người khác đưa tay vào không làm mất nét. Nếu bàn tay đang viết mất quá 0,5 giây thì nét bị huỷ chứ không chuyển sang tay khác.
- Trang web hiện tỉ lệ "cỡ tay/thân", việc cánh tay Pose có khớp không và độ tin cậy cổ tay ở ô "Người trong khung hình" để chỉnh ngưỡng theo camera thật.
- Hai khung người chồng lên nhau quá nhiều thì cả hai bị cấp mã mới, quyền bị thu hồi và phải xác thực lại.
- Nhãn mặt của BTL-AI có thể chập chờn vài frame. Quyền được giữ tối đa `face.reverify_ms` (2,5 giây)
  nếu khung người vẫn liên tục; gặp FALSE hoặc SPOOF trên người đó thì thu hồi ngay.
- Nếu nhiều thành viên cùng hợp lệ: người được quyền trước giữ quyền; nếu cùng lúc thì chọn mặt to nhất
  (gần camera nhất). Đặt `face.preferred_member` để cố định một người.

## Ba chế độ khuôn mặt (`--face`)

| Chế độ | Ý nghĩa |
|---|---|
| `off` | Thử nghiệm, không xác thực. SPI thật bị chặn. |
| `passive` | Danh tính + chống giả mạo thụ động của BTL-AI (nhãn TRUE tự động). |
| `challenge` | Thêm thử thách quay đầu của BTL-AI; sau khi vượt, phiên điều khiển kéo dài `face.challenge_session_ms`. |

Tác giả BTL-AI ghi chế độ tự động là "chỉ hiển thị, không cấp quyền". Ở đây nhãn TRUE đó được dùng để cấp quyền
vì thử thách quay đầu chỉ cho 10 giây mỗi lần. Nhóm nên thống nhất chọn `passive` hay `challenge` khi demo.

Thêm thành viên mới: đăng ký bằng công cụ của repo BTL-AI (clone đầy đủ repo đó, xem `scripts/enroll.sh`),
rồi trỏ `face.gallery` và `face.config` trong `config/system.json` tới gallery mới.

## SPI và phần cứng

Bảng mã nằm trong `config/spi_protocol.json`. Giá trị hiện tại là **ví dụ** lấy từ repo airwrite, chưa phải mã thầy giao:

| Chữ | Hành động | Hai byte trên MOSI |
|---|---|---|
| S | Quay thuận | `0x29 0x33` |
| G | Quay ngược | `0x19 0x04` |
| R | Tăng tốc | `0x02 0x24` |
| T | Giảm tốc | `0x3C 0x9E` |
| STOP | Dừng | `0x00 0x00` |
| Heartbeat | Còn sống | `0xA5 0x5A` |

Mỗi lệnh là một lần truyền đúng 2 byte trong một khoảng CS mức thấp, mode 0, byte cao trước, 100 kHz.
Hợp đồng đầy đủ cho bên Bluepill: `external/airwrite-ai-spi/docs/engine-4-spi.md`.

`spi.keepalive` (hoặc `--keepalive`) quyết định khung STOP/heartbeat:

| Giá trị | Hành vi |
|---|---|
| `person` (mặc định) | Heartbeat khi người điều khiển còn trong khung và còn quyền; người đó rời đi hoặc mất quyền thì STOP. |
| `hand` | Như repo airwrite gốc: mất bàn tay phải khoảng 0,4 giây là STOP. |
| `off` | Chỉ phát mã của bốn chữ ra dây, không STOP, không heartbeat. Dùng khi thầy chỉ chấm đúng chuỗi byte. |

### Bật SPI thật trên Jetson

Mặc định mọi lệnh chỉ là mô phỏng. Để phát ra chân SPI cần đủ bốn điều kiện, giữ nguyên các khoá an toàn của airwrite:

1. Trong `config/spi_protocol.json`: điền mã thầy giao, đúng `bus`/`device`, rồi đặt
   `mapping_confirmed`, `control_codes_confirmed` và `spi.hardware_confirmed` thành `true`.
2. Trong `external/airwrite-ai-spi/models/experiments/personalized_v5/calibration.json`:
   đặt `deployment_confirmed` thành `true` sau khi đã thử model bằng camera thật.
3. Chạy với xác thực khuôn mặt: `--face passive` hoặc `--face challenge`.
4. Thêm `--spi` và cài `spidev`: `./run.sh --face passive --spi`.

Trước khi nối Bluepill, nối tắt MOSI với MISO và chạy `python tools/spi_selftest.py` để chắc chân SPI đã bật.
Thứ tự nên làm: bật SPI bằng `sudo /opt/nvidia/jetson-io/jetson-io.py` → vòng lặp MOSI–MISO →
đo bằng logic analyzer khi chưa nối động cơ → nối Bluepill (chung GND, mức 3,3 V) → cuối cùng mới nối động cơ.

Chân thường gặp, **phải đối chiếu lại với đúng board và JetPack của nhóm**:
Jetson Nano header 40 chân, SPI1 (`/dev/spidev0.0`): 19 MOSI, 21 MISO, 23 SCK, 24 CS0.
Bluepill SPI1: PA7 MOSI, PA6 MISO, PA5 SCK, PA4 NSS.

### IP camera

Đặt URL RTSP vào biến môi trường rồi chạy, URL không bị ghi vào file cấu hình hay log:

```bash
export BTL_RTSP_URI='rtsp://...'
./run.sh --face passive --host 0.0.0.0
```

`--host 0.0.0.0` cho phép xem trang từ laptop trong cùng mạng. Mặc định chỉ máy đang chạy xem được.
Cũng có thể thử lại bằng video quay sẵn: `--source duong_dan_video.mp4`.

## Cấu trúc code

| File | Việc |
|---|---|
| `tonghop/person.py` | **Tầng 1**: MediaPipe Pose, bounding box từ keypoint, theo dõi mã người |
| `tonghop/linking.py` | Gắn mặt với khung người, chọn bàn tay phải đúng chủ, ổn định vùng cắt bàn tay |
| `tonghop/face_gate.py` | Lớp bọc pipeline khuôn mặt của BTL-AI, trả nhãn và quyền theo từng mặt |
| `tonghop/controller.py` | Phiên điều khiển gắn với khung người, thu hồi khi có bằng chứng xấu |
| `tonghop/engine.py` | **Tầng 2** và phần nối: bàn tay → nét vẽ → nhận dạng → SpiEngine, dùng lại module của airwrite |
| `tonghop/provider.py` | `TeamProvider` theo đúng hợp đồng `TargetContext` của airwrite (dùng được với `airwrite.run`) |
| `tonghop/server.py`, `tonghop/web/` | Máy chủ web local và giao diện |
| `tonghop/overlay.py`, `tonghop/camera.py` | Vẽ khung lên hình, đọc camera |
| `config/system.json` | Mọi tham số của phần ghép |
| `tools/` | Tải model, kiểm tra cài đặt, tự kiểm tra chân SPI |
| `firmware/bluepill/` | Bộ giải mã lệnh SPI bằng C cho Bluepill (đã test trên máy tính) và ví dụ nối vào dự án STM32 |
| `PHAN_CUNG.md` | Các bước tích hợp Jetson → SPI → Bluepill |

## Kiểm thử

```
.venv\Scripts\python.exe -m pytest -q
```

50 test chạy toàn luồng với bộ nhận diện giả lập: thành viên viết chữ và ra đúng `29 33`; tay người ngoài không vẽ được
khi thành viên đứng yên; người ngoài đứng một mình không có quyền; rời khung hình thì huỷ nét và STOP;
SPOOF giữa chừng thì bỏ nét; ba kiểu keepalive; khung hình cũ không được cấp quyền.

Đã kiểm chứng trong lúc ghép:

- Pipeline khuôn mặt thật của BTL-AI chạy qua lớp bọc trên video kiểm tra có sẵn trong repo và cho nhãn TRUE đúng thành viên.
- Model chữ thật của airwrite nhận nét S giả lập là S; nét thẳng bị từ chối.
- 208 test gốc của airwrite vẫn qua trong cùng môi trường.

Chưa kiểm chứng, cần bạn chạy bằng camera thật:

- Suy luận thật của MediaPipe Pose và Hand (máy dựng code không tải được model từ máy chủ của Google).
  Các ngưỡng `hand.owner_wrist_radius`, `person.min_visibility` có thể cần chỉnh theo camera.
- Nếu trang báo "model gán nhãn tay bên kia" liên tục, đổi `hand.expected_side` thành `Left`.
- Tốc độ trên Jetson. Nếu thấy "Xử lý chậm hơn giới hạn tuổi frame", đặt `person.always_detect` thành `false`
  và giảm `person.max_people`. Mỗi frame phải xử lý xong trong 500 ms.
- Tín hiệu trên chân SPI và phía Bluepill.

## Yêu cầu môi trường

- Python ≥ 3.11 (do BTL-AI), `mediapipe` ≥ 1.4, `opencv-contrib-python` 4.13.
- Jetson: MediaPipe 1.4 bản aarch64 cần glibc ≥ 2.28 (Ubuntu 20.04 trở lên). PyTorch cài theo bản NVIDIA cấp cho JetPack đang dùng.
- Mã BTL-AI và checkpoint công khai đã được quản lý trực tiếp trong `external/BTL-AI`;
gallery, ảnh/video và log cá nhân giữ riêng. [Phiên bản nguồn và cách cập nhật](CAP_NHAT_AI.md).
