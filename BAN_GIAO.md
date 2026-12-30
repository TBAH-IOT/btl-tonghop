# Bàn giao: bản AI tối ưu cho Jetson

Ngày 24/12/2026. Dùng cho dự án btl-tonghop (điều khiển động cơ bằng chữ viết trên không).

Gói này đã được tích hợp vào repo `btl-tonghop`, không sửa code trong `tonghop/` và hai repo `external/`.
Các số đo trong mục 4–5 là kết quả của bản bàn giao ngày 24/12/2026, chưa phải số đo trên Jetson.

Trong bản GitHub, ba file model được đặt tại `models/jetson/personalized_v5/` để Git quản lý.
Launcher vẫn ưu tiên bản xuất `.onnx`/`_personal.npz` đặt cạnh checkpoint nếu có;
nếu không có đủ cặp file thì dùng model đi kèm repo. Mã kiểm tra checkpoint và calibration vẫn được đối chiếu.

Đã bổ sung xử lý đóng camera khi hết video/lỗi, chờ tiến trình GStreamer kết thúc,
và chỉ đóng model mặt/Pose sau khi lượt suy luận đang chạy hoàn tất.
`--help` và `--source` không cần có file `~/test_cam.py`.

## 1. Cài đặt

**Bản GitHub hiện tại, Python ≥ 3.11:** cài môi trường và hai repo theo `README.md`/`setup.sh`, rồi:

```bash
git pull --ff-only
.venv/bin/python -m pip install 'onnxruntime>=1.16.3,<2'
.venv/bin/python kiem_tra.py
```

`requirements-jetson.txt` là danh sách thư viện runtime cho môi trường này khi không cần PyTorch.
PyTorch chỉ cần khi dùng `BTL_TORCH=1`, fallback do thiếu ONNX, hoặc xuất/train model.

**Môi trường Python 3.8 đã điều chỉnh sẵn trên Jetson:** wheel đi kèm chỉ hỗ trợ Linux aarch64/CPython 3.8.
Không chạy `setup.sh` hoặc `requirements-jetson.txt` của repo Python ≥ 3.11 để cài mới môi trường Python 3.8.
Nếu vẫn đang dùng file ZIP bàn giao trên môi trường cũ, có thể giải nén/chép như sau:

```
cd ~/Downloads
unzip btl-jetson-toi-uu.zip
cp -r btl-jetson-toi-uu/. ~/Downloads/btl-tonghop-py38/
cd ~/Downloads/btl-tonghop-py38
.venv38/bin/pip install --no-deps wheels/onnxruntime-1.16.3-cp38-cp38-manylinux_2_17_aarch64.manylinux2014_aarch64.whl
.venv38/bin/python kiem_tra.py
```

Dòng cuối phải là `DAT`. Wheel onnxruntime dành cho Python 3.8, 64 bit đã có sẵn nên bước cài wheel không cần mạng.
Khi đã cập nhật từ GitHub thì không cần chép lại ZIP.
Có thể thêm `--chi-chu` vào `kiem_tra.py` để chỉ kiểm tra 36 nét chuẩn mà chưa chạy Pose/Tay.

## 2. Chạy

```
sudo nvpmodel -m 0
sudo jetson_clocks
.venv38/bin/python chay_jetson.py --face off --host 0.0.0.0
```

Dùng `.venv/bin/python` nếu chạy môi trường Python ≥ 3.11.
Launcher đọc chuỗi GStreamer từ `BTL_GST`, `BTL_GST_FILE` hoặc `~/test_cam.py` khi có.
Nếu không có chuỗi này, nó dùng nguồn camera từ cấu hình/biến môi trường của chương trình gốc.
Có thể chỉ định trực tiếp `--source 0`, `--source video.mp4` hoặc `--source '... ! appsink'`.

Mở web trên laptop: `http://<IP Jetson>:8770/`. Chạy ổn thì đổi `--face off` thành `--face passive`.

Hai dòng cần thấy khi khởi động:

```
[chu] dung ONNX Runtime, khong nap PyTorch
[toi-uu] mat + Pose chay luong rieng | chi theo mot tay khi dang viet
```

Nếu dòng `[toi-uu]` thiếu phần "chi theo mot tay khi dang viet" thì bản code trên máy chưa có phần khoá bàn tay (`HandLock`). Vẫn chạy được nhưng chậm hơn.

Dòng `[do]` in 5 giây một lần: tốc độ AI, thời gian mỗi khung, thời gian luồng nền, FPS camera, CPU, RAM.

## 3. Đã tối ưu gì

| Phần | Trước | Sau |
|---|---|---|
| Model chữ | PyTorch | ONNX Runtime, cùng trọng số |
| Mặt và Pose | Chạy lần lượt trong mỗi khung, hình phải chờ | Chạy ở luồng riêng, hai việc song song, hình không phải chờ |
| Bàn tay khi đang viết | Quét tìm tối đa 4 bàn tay ở mọi khung | Chỉ bám bàn tay đang viết. Mất dấu thì quét lại đầy đủ |
| Camera | OpenCV | gst-launch, giải mã bằng phần cứng NVIDIA |

Model chữ không phải chỗ gây lag: mỗi chữ chỉ chạy một lần. Phần nặng là mặt, Pose và bàn tay vì chạy ở mọi khung.

## 4. Kết quả đo

Đo trên máy tính 2 nhân, CHƯA đo trên Jetson. "Máy chậm 4 lần" là giả lập bằng cách chỉ cho chương trình chạy 25% thời gian.

Toàn hệ thống, 19 video viết chữ dựng từ nét bút thật, 15 fps, tắt xác thực mặt:

| | Bản cũ | Bản mới |
|---|---|---|
| Thời gian mỗi khung | 77 ms | 25 ms |
| Độ lệch nét so với quỹ đạo đúng | 2,02% | 1,75% |
| Chữ nhận đúng | 10/19 | 10/19 |
| Máy chậm 4 lần: thời gian mỗi khung | 364 ms | 69 ms |
| Máy chậm 4 lần: số khung xử lý kịp | 16/86 | 78/86 |
| Máy chậm 4 lần: chữ nhận đúng | 0/19 | 10/19 |
| Máy chậm 4 lần: chữ nhận sai | 0/19 | 1/19 |

Ca nhận sai là một chữ T viết liền một nét bị đứt đoạn khi máy chậm, đọc thành S.

Các phần khác:

| Kiểm tra | Kết quả |
|---|---|
| Model chữ ONNX so với PyTorch gốc | 600/600 nét cùng quyết định |
| Có tay người thứ hai trong khung (7 video) | Cả hai bản đúng 5/7, độ lệch nét 3,33% xuống 1,62% |
| Xác thực mặt, 4 video của nhóm | Không nhầm tên lần nào, người ngoài không được cấp quyền |
| Người rời khung đến khi mất quyền điều khiển | Cả hai bản khoảng 0,4 đến 0,65 giây |
| Test tự động | 50 test cũ và 7 test mới đều qua |

Điểm kém hơn bản cũ: ở video của xuan_huan trên máy nhanh, lần cấp quyền đầu tiên mất khoảng 2,5 giây, bản cũ khoảng 0,9 giây. Trên máy chậm 3 lần thì 6,1 giây so với 6,7 giây.

## 5. Thu nhỏ model chữ

| Bản | Dung lượng | Nhận đúng S/G/R/T | Chữ lạ bị nhận nhầm | Kết luận |
|---|---|---|---|---|
| Gốc, 224 px | 6,4 MB | 281/500 | 72/2280 | Đang dùng |
| Train lại theo bản gốc, 112 px | 6,4 MB | 277/500 | 69/2280 | Có kèm, mặc định tắt |
| INT8 | 2,0 MB | 0/500 | 0/2280 | Loại |

Chấm trên nét viết của 20 người không có trong tập train (bộ Chars74K). Bản 112 px nhanh gấp đôi nhưng chỉ tiết kiệm khoảng 2 ms mỗi chữ trên máy đo, và khoảng 4% quyết định khác bản gốc. Vì vậy mặc định vẫn dùng bản gốc.

Muốn thử bản nhỏ: thêm `BTL_CHU_NHO=1` trước lệnh chạy. Bản này bị chặn khi dùng `--spi`.

Bộ dữ liệu tự thu của nhóm không có trên GitHub, nên bản nhỏ chưa được train hay chấm trên nét viết qua camera của nhóm.

## 6. Tuỳ chỉnh

Đặt trước lệnh chạy, ví dụ `BTL_NEN_MS=250 .venv38/bin/python chay_jetson.py ...`

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `BTL_TOI_UU=0` | bật | Tắt toàn bộ phần tối ưu luồng |
| `BTL_NEN=0` | bật | Tắt luồng riêng cho mặt và Pose |
| `BTL_MOT_TAY=0` | bật | Luôn quét đủ 4 bàn tay |
| `BTL_NEN_MS` | 120, có xác thực mặt thì 0 | Khoảng nghỉ giữa hai lần chạy mặt và Pose |
| `BTL_NEN_TUOI_MS` | 700 | Kết quả mặt/Pose cũ hơn mức này thì bỏ |
| `BTL_TORCH=1` | tắt | Quay lại PyTorch cho model chữ |
| `BTL_CV_LUONG` | 2 | Số luồng của OpenCV |
| `BTL_RONG`, `BTL_CAO` | 640, 360 | Cỡ hình đưa vào AI |

Nếu người điều khiển hay bị mất quyền, xem số `nen ... ms` ở dòng `[do]`. Số này trên khoảng 350 ms thì kết quả dễ bị quá hạn 700 ms. Khi đó thử giảm `person.max_people` trong file cấu hình trước.

## 7. An toàn trước khi nối động cơ

- Quyền điều khiển nay có thể dựa trên kết quả mặt/Pose cũ tối đa 700 ms. Bản cũ là 500 ms.
- Các khoá SPI cũ giữ nguyên: `mapping_confirmed`, `control_codes_confirmed`, `hardware_confirmed`, `deployment_confirmed`, và bắt buộc bật xác thực mặt.
- Mã lệnh trong repo: S = 2933, G = 1904, R = 0224, T = 3C9E, dừng = 0000.
- Model chữ gốc còn nhầm số 3 và số 5 viết tay thành S (44/55 và 15/55 mẫu). Tránh viết hai số này khi demo.

## 8. Việc còn lại

1. Chạy `kiem_tra.py` trên Jetson.
2. Chạy `--face off` rồi `--face passive`, mỗi lần 1 phút, ghi lại các dòng `[do]`.
3. Mỗi người viết 10 lần mỗi chữ S, G, R, T qua camera thật, ghi số lần đúng.
4. Đạt rồi mới bật `--spi` theo `PHAN_CUNG.md`.

## 9. Các file trong gói

| File | Việc |
|---|---|
| `chay_jetson.py` | File chạy chính |
| `toi_uu_jetson.py` | Luồng nền cho mặt/Pose và bám một tay |
| `phan_loai_onnx.py` | Nhận dạng chữ bằng ONNX |
| `kiem_tra.py`, `mau_chuan.json` | Kiểm tra sau khi cài, 36 mẫu có đáp án từ bản PyTorch |
| `xuat_onnx.py` | Xuất lại ONNX nếu đổi `classifier.pt` (cần PyTorch) |
| `models/jetson/personalized_v5/` | Ba file model được Git quản lý (ZIP gốc đặt chúng trong `external/.../personalized_v5/`) |
| `requirements-jetson.txt` | Thư viện runtime không cần PyTorch, cho Python ≥ 3.11 |
| `tests/test_toi_uu.py` | Test phần tối ưu |
| `wheels/` | onnxruntime cho Jetson |

## 10. Kiểm tra khi tích hợp lên GitHub

Kiểm tra trên Windows AMD64, Python 3.13.17, OpenCV 4.13.0, ONNX Runtime 1.32.0, MediaPipe 1.5.0:

- Bộ test dự án và phần Jetson: 76 test qua, gồm các chốt chặn model/SPI, kết quả nền quá hạn, đóng model khi đang suy luận và kết thúc camera.
- `kiem_tra.py`: 36/36 nét trùng nhãn và quyết định của bản PyTorch tham chiếu, chênh lệch điểm lớn nhất khoảng 0,00001; không nạp PyTorch. Pose/Tay thật chạy được, kết thúc `DAT`.
- Khởi tạo engine với model thật ở cả `face off` và `face passive`, xử lý 15 khung trống mỗi chế độ: không cấp quyền khi không có người, SPI mô phỏng, không nạp PyTorch, đóng luồng nền thành công.
- `chay_jetson.py --face off --spi` bị chặn như trước.

Thư viện airwrite được đối chiếu ở commit `22179e5833ffbf99500df5100f9427061e83196b`.
Các kiểm tra này không thay thế việc đo FPS, nhận diện thành viên/nét viết thật và tín hiệu SPI trên Jetson.
