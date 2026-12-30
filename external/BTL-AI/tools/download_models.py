"""Fetch pinned public face models. Never downloads private face data."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "models/public_models"


def main(manifest_name: str = "manifest.json") -> int:
    manifest = json.loads((DIRECTORY / manifest_name).read_text())
    target = DIRECTORY / manifest["filename"]
    if target.exists():
        content = target.read_bytes()
        if len(content) != manifest["size_bytes"] or hashlib.sha256(content).hexdigest() != manifest["sha256"]:
            raise RuntimeError(f"Model sai checksum: {target}; chuyển file này sang nơi khác trước khi tải lại")
        print(f"Model đã có, SHA256 đúng: {target.name}")
        return 0
    with urllib.request.urlopen(manifest["url"], timeout=30) as response:
        content = response.read(manifest["size_bytes"] + 1)
    if len(content) != manifest["size_bytes"] or hashlib.sha256(content).hexdigest() != manifest["sha256"]:
        raise RuntimeError("Model tải về sai kích thước/SHA256; không sử dụng")
    # Fetch the pinned license before publishing the model.
    with urllib.request.urlopen(manifest["license_url"], timeout=30) as response:
        license_data = response.read(65536)
    if manifest.get("license_sha256") and hashlib.sha256(license_data).hexdigest() != manifest["license_sha256"]:
        raise RuntimeError("License model sai SHA256; không sử dụng")
    license_text = license_data.decode("utf-8")
    if manifest.get("license") == "Apache-2.0":
        valid_license = "Apache License" in license_text and "Version 2.0" in license_text
    else:
        valid_license = "MIT License" in license_text and "Shiqi Yu" in license_text
    if not valid_license:
        raise RuntimeError("License model không đúng bản đã kiểm tra")
    (DIRECTORY / manifest.get("license_filename", "LICENSE.YuNet")).write_text(license_text, encoding="utf-8")
    temporary = target.with_suffix(".onnx.part")
    try:
        temporary.write_bytes(content)
        temporary.replace(target)
    finally:
        temporary.unlink(missing_ok=True)
    print(f"Đã tải và xác minh: {target.name} ({len(content)} bytes)")
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--recognition", action="store_true", help="Tải SFace dùng cho bước 2")
    selection.add_argument("--pad", action="store_true", help="Tải MiniFASNetV2 dùng cho bước 3")
    args = parser.parse_args()
    try:
        raise SystemExit(main("pad_manifest.json" if args.pad else ("sface_manifest.json" if args.recognition else "manifest.json")))
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"Lỗi tải model: {exc}", file=sys.stderr)
        raise SystemExit(1)
