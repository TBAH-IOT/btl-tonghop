"""Data shared by capture backends and the later vision pipeline."""

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Frame:
    """One acquired image; timestamp is monotonic arrival time in milliseconds.

    ``timestamp_ms`` is measured on this host after acquisition, not the camera's
    capture time or a wall-clock date. The frozen envelope does not make the
    underlying image array immutable.
    """

    frame_id: int
    timestamp_ms: int
    image: Any


@dataclass(frozen=True)
class FaceDetection:
    """Geometry and image quality only; not identity or proof of liveness."""

    bbox: tuple[float, float, float, float]
    confidence: float
    landmarks: tuple[tuple[float, float], ...] = ()
    quality_status: str = "GOOD"
    quality_reasons: tuple[str, ...] = ()
    blur_score: float | None = None


@dataclass(frozen=True)
class FaceTrack:
    """A temporary face track; its ID is not a member ID or authorization."""

    track_id: int
    bbox: tuple[float, float, float, float]
    confidence: float
    quality_status: str
    quality_reasons: tuple[str, ...]
    last_seen_ms: int
    tracking_status: str = "ACTIVE"
    hits: int = 1
    # Display IDs may bridge brief detection gaps. Authentication must bind to
    # this epoch as well as track_id; a missing observation invalidates continuity.
    continuity_epoch: int = 0


@dataclass(frozen=True)
class RecognitionMatch:
    identity: str = "UNKNOWN"
    score: float | None = None
    reason: str = "NOT_ENROLLED"


@dataclass(frozen=True)
class TrackIdentity:
    track_id: int
    continuity_epoch: int
    identity: str = "UNKNOWN"
    score: float | None = None
    reason: str = "PENDING"
    stable_frames: int = 0
    # Consecutive quality-gated BELOW_THRESHOLD observations, never membership.
    nonmember_stable_frames: int = 0


@dataclass(frozen=True)
class PADResult:
    status: str = "UNCERTAIN"
    live_score: float | None = None
    reason: str = "NOT_EVALUATED"


@dataclass(frozen=True)
class TrackLiveness:
    track_id: int
    continuity_epoch: int
    status: str = "UNCERTAIN"
    passive_status: str = "UNCERTAIN"
    live_score: float | None = None
    challenge_status: str = "NOT_STARTED"
    prompt: str = ""
    reason: str = "NOT_EVALUATED"
    step_index: int = 0
    total_steps: int = 0
    valid_until_ms: int | None = None
    # Passive temporal evidence is separate from identity + active challenge.
    pad_temporal_status: str = "UNKNOWN"
    pad_spoof_veto: bool = False
    pad_valid_until_ms: int | None = None


@dataclass(frozen=True)
class TrackVerdict:
    """Human-facing classification, never a command or transferable permission."""

    track_id: int
    continuity_epoch: int
    label: str = "UNKNOWN"
    identity: str = "UNKNOWN"
    reason: str = "INSUFFICIENT_EVIDENCE"


@dataclass(frozen=True)
class TrackAuthorization:
    """Temporary control eligibility; no gesture or motor command is implied."""

    track_id: int
    continuity_epoch: int
    identity: str = "UNKNOWN"
    auth_status: str = "LOCKED"
    reason: str = "NOT_EVALUATED"
    valid_until_ms: int | None = None
    can_control: bool = False
    safe_stop_required: bool = False


@dataclass(frozen=True)
class FaceCropContext:
    """Display-only geometry from the configured PAD crop, never acceptance."""

    track_id: int
    continuity_epoch: int
    bbox: tuple[int, int, int, int] | None
    blocking_track_ids: tuple[int, ...]
    min_crop_scale: float


@dataclass(frozen=True)
class FaceAnalysis:
    detections: tuple[FaceDetection, ...]
    tracks: tuple[FaceTrack, ...]
    identities: tuple[TrackIdentity, ...] = ()
    stage: int = 1
    enrollment_message: str = ""
    liveness: tuple[TrackLiveness, ...] = ()
    authorizations: tuple[TrackAuthorization, ...] = ()
    verdicts: tuple[TrackVerdict, ...] = ()
    # Display semantics only. Automatic PAD labels never grant motor authority.
    crowd_label_mode: str = 'verified'
    crop_contexts: tuple[FaceCropContext, ...] = ()
