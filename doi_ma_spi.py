#!/usr/bin/env python3
"""Đổi mã SPI cũ sang mã mới (S=2933, G=1904, R=0224, T=3C9E) trong repo btl-tonghop.

Chạy từ thư mục gốc repo:   python doi_ma_spi.py
Không phụ thuộc kiểu xuống dòng (CRLF/LF) và chạy lại nhiều lần vẫn an toàn.
"""
import sys
from pathlib import Path

ROOT = Path.cwd()

CHANGES = {
    "config/spi_protocol.json": [
        ('"hex": "E034"', '"hex": "2933"'),
        ('"hex": "FA59"', '"hex": "1904"'),
        ('"hex": "14DB"', '"hex": "0224"'),
        ('"hex": "2A33"', '"hex": "3C9E"'),
    ],
    "firmware/bluepill/spi_cmd.h": [
        ("0xE034u", "0x2933u"),
        ("0xFA59u", "0x1904u"),
        ("0x14DBu", "0x0224u"),
        ("0x2A33u", "0x3C9Eu"),
    ],
    "firmware/bluepill/test_spi_cmd.c": [
        ("fwd[] = {0xE0, 0x34}", "fwd[] = {0x29, 0x33}"),
        ("rev[] = {0xFA, 0x59}", "rev[] = {0x19, 0x04}"),
        ("up[] = {0x14, 0xDB}", "up[] = {0x02, 0x24}"),
        ("down[] = {0x2A, 0x33}", "down[] = {0x3C, 0x9E}"),
        ("swapped[] = {0x34, 0xE0}", "swapped[] = {0x33, 0x29}"),
        ("one[] = {0xE0}", "one[] = {0x29}"),
        ("three[] = {0xE0, 0x34, 0x00}", "three[] = {0x29, 0x33, 0x00}"),
        ("spi_cmd_on_byte(&s, 0xE0)", "spi_cmd_on_byte(&s, 0x29)"),
    ],
    "tests/test_engine.py": [
        ('"E0 34"', '"29 33"'),
        ('"E034"', '"2933"'),
    ],
    "PHAN_CUNG.md": [
        ("| E034 | `0xE0` | `0x34` |", "| 2933 | `0x29` | `0x33` |"),
        ("| FA59 | `0xFA` | `0x59` |", "| 1904 | `0x19` | `0x04` |"),
        ("| 14DB | `0x14` | `0xDB` |", "| 0224 | `0x02` | `0x24` |"),
        ("| 2A33 | `0x2A` | `0x33` |", "| 3C9E | `0x3C` | `0x9E` |"),
    ],
    "README.md": [
        ("`0xE0 0x34`", "`0x29 0x33`"),
        ("`0xFA 0x59`", "`0x19 0x04`"),
        ("`0x14 0xDB`", "`0x02 0x24`"),
        ("`0x2A 0x33`", "`0x3C 0x9E`"),
        ("ra đúng `E0 34`", "ra đúng `29 33`"),
    ],
}

problems = 0
for name, pairs in CHANGES.items():
    path = ROOT / name
    if not path.is_file():
        print(f"[THIẾU FILE] {name} (hãy chạy script ở thư mục gốc repo)")
        problems += 1
        continue
    data = path.read_bytes()          # đọc nhị phân để giữ nguyên CRLF/LF
    done = skipped = 0
    for old, new in pairs:
        o, n = old.encode("utf-8"), new.encode("utf-8")
        if o in data:
            data = data.replace(o, n)
            done += 1
        elif n in data:
            skipped += 1              # đã được sửa từ trước
        else:
            print(f"[KHÔNG TÌM THẤY] {name}: {old}")
            problems += 1
    path.write_bytes(data)
    print(f"{name}: sửa {done}, đã có sẵn {skipped}")

print()
if problems:
    print(f"CÓ {problems} VẤN ĐỀ - file trên máy bạn khác bản gốc, hãy gửi lại nội dung file đó.")
    sys.exit(1)
print("Xong. Kiểm tra lại bằng:  git diff --stat")
