"""Load one validated laptop configuration; paths are relative to the project."""

from dataclasses import dataclass
import math
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = ROOT / "config/laptop.yaml"
DEFAULT_FACE_CONFIG = ROOT / "config/faces.yaml"
DEFAULT_MEMBER_CONFIG = ROOT / "config/members.yaml"
DEFAULT_LIVENESS_CONFIG = ROOT / "config/liveness.yaml"
DEFAULT_AUTH_CONFIG = ROOT / "config/auth.yaml"


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class CameraConfig:
    device: int
    backend: str
    width: int
    height: int
    fps: float


@dataclass(frozen=True)
class FaceDetectorConfig:
    model_path: Path
    model_sha256: str
    score_threshold: float
    nms_threshold: float
    top_k: int
    min_face_size: int
    min_blur_variance: float
    min_quality_score: float


@dataclass(frozen=True)
class TrackerConfig:
    min_iou: float
    ambiguity_margin: float
    max_missing_ms: int
    reacquire_max_ms: int = 0
    reacquire_min_iou: float = .5


@dataclass(frozen=True)
class RecognitionConfig:
    model_path: Path
    model_sha256: str
    database_path: Path
    allowed_member_ids: tuple[str, ...]
    similarity_threshold: float
    match_margin: float
    stable_frames: int
    max_templates_per_member: int


@dataclass(frozen=True)
class EnrollmentConfig:
    samples_per_pose: int
    sample_interval_ms: int
    duplicate_cosine_threshold: float
    min_subject_similarity: float
    yaw_threshold: float
    timeout_seconds: float


@dataclass(frozen=True)
class PADConfig:
    model_path: Path
    model_sha256: str
    crop_scale: float = 2.7
    min_crop_scale: float = 2.0
    live_threshold: float = .9
    spoof_threshold: float = .2
    stable_frames: int = 3


@dataclass(frozen=True)
class ChallengeConfig:
    turns: int = 3
    turn_threshold: float = .15
    center_threshold: float = .07
    hold_frames: int = 3
    hold_ms: int = 250
    step_timeout_ms: int = 6000
    session_timeout_ms: int = 35000
    max_observation_gap_ms: int = 500
    valid_for_ms: int = 10000
    retry_cooldown_ms: int = 2000


@dataclass(frozen=True)
class AuthorizationConfig:
    max_frame_age_ms: int = 500
    max_observation_gap_ms: int = 500
    session_max_ms: int = 10000


@dataclass(frozen=True)
class AppConfig:
    camera: CameraConfig
    window_title: str
    mirror: bool
    duration_seconds: float
    warmup_frames: int
    log_directory: Path
    stage: int = 0
    face_detector: FaceDetectorConfig | None = None
    tracker: TrackerConfig | None = None
    recognition: RecognitionConfig | None = None
    enrollment: EnrollmentConfig | None = None
    pad: PADConfig | None = None
    challenge: ChallengeConfig | None = None
    authorization: AuthorizationConfig | None = None


def _mapping(value: Any, name: str, keys: set[str]) -> dict:
    if not isinstance(value, dict) or set(value) != keys:
        raise ConfigError(f"{name} phải có đúng các khóa: {', '.join(sorted(keys))}")
    return value


def _integer(value: Any, name: str, minimum: int) -> int:
    if type(value) is not int or value < minimum:
        raise ConfigError(f"{name} phải là số nguyên >= {minimum}")
    return value


def _positive(value: Any, name: str) -> float:
    if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
        raise ConfigError(f"{name} phải là số hữu hạn > 0")
    return float(value)


def _ratio(value: Any, name: str, allow_zero: bool = False) -> float:
    if (type(value) not in (int, float) or not math.isfinite(value)
            or value > 1 or value < 0 or (value == 0 and not allow_zero)):
        raise ConfigError(f"{name} phải nằm trong {'[0, 1]' if allow_zero else '(0, 1]'}")
    return float(value)


def load_config(path: Path = DEFAULT_CONFIG) -> AppConfig:
    try:
        import yaml
    except ImportError as exc:
        raise ConfigError("Thiếu PyYAML: cài requirements-laptop.txt trong .venv") from exc
    try:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigError(f"Không đọc được cấu hình {path}: {exc}") from exc
    if not isinstance(raw, dict) or type(raw.get("stage")) is not int or raw["stage"] not in (0, 1, 2, 3, 4):
        raise ConfigError("Bản hiện tại chỉ hỗ trợ stage: 0, 1, 2, 3 hoặc 4")
    keys = {"stage", "camera", "preview", "benchmark", "logging"}
    if raw["stage"] >= 1:
        keys |= {"face_detector", "tracker"}
    if raw["stage"] >= 2:
        keys |= {"recognition", "enrollment"}
    if raw["stage"] >= 3:
        keys |= {"pad", "challenge"}
    if raw["stage"] == 4:
        keys.add("authorization")
    root = _mapping(raw, "config", keys)
    camera = _mapping(root["camera"], "camera", {"device", "backend", "width", "height", "fps"})
    backend = camera["backend"]
    if not isinstance(backend, str) or backend not in {"auto", "v4l2", "dshow", "msmf", "avfoundation"}:
        raise ConfigError("camera.backend phải là auto/v4l2/dshow/msmf/avfoundation")
    preview = _mapping(root["preview"], "preview", {"window_title", "mirror"})
    if not isinstance(preview["window_title"], str) or not preview["window_title"].strip():
        raise ConfigError("preview.window_title phải là chuỗi không rỗng")
    if type(preview["mirror"]) is not bool:
        raise ConfigError("preview.mirror phải là true/false")
    benchmark = _mapping(root["benchmark"], "benchmark", {"duration_seconds", "warmup_frames"})
    logging = _mapping(root["logging"], "logging", {"directory"})
    if not isinstance(logging["directory"], str) or not logging["directory"].strip():
        raise ConfigError("logging.directory phải là đường dẫn không rỗng")
    log_directory = Path(logging["directory"])
    if not log_directory.is_absolute():
        log_directory = ROOT / log_directory
    face_config = None
    tracker_config = None
    if root["stage"] >= 1:
        face = _mapping(root["face_detector"], "face_detector", {
            "model_path", "model_sha256", "score_threshold", "nms_threshold", "top_k",
            "min_face_size", "min_blur_variance", "min_quality_score",
        })
        if not isinstance(face["model_path"], str) or not face["model_path"].strip():
            raise ConfigError("face_detector.model_path phải là đường dẫn không rỗng")
        digest = face["model_sha256"]
        if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise ConfigError("face_detector.model_sha256 phải là SHA256 hex 64 ký tự viết thường")
        model_path = Path(face["model_path"])
        if not model_path.is_absolute():
            model_path = ROOT / model_path
        quality_score = _ratio(face["min_quality_score"], "face_detector.min_quality_score")
        score_threshold = _ratio(face["score_threshold"], "face_detector.score_threshold")
        if quality_score < score_threshold:
            raise ConfigError("min_quality_score phải >= score_threshold")
        face_config = FaceDetectorConfig(
            model_path, digest, score_threshold,
            _ratio(face["nms_threshold"], "face_detector.nms_threshold"),
            _integer(face["top_k"], "face_detector.top_k", 1),
            _integer(face["min_face_size"], "face_detector.min_face_size", 1),
            _positive(face["min_blur_variance"], "face_detector.min_blur_variance"),
            quality_score,
        )
        tracker = root["tracker"]
        required = {"min_iou", "ambiguity_margin", "max_missing_ms"}
        optional = {"reacquire_max_ms", "reacquire_min_iou"}
        if not isinstance(tracker, dict) or not required <= set(tracker) or set(tracker) - required - optional:
            raise ConfigError("tracker cần min_iou, ambiguity_margin, max_missing_ms; tùy chọn reacquire_max_ms/reacquire_min_iou")
        tracker_config = TrackerConfig(
            _ratio(tracker["min_iou"], "tracker.min_iou"),
            _ratio(tracker["ambiguity_margin"], "tracker.ambiguity_margin", allow_zero=True),
            _integer(tracker["max_missing_ms"], "tracker.max_missing_ms", 0),
            _integer(tracker.get("reacquire_max_ms", 0), "tracker.reacquire_max_ms", 0),
            _ratio(tracker.get("reacquire_min_iou", .5), "tracker.reacquire_min_iou"),
        )
        if tracker_config.reacquire_max_ms > tracker_config.max_missing_ms:
            raise ConfigError("tracker.reacquire_max_ms phải <= max_missing_ms")
        if tracker_config.reacquire_max_ms and tracker_config.reacquire_min_iou < tracker_config.min_iou:
            raise ConfigError("reacquire_min_iou phải >= min_iou khi bật phục hồi")
    recognition_config = None
    enrollment_config = None
    if root["stage"] >= 2:
        recognition = _mapping(root["recognition"], "recognition", {
            "model_path", "model_sha256", "database_path", "allowed_member_ids",
            "similarity_threshold", "match_margin", "stable_frames", "max_templates_per_member",
        })
        paths = {}
        for key in ("model_path", "database_path"):
            value = recognition[key]
            if not isinstance(value, str) or not value.strip():
                raise ConfigError(f"recognition.{key} phải là đường dẫn không rỗng")
            paths[key] = Path(value) if Path(value).is_absolute() else ROOT / value
        digest = recognition["model_sha256"]
        if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise ConfigError("recognition.model_sha256 phải là SHA256 hex 64 ký tự viết thường")
        members = recognition["allowed_member_ids"]
        from src.registry import ALLOWED_IDS
        if (not isinstance(members, list) or not members
                or any(not isinstance(m, str) or m not in ALLOWED_IDS for m in members)
                or len(set(members)) != len(members)):
            raise ConfigError("allowed_member_ids cần ID duy nhất trong registry; không thêm outsiders")
        threshold = _ratio(recognition["similarity_threshold"], "recognition.similarity_threshold")
        margin = _ratio(recognition["match_margin"], "recognition.match_margin", allow_zero=True)
        if threshold + margin > 1:
            raise ConfigError("similarity_threshold + match_margin phải <= 1")
        recognition_config = RecognitionConfig(
            paths["model_path"], digest, paths["database_path"], tuple(members), threshold, margin,
            _integer(recognition["stable_frames"], "recognition.stable_frames", 1),
            _integer(recognition["max_templates_per_member"], "recognition.max_templates_per_member", 1),
        )
        enrollment = _mapping(root["enrollment"], "enrollment", {
            "samples_per_pose", "sample_interval_ms", "duplicate_cosine_threshold",
            "min_subject_similarity", "yaw_threshold", "timeout_seconds",
        })
        enrollment_config = EnrollmentConfig(
            _integer(enrollment["samples_per_pose"], "enrollment.samples_per_pose", 1),
            _integer(enrollment["sample_interval_ms"], "enrollment.sample_interval_ms", 1),
            _ratio(enrollment["duplicate_cosine_threshold"], "enrollment.duplicate_cosine_threshold"),
            _ratio(enrollment["min_subject_similarity"], "enrollment.min_subject_similarity"),
            _positive(enrollment["yaw_threshold"], "enrollment.yaw_threshold"),
            _positive(enrollment["timeout_seconds"], "enrollment.timeout_seconds"),
        )
        if enrollment_config.samples_per_pose * 3 > recognition_config.max_templates_per_member:
            raise ConfigError("Tổng mẫu enrollment phải <= max_templates_per_member")
    pad_config = None
    challenge_config = None
    if root["stage"] >= 3:
        pad = _mapping(root["pad"], "pad", {
            "model_path", "model_sha256", "crop_scale", "min_crop_scale",
            "live_threshold", "spoof_threshold", "stable_frames",
        })
        if not isinstance(pad["model_path"], str) or not pad["model_path"].strip():
            raise ConfigError("pad.model_path phải là đường dẫn không rỗng")
        model_path = Path(pad["model_path"])
        if not model_path.is_absolute():
            model_path = ROOT / model_path
        digest = pad["model_sha256"]
        if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise ConfigError("pad.model_sha256 phải là SHA256 hex 64 ký tự viết thường")
        crop_scale = _positive(pad["crop_scale"], "pad.crop_scale")
        min_crop_scale = _positive(pad["min_crop_scale"], "pad.min_crop_scale")
        if not 1 < min_crop_scale <= crop_scale:
            raise ConfigError("pad cần 1 < min_crop_scale <= crop_scale")
        live_threshold = _ratio(pad["live_threshold"], "pad.live_threshold")
        spoof_threshold = _ratio(pad["spoof_threshold"], "pad.spoof_threshold", allow_zero=True)
        if spoof_threshold >= live_threshold:
            raise ConfigError("pad.spoof_threshold phải < live_threshold")
        pad_config = PADConfig(model_path, digest, crop_scale, min_crop_scale,
                               live_threshold, spoof_threshold,
                               _integer(pad["stable_frames"], "pad.stable_frames", 1))
        challenge = _mapping(root["challenge"], "challenge", {
            "turns", "turn_threshold", "center_threshold", "hold_frames", "hold_ms",
            "step_timeout_ms", "session_timeout_ms", "max_observation_gap_ms",
            "valid_for_ms", "retry_cooldown_ms",
        })
        challenge_config = ChallengeConfig(
            turns=_integer(challenge["turns"], "challenge.turns", 1),
            turn_threshold=_ratio(challenge["turn_threshold"], "challenge.turn_threshold"),
            center_threshold=_ratio(challenge["center_threshold"], "challenge.center_threshold"),
            hold_frames=_integer(challenge["hold_frames"], "challenge.hold_frames", 1),
            hold_ms=_integer(challenge["hold_ms"], "challenge.hold_ms", 1),
            step_timeout_ms=_integer(challenge["step_timeout_ms"], "challenge.step_timeout_ms", 1),
            session_timeout_ms=_integer(challenge["session_timeout_ms"], "challenge.session_timeout_ms", 1),
            max_observation_gap_ms=_integer(challenge["max_observation_gap_ms"], "challenge.max_observation_gap_ms", 1),
            valid_for_ms=_integer(challenge["valid_for_ms"], "challenge.valid_for_ms", 1),
            retry_cooldown_ms=_integer(challenge["retry_cooldown_ms"], "challenge.retry_cooldown_ms", 0),
        )
        if challenge_config.center_threshold >= challenge_config.turn_threshold:
            raise ConfigError("challenge.center_threshold phải < turn_threshold")
        if not challenge_config.hold_ms < challenge_config.step_timeout_ms <= challenge_config.session_timeout_ms:
            raise ConfigError("challenge cần hold_ms < step_timeout_ms <= session_timeout_ms")
    authorization_config = None
    if root["stage"] == 4:
        authorization = _mapping(root["authorization"], "authorization", {
            "max_frame_age_ms", "max_observation_gap_ms", "session_max_ms",
        })
        authorization_config = AuthorizationConfig(**{
            key: _integer(value, f"authorization.{key}", 1)
            for key, value in authorization.items()
        })
        if not authorization_config.max_frame_age_ms <= authorization_config.max_observation_gap_ms <= challenge_config.max_observation_gap_ms:
            raise ConfigError("authorization cần max_frame_age_ms <= max_observation_gap_ms <= challenge.max_observation_gap_ms")
        if authorization_config.session_max_ms > challenge_config.valid_for_ms:
            raise ConfigError("authorization.session_max_ms phải <= challenge.valid_for_ms")
    return AppConfig(
        camera=CameraConfig(
            _integer(camera["device"], "camera.device", 0), backend,
            _integer(camera["width"], "camera.width", 1),
            _integer(camera["height"], "camera.height", 1),
            _positive(camera["fps"], "camera.fps"),
        ),
        window_title=preview["window_title"], mirror=preview["mirror"],
        duration_seconds=_positive(benchmark["duration_seconds"], "benchmark.duration_seconds"),
        warmup_frames=_integer(benchmark["warmup_frames"], "benchmark.warmup_frames", 0),
        log_directory=log_directory,
        stage=root["stage"], face_detector=face_config, tracker=tracker_config,
        recognition=recognition_config, enrollment=enrollment_config,
        pad=pad_config, challenge=challenge_config, authorization=authorization_config,
    )
