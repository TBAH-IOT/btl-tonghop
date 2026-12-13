# Tích hợp xuống phần cứng: Jetson → SPI → Bluepill

File này là danh sách việc cần làm theo thứ tự. Phần mềm AI đã dừng ở mức "đẩy đúng 2 byte ra SPI";
mọi thứ dưới đây **chưa được đo trên phần cứng thật**.

## 1. Thứ đã có sẵn trong gói

| Thành phần | Vị trí | Trạng thái |
|---|---|---|
| Luồng AI đầy đủ + web | `tonghop/` | Test phần mềm qua; cần thử camera thật |
| Bộ phát SPI (spidev, 2 byte/lệnh, chống gửi lặp, STOP, heartbeat) | `external/airwrite-ai-spi/airwrite/spi_engine.py`, `protocol.py` | Của airwrite, chạy mô phỏng |
| Bảng mã | `config/spi_protocol.json` | Bốn mã chữ đã cập nhật theo chỉ định; các cờ xác nhận vẫn `false` |
| Tự kiểm tra chân SPI trên Jetson | `tools/spi_selftest.py` | Chưa chạy trên Jetson |
| **Firmware Bluepill đang dùng** (assembly, đọc SPI2 bằng polling, PWM TIM3) | `firmware/stm32_motor/Core/Src/motor_control.s` | Biên dịch được; logic ghép byte đã chạy qua mô phỏng; cần thử trên mạch thật |
| Bộ giải mã C tham khảo (có STOP, heartbeat, watchdog 500 ms) | `firmware/bluepill/spi_cmd.c`, `spi_cmd.h` | Chỉ để tham khảo, **không nằm trong firmware hiện tại**. Test trên máy tính qua (`test_spi_cmd.c`) |
| Ví dụ nối bộ giải mã C vào STM32CubeIDE | `firmware/bluepill/stm32_glue_example.c` | Tham khảo, chưa biên dịch cho STM32 |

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

Khi mã thay đổi: sửa `config/spi_protocol.json` **và** các dòng `.equ CMD_*` trong `motor_control.s` cho khớp nhau
(nếu dùng bản C tham khảo thì sửa thêm các `#define SPI_CMD_*` trong `spi_cmd.h`).

Firmware hiện tại chỉ nhận bốn mã chữ. Gói STOP (`00 00`) và heartbeat (`A5 5A`) vẫn được đọc nhưng **bị bỏ qua** (xem mục 5 và 6).

## 3. Nối dây

Firmware hiện tại dùng **SPI2** của Bluepill (không phải SPI1):

| Tín hiệu | Jetson Nano header 40 chân (SPI1, `/dev/spidev0.0`) | Bluepill (SPI2) |
|---|---|---|
| MOSI | chân 19 | PB15 |
| MISO | chân 21 | PB14 (Bluepill điều khiển, Jetson không bắt buộc đọc) |
| SCK | chân 23 | PB13 |
| CS0 / NSS | chân 24 | PB12 |
| GND | chân 6 hoặc 25 | GND |

Hai bên đều 3,3 V. **Bắt buộc nối chung GND.** Số chân Jetson ở trên là của Jetson Nano; board khác phải tra lại pinout và JetPack tương ứng.
Không cần chân PB0 hay ngắt ngoài: firmware đọc mức NSS (PB12) bằng polling để đồng bộ lại cặp byte.
Bluepill luôn điều khiển PB14 (MISO) ở chế độ push-pull, nên hãy làm bước vòng lặp MOSI–MISO trên Jetson (mục 4, bước 5) **trước khi** nối dây sang Bluepill.

Các chân khác của firmware:

| Chân | Chức năng |
|---|---|
| PA0 | Hướng quay thuận (mức cao khi nhận lệnh S) |
| PA1 | Hướng quay ngược (mức cao khi nhận lệnh G) |
| PA6 | PWM 1 kHz từ TIM3_CH1, độ rộng xung điều chỉnh bằng lệnh R/T |
| PB4 | Nút nhấn bật/tắt động cơ (mức thấp khi nhấn, có điện trở kéo lên) |

## 4. Phía Jetson

1. Chép cả thư mục `btl-tonghop` sang Jetson. Cần Python ≥ 3.11 và Ubuntu 20.04 trở lên (MediaPipe 1.4 cần glibc ≥ 2.28).
2. `./setup.sh`. PyTorch bản CPU là đủ vì model chữ chỉ chạy một lần mỗi chữ.
3. Bật SPI: `sudo /opt/nvidia/jetson-io/jetson-io.py` → Configure 40-pin header → bật SPI1 → lưu và khởi động lại. Kiểm tra có `/dev/spidev0.0`.
4. `pip install spidev`, cho user quyền đọc ghi `/dev/spidev0.0` (nhóm `gpio` hoặc udev rule).
5. Nối tắt chân 19 với 21, chạy `python tools/spi_selftest.py`. Phải thấy RX trùng TX ở mọi dòng.
6. Chạy thử không phát SPI: `export BTL_RTSP_URI='rtsp://...'` rồi `./run.sh --face passive --host 0.0.0.0`,
   mở `http://<ip-jetson>:8770/` từ laptop. Xem FPS và dòng "ms/frame": phải dưới 500 ms, nên dưới 200 ms.
7. Đo SCK/MOSI/CS bằng logic analyzer khi chưa nối động cơ, rồi mới sang mục 7 bên dưới.

## 5. Phía Bluepill

Project STM32CubeIDE nằm ở `firmware/stm32_motor/` (chip STM32F103C8T6, xung nhịp HSI 8 MHz, không dùng PLL).
Phần điều khiển viết bằng assembly trong `Core/Src/motor_control.s`; `main.c` chỉ gọi `Motor_Asm_Init()` rồi `Motor_Asm_Loop()` (vòng lặp không thoát).
SPI2 và TIM3 được cấu hình trực tiếp bằng thanh ghi trong file assembly, không qua CubeMX.

- SPI2: Slave, 8 bit, MSB trước, Mode 0, NSS phần cứng (PB12). Đọc bằng polling cờ RXNE, không dùng ngắt.
- Ghép byte: byte 1 rồi byte 2, so với bốn cặp `.equ CMD_*`. Khi **NSS lên cao mà không còn byte chờ đọc**, byte 1 dang dở bị bỏ để khung sau bắt đầu lại từ byte 1 (tự đồng bộ).
- Tốc độ: giá trị PWM từ 0 đến 1000, khởi đầu 500, mỗi lệnh R/T thay đổi 100.

Hành vi cần biết:

- Lệnh S/G chỉ đổi chiều quay (PA0/PA1). **Chúng không tự bật động cơ**: động cơ chạy hay không do nút PB4 (bấm một lần đảo bật/tắt).
- STOP (`00 00`) và heartbeat (`A5 5A`) bị bỏ qua; không có watchdog. Động cơ chỉ dừng bằng nút PB4 hoặc lệnh T giảm tốc về 0.
- Gói thừa byte mà hai byte đầu trùng một lệnh hợp lệ vẫn bị thực thi (byte thừa sau đó bị bỏ).
- Khi đang xử lý nút PB4 (chống dội khoảng 80 ms), byte SPI đến có thể bị mất; firmware tự đồng bộ lại ở khung sau.
- PB4 mặc định là chân JTAG (NJTRST) sau reset. Nếu nút không đọc đúng thì cần giải phóng chân JTAG (bật AFIO, đặt `SWJ_CFG`).

Các file trong `firmware/bluepill/` (`spi_cmd.*`, `stm32_glue_example.c`) là bộ giải mã C tham khảo, có sẵn STOP, heartbeat và watchdog 500 ms.
Muốn dùng thì thêm vào project và bỏ `Motor_Asm_Loop()`; đừng dùng cả hai cùng lúc vì chúng cùng đọc SPI.

## 6. Chọn kiểu giữ nhịp cho khớp hai bên

| `spi.keepalive` phía Jetson | Trên dây có gì | Với firmware `motor_control.s` hiện tại |
|---|---|---|
| `off` | Chỉ mã của bốn chữ | Khớp hoàn toàn. Jetson không gửi STOP nên không có gì bị bỏ qua |
| `person` (mặc định) hoặc `hand` | Mã chữ + STOP + heartbeat 100 ms | Không gây lỗi, nhưng STOP bị bỏ qua nên người rời khung hình hay dấu V **không dừng được động cơ** |

Nếu thầy chỉ chấm "đúng chuỗi byte ra chân SPI", dùng `off`.
Nếu muốn dừng khi mất camera/mất người, firmware phải được bổ sung xử lý STOP và watchdog (hoặc dùng bộ giải mã C tham khảo với `SPI_CMD_USE_WATCHDOG` bằng `1`).
Với bộ giải mã C: `off` đi cùng `SPI_CMD_USE_WATCHDOG` bằng `0`, nếu không động cơ sẽ tự dừng sau 500 ms.

## 7. Bật SPI thật

Giữ nguyên bốn khoá của airwrite, bật lần lượt sau khi các bước trên đã đạt:

1. `config/spi_protocol.json`: mã chính thức, `bus`/`device` đúng, rồi `mapping_confirmed`, `control_codes_confirmed`, `spi.hardware_confirmed` → `true`.
2. `external/airwrite-ai-spi/models/experiments/personalized_v5/calibration.json`: `deployment_confirmed` → `true` sau khi đã thử model với camera thật.
3. Chạy có xác thực khuôn mặt và cờ `--spi`: `./run.sh --face passive --spi --host 0.0.0.0`.

Thứ tự nghiệm thu nên theo: vòng lặp MOSI–MISO → logic analyzer → Bluepill đổi đúng chân PA0/PA1 và PWM PA6 theo từng lệnh (xem bằng LED hoặc oscilloscope) → nối driver nhưng tháo tải → nối động cơ.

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
