from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

DEFAULTS = {
    "repos": {"face": "external/BTL-AI", "airwrite": "external/airwrite-ai-spi"},
    "camera": {"source": "0", "width": 640, "height": 480, "mirror": True, "rtsp_env": "BTL_RTSP_URI"},
    "face": {
        "mode": "passive",
        "config": "config/crowd_auth.yaml",
        "temporal_profile": "temporal_negative_latch",
        "isolate_confirmed_spoof": True,
        "gallery": None,
        "preferred_member": None,
        "reverify_ms": 2500,
        "challenge_session_ms": 60000,
    },
    "person": {
        "model": "models/pose_landmarker_lite.task",
        "max_people": 4,
        "min_detection_confidence": 0.5,
        "min_presence_confidence": 0.5,
        "min_tracking_confidence": 0.5,
        "min_visibility": 0.5,
        "always_detect": True,
        "track_min_iou": 0.3,
        "track_gap_ms": 400,
        "crossing_iou": 0.6,
    },
    "link": {"face_margin": 0.25},
    "hand": {
        "model": "models/hand_landmarker.task",
        "expected_side": "Right",
        "min_handedness_score": 0.75,
        "owner_wrist_radius": 0.16,
        "cross_person_margin": 0.05,
        "min_wrist_visibility": 0.7,
        "min_hand_forearm_ratio": 0.3,
        "min_scale_ratio": 0.7,
        "min_scale_ratio_unconfirmed": 0.85,
        "max_scale_ratio": 2.5,
        "typical_scale_ratio": 1.1,
        "reach_shoulder_widths": 1.8,
        "unconfirmed_penalty": 0.2,
        "score_ambiguity_margin": 0.1,
        "other_face_reach": 5.0,
        "other_face_margin": 0.15,
        "other_face_memory_ms": 4000,
        "lock_gap_ms": 500,
        "lock_radius": 0.25,
    },
    "writing": {
        "recognition_config": "config/recognition.json",
        "review_auto_next_ms": 6000,
        "handsfree": {"max_frame_gap_ms": 400},
    },
    "spi": {
        "protocol": "config/spi_protocol.json",
        "keepalive": "person",
        "hand_grace_ms": 400,
        "journal_directory": "runs/spi",
    },
    "web": {"host": "127.0.0.1", "port": 8770, "jpeg_quality": 80},
}

FACE_MODES = ("off", "passive", "challenge")
KEEPALIVE_MODES = ("hand", "person", "off")


class SettingsError(ValueError):
    pass


def _merge(base, extra, path=""):
    for key, value in extra.items():
        if key.startswith("_"):
            continue
        if key not in base:
            raise SettingsError(f"Khóa cấu hình không hợp lệ: {path}{key}")
        if isinstance(base[key], dict) and isinstance(value, dict):
            _merge(base[key], value, f"{path}{key}.")
        else:
            base[key] = value
    return base


def resolve(path, base=ROOT):
    candidate = Path(str(path)).expanduser()
    return candidate if candidate.is_absolute() else Path(base) / candidate


def load_settings(path=None, overrides=None):
    settings = copy.deepcopy(DEFAULTS)
    if path is not None:
        try:
            raw = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise SettingsError(f"Không đọc được cấu hình {path}: {error}") from error
        if not isinstance(raw, dict):
            raise SettingsError("Cấu hình phải là một đối tượng JSON")
        _merge(settings, raw)
    if overrides:
        _merge(settings, overrides)
    if settings["face"]["mode"] not in FACE_MODES:
        raise SettingsError("face.mode phải là off, passive hoặc challenge")
    if settings["spi"]["keepalive"] not in KEEPALIVE_MODES:
        raise SettingsError("spi.keepalive phải là hand, person hoặc off")
    if settings["hand"]["expected_side"] not in ("Left", "Right"):
        raise SettingsError("hand.expected_side phải là Left hoặc Right")
    people = settings["person"]["max_people"]
    if type(people) is not int or not 1 <= people <= 8:
        raise SettingsError("person.max_people phải là số nguyên từ 1 đến 8")
    return settings


def use_repos(settings):
    face = resolve(settings["repos"]["face"]).resolve()
    air = resolve(settings["repos"]["airwrite"]).resolve()
    if not (air / "airwrite" / "spi_engine.py").is_file():
        raise SettingsError(f"Không thấy repo airwrite-ai-spi tại {air}. Hãy chạy script setup trước.")
    if settings["face"]["mode"] != "off" and not (face / "src" / "vision" / "pipeline.py").is_file():
        raise SettingsError(f"Không thấy repo BTL-AI tại {face}. Hãy chạy script setup trước.")
    for root in (air, face):
        text = str(root)
        if root.is_dir() and text not in sys.path:
            sys.path.insert(0, text)
    return face, air
