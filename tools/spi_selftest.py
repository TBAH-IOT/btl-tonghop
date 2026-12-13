from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Kiểm tra chân SPI của Jetson trước khi nối Bluepill")
    parser.add_argument("--protocol", default=str(ROOT / "config/spi_protocol.json"))
    parser.add_argument("--send-codes", action="store_true",
                        help="Gửi cả bốn mã lệnh thật. Chỉ dùng khi CHƯA nối động cơ.")
    parser.add_argument("--repeat", type=int, default=3)
    args = parser.parse_args()
    config = json.loads(Path(args.protocol).read_text(encoding="utf-8"))
    try:
        import spidev
    except ImportError:
        print("Chưa có spidev. Trên Jetson: pip install spidev", file=sys.stderr)
        return 2
    spi = spidev.SpiDev()
    settings = config["spi"]
    try:
        spi.open(settings["bus"], settings["device"])
    except OSError as error:
        print(f"Không mở được /dev/spidev{settings['bus']}.{settings['device']}: {error}", file=sys.stderr)
        print("Bật SPI bằng: sudo /opt/nvidia/jetson-io/jetson-io.py rồi khởi động lại.", file=sys.stderr)
        return 2
    spi.mode, spi.max_speed_hz, spi.bits_per_word = settings["mode"], settings["hz"], 8
    patterns = [("mẫu thử", [0x55, 0xAA]), ("mẫu thử", [0x0F, 0xF0])]
    if args.send_codes:
        patterns += [(f"chữ {letter}", list(bytes.fromhex(row["hex"]))) for letter, row in config["commands"].items()]
    echoed = 0
    total = 0
    try:
        for _ in range(max(1, args.repeat)):
            for name, packet in patterns:
                received = spi.xfer2(list(packet))
                total += 1
                echoed += received == packet
                print(f"TX {bytes(packet).hex(' ').upper()}  RX {bytes(received).hex(' ').upper()}  ({name})")
                time.sleep(max(0.002, settings["gap_ms"] / 1000))
    finally:
        spi.close()
    print(f"Khớp vòng lặp MOSI→MISO: {echoed}/{total}.")
    print("Nếu đã nối tắt chân MOSI với MISO mà không khớp đủ, kiểm tra lại pinmux và dây.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
