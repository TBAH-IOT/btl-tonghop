"""JSONL audit records with no camera images or biometric data."""

from datetime import datetime, timezone
import json
from pathlib import Path


class EventLog:
    def __init__(self, path: Path, stage: int = 0):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._file = path.open("x", encoding="utf-8")
        self.stage = stage

    def write(self, event: str, **fields) -> None:
        record = {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "event": event, "stage": self.stage, "auth_status": "LOCKED",
            "decision": "DENY", "reason": f"STAGE_{self.stage}_NO_AUTHORIZATION",
            **fields,
        }
        self._file.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
        self._file.flush()

    def close(self) -> None:
        self._file.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def write_json(path: Path, value: dict) -> None:
    """Refuse to silently overwrite a previous experiment."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")
