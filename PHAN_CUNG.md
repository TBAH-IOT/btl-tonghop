# Tích hợp xuống phần cứng: Jetson → SPI → Bluepill

File này là danh sách việc cần làm theo thứ tự. Phần mềm AI đã dừng ở mức "đẩy đúng 2 byte ra SPI";
mọi thứ dưới đây **chưa được đo trên phần cứng thật**.

## 1. Thứ đã có sẵn trong gói

| Thành phần | Vị trí | Trạng thái |
|---|---|---|
| Luồng AI đầy đủ + web | `tonghop/` | Test phần mềm qua; cần thử camera thật |
| Bộ phát SPI (spidev, 2 byte/lệnh, chống gửi lặp, STOP, heartbeat) | `external/airwrite-ai-spi/airwrite/spi_engine.py`, `protocol.py` | Của airwrite, chạy mô phỏng |
| Bảng mã | `config/spi_protocol.json` | Mã ví dụ, chờ mã thầy giao |
| Tự kiểm tra chân SPI trên Jetson | `tools/spi_selftest.py` | Chưa chạy trên Jetson |
| Bộ giải mã lệnh cho Bluepill (C thuần, không phụ thuộc HAL) | `firmware/bluepill/spi_cmd.c`, `spi_cmd.h` | Test trên máy tính qua (`test_spi_cmd.c`) |
| Ví dụ nối bộ giải mã vào dự án STM32CubeIDE | `firmware/bluepill/stm32_glue_example.c` | Chưa biên dịch cho STM32, chưa nạp thử |

## 2. Giao thức trên dây

- Jetson là Master, Bluepill là Slave. Mode 0 (CPOL=0, CPHA=0), 8 bit, MSB trước, 100 kHz.
- Một lệnh = đúng **2 byte** trong một lần CS xuống thấp, byte cao trước: `word = (rx[0] << 8) | rx[1]`.
- Nghỉ tối thiểu 2 ms giữa hai lệnh. Không có ACK, CRC hay số thứ tự; Jetson không tự gửi lại.

| Ý nghĩa | Mã | Byte 1 | Byte 2 |
|---|---|---|---|
| S — quay thuận | 2933 | `0x29` | `0x33` |
| G — quay ngược | 1904 | `0x19` | `0x04` |
| R — tăng tốc | 0224 | `0x02` | `0x24` |
| T — giảm tốc | 3C9E | `0x3C` | `0x9E` |
| STOP | 0000 | `0x00` | `0x00` |
| Heartbeat (mỗi 100 ms khi còn quyền) | A55A | `0xA5` | `0x5A` |

Khi thầy giao mã chính thức: sửa `config/spi_protocol.json` **và** các `#define SPI_CMD_*` trong `spi_cmd.h` cho khớp nhau.

## 3. Nối dây

| Tín hiệu | Jetson Nano header 40 chân (SPI1, `/dev/spidev0.0`) | Bluepill (SPI1) |
|---|---|---|
| MOSI | chân 19 | PA7 |
| MISO | chân 21 | PA6 (không bắt buộc) |
| SCK | chân 23 | PA5 |
| CS0 / NSS | chân 24 | PA4, đồng thời nối sang PB0 |
| GND | chân 6 hoặc 25 | GND |

Hai bên đều 3,3 V. **Bắt buộc nối chung GND.** Số chân Jetson ở trên là của Jetson Nano; board khác phải tra lại pinout và JetPack tương ứng.
PB0 chỉ dùng để bắt cạnh lên/xuống của CS bằng ngắt ngoài, nhờ đó bộ giải mã loại được gói thiếu hoặc thừa byte.

## 4. Phía Jetson

1. Chép cả thư mục `btl-tonghop` sang Jetson. Cần Python ≥ 3.11 và Ubuntu 20.04 trở lên (MediaPipe 1.4 cần glibc ≥ 2.28).
2. `./setup.sh`. PyTorch bản CPU là đủ vì model chữ chỉ chạy một lần mỗi chữ.
3. Bật SPI: `sudo /opt/nvidia/jetson-io/jetson-io.py` → Configure 40-pin header → bật SPI1 → lưu và khởi động lại. Kiểm tra có `/dev/spidev0.0`.
4. `pip install spidev`, cho user quyền đọc ghi `/dev/spidev0.0` (nhóm `gpio` hoặc udev rule).
5. Nối tắt chân 19 với 21, chạy `python tools/spi_selftest.py`. Phải thấy RX trùng TX ở mọi dòng.
6. Chạy thử không phát SPI: `export BTL_RTSP_URI='rtsp://...'` rồi `./run.sh --face passive --host 0.0.0.0`,
   mở `http://<ip-jetson>:8770/` từ laptop. Xem FPS và dòng "ms/frame": phải dưới 500 ms, nên dưới 200 ms.
7. Đo SCK/MOSI/CS bằng logic analyzer khi chưa nối động cơ, rồi mới sang bước 6 bên dưới.

## 5. Phía Bluepill

Tạo dự án STM32CubeIDE cho STM32F103C8:

- SPI1: Mode **Full-Duplex Slave**, Hardware NSS Signal **Input**, 8 bit, MSB first, CPOL Low, CPHA 1 Edge. Bật ngắt SPI1 global.
- PB0: `GPIO_EXTI0`, External Interrupt Mode with **Rising/Falling** edge, bật ngắt EXTI0. Đặt ưu tiên ngắt SPI1 cao hơn EXTI0.
- Thêm `spi_cmd.c`, `spi_cmd.h`, và phần trong `stm32_glue_example.c` vào dự án.
  Xoá hàm `SPI1_IRQHandler` do CubeMX sinh trong `stm32f1xx_it.c` (ví dụ đã định nghĩa lại).
- Trong `main()`: gọi `spi_link_start()` sau khi khởi tạo ngoại vi, gọi `spi_link_task()` trong vòng `while(1)`.
- Viết năm hàm `motor_forward/reverse/speed_up/speed_down/stop` cho mạch công suất của nhóm.

Hành vi của bộ giải mã:

- Chỉ nhận gói đúng 2 byte và thuộc 6 mã trong bảng. Gói thiếu, thừa byte hoặc mã lạ bị bỏ, không gia hạn thời gian sống.
- STOP dừng ngay trong ngắt. Heartbeat chỉ gia hạn, không tự khởi động lại động cơ sau STOP.
- Đang chạy mà 500 ms không có gói hợp lệ → tự dừng (`SPI_EVT_TIMEOUT_STOP`).

## 6. Chọn kiểu giữ nhịp cho khớp hai bên

| `spi.keepalive` phía Jetson | Trên dây có gì | `SPI_CMD_USE_WATCHDOG` phía Bluepill |
|---|---|---|
| `person` (mặc định) hoặc `hand` | Mã chữ + STOP + heartbeat 100 ms | `1` |
| `off` | Chỉ mã của bốn chữ | **`0`**, nếu không động cơ sẽ tự dừng sau 500 ms |

Nếu thầy chỉ chấm "đúng chuỗi byte ra chân SPI", dùng `off` + `0`. Nếu muốn an toàn khi mất camera/mất người, dùng `person` + `1`.

## 7. Bật SPI thật

Giữ nguyên bốn khoá của airwrite, bật lần lượt sau khi các bước trên đã đạt:

1. `config/spi_protocol.json`: mã chính thức, `bus`/`device` đúng, rồi `mapping_confirmed`, `control_codes_confirmed`, `spi.hardware_confirmed` → `true`.
2. `external/airwrite-ai-spi/models/experiments/personalized_v5/calibration.json`: `deployment_confirmed` → `true` sau khi đã thử model với camera thật.
3. Chạy có xác thực khuôn mặt và cờ `--spi`: `./run.sh --face passive --spi --host 0.0.0.0`.

Thứ tự nghiệm thu nên theo: vòng lặp MOSI–MISO → logic analyzer → Bluepill in mã nhận được qua UART → nối driver nhưng tháo tải → nối động cơ.

## 8. Chạy tự động khi Jetson khởi động (tuỳ chọn)

Tạo `/etc/systemd/system/btl-tonghop.service`:

```
[Unit]
Description=BTL tong hop
After=network-online.target

[Service]
User=<ten-user>
WorkingDirectory=/home/<ten-user>/btl-tonghop
Environment=BTL_RTSP_URI=rtsp://...
ExecStart=/home/<ten-user>/btl-tonghop/run.sh --face passive --host 0.0.0.0
Restart=on-failure

[Install]
WantedBy=multi-user.target
```

Rồi `sudo systemctl enable --now btl-tonghop`. Thêm `--spi` vào `ExecStart` chỉ sau khi xong mục 7.
