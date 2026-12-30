"""Face geometry and optional per-track open-set identity; never authorization."""

from src.config import AppConfig
from src.core.types import FaceAnalysis, Frame, TrackIdentity
from src.vision.face_detector import FaceDetector
from src.vision.tracker import FaceTracker


class FacePipeline:
    def __init__(self, config: AppConfig, *, optimization=None, decision_clock_ms=None, active_challenge=True):
        if type(active_challenge) is not bool or not active_challenge and (config.stage != 4 or optimization is None):
            raise ValueError('Disabling challenge requires an explicit stage-4 temporal display pipeline')
        if config.stage not in (1, 2, 3, 4) or config.face_detector is None or config.tracker is None:
            raise ValueError("FacePipeline cần stage 1/2/3/4 và detector/tracker")
        self.config = config
        self.detector = FaceDetector(config.face_detector)
        self.tracker = FaceTracker(config.tracker)
        self.encoder = None
        self.gallery = {}
        self._identity_history = {}
        self.liveness_checker = None
        self._last_frame_id = None
        self._last_frame_ms = None
        self._diagnostics = {}
        if config.stage >= 2:
            if config.recognition is None:
                raise ValueError("Bước 2 cần cấu hình recognition")
            from src.vision.face_recognizer import SFaceEncoder, load_gallery
            self.encoder = SFaceEncoder(config.recognition)
            self.gallery = load_gallery(
                config.recognition.database_path, config.recognition.model_sha256,
                config.recognition.allowed_member_ids, config.recognition.max_templates_per_member,
            )
        if config.stage >= 3:
            if optimization is None:
                from src.vision.liveness import LivenessChecker
                self.liveness_checker = LivenessChecker(config)
            else:
                from src.vision.track_liveness import TrackLivenessChecker
                self.liveness_checker = TrackLivenessChecker(config,optimization,clock_ms=decision_clock_ms,
                                                            active_challenge=active_challenge)

    def process(self, frame: Frame) -> FaceAnalysis:
        try:
            return self._process(frame)
        except BaseException:
            self._identity_history = {}
            if self.liveness_checker is not None:
                self.liveness_checker.reset()
            raise

    def _process(self, frame: Frame) -> FaceAnalysis:
        # Publish no prior confirmation while processing this frame. Any failure
        # in detection, tracking, encoding or matching breaks the consecutive
        # evidence, even when a caller catches it and reuses this pipeline.
        from src.vision.face_detector import VisionError
        if (type(frame.frame_id) is not int or frame.frame_id < 0
                or type(frame.timestamp_ms) is not int or frame.timestamp_ms < 0
                or self._last_frame_id is not None and frame.frame_id <= self._last_frame_id
                or self._last_frame_ms is not None and frame.timestamp_ms <= self._last_frame_ms):
            raise VisionError("DUPLICATE_OR_REORDERED_FRAME: frame ID and timestamp must increase")
        gap = (self._last_frame_ms is not None
               and frame.timestamp_ms - self._last_frame_ms >= self.config.tracker.max_missing_ms
               and self.config.tracker.max_missing_ms > 0)
        if gap:
            self._identity_history = {}
            if self.liveness_checker is not None:
                self.liveness_checker.reset()
        self._last_frame_id, self._last_frame_ms = frame.frame_id, frame.timestamp_ms
        previous_history = self._identity_history
        self._identity_history = {}
        detections = self.detector.detect(frame.image)
        from src.vision.observation import describe_frame
        self._diagnostics = describe_frame(frame, detections, self.config.pad)
        self._diagnostics['observation_gap_reset'] = gap
        tracks = self.tracker.update(detections, frame.timestamp_ms)
        identities = []
        history = {}
        if self.encoder is not None:
            from src.vision.face_recognizer import match_embedding
            for track in tracks:
                key = (track.track_id, track.continuity_epoch)
                reason = "NOT_ENROLLED"
                identity = "UNKNOWN"
                score = None
                count = 0
                nonmember_count = 0
                candidates = [d for d in detections if d.bbox == track.bbox]
                if track.tracking_status != "ACTIVE":
                    reason = "TRACK_" + track.tracking_status
                elif track.quality_status != "GOOD":
                    reason = "LOW_QUALITY"
                elif len(candidates) != 1:
                    reason = "ASSOCIATION_UNCERTAIN"
                elif self.gallery:
                    embedding = self.encoder.encode(frame.image, candidates[0])
                    match = match_embedding(embedding, self.gallery,
                                            self.config.recognition.similarity_threshold,
                                            self.config.recognition.match_margin)
                    score = match.score
                    reason = match.reason
                    if match.identity == "UNKNOWN" and match.reason == "BELOW_THRESHOLD":
                        previous_identity, previous_count = previous_history.get(key, (None, 0))
                        nonmember_count = previous_count + 1 if previous_identity == "UNKNOWN" else 1
                        history[key] = ("UNKNOWN", nonmember_count)
                    if match.identity != "UNKNOWN":
                        previous_identity, previous_count = previous_history.get(key, (None, 0))
                        count = previous_count + 1 if previous_identity == match.identity else 1
                        history[key] = (match.identity, count)
                        if count >= self.config.recognition.stable_frames:
                            identity = match.identity
                        else:
                            reason = "STABILIZING"
                identities.append(TrackIdentity(track.track_id, track.continuity_epoch,
                                                identity, score, reason, count, nonmember_count))
        # Omitted/missing/low-quality observations cannot preserve prior matches.
        self._identity_history = history
        liveness = ()
        if self.liveness_checker is not None:
            liveness = self.liveness_checker.evaluate(frame, detections, tracks, identities)
        from src.vision.observation import describe_crop_contexts
        return FaceAnalysis(tuple(detections), tuple(tracks), tuple(identities),
                            stage=self.config.stage, liveness=liveness,
                            crop_contexts=describe_crop_contexts(self._diagnostics, tracks, self.config.pad))

    def diagnostics(self):
        from copy import deepcopy
        result = deepcopy(self._diagnostics)
        if callable(getattr(self.liveness_checker, 'diagnostics', None)):
            result['per_track_liveness'] = self.liveness_checker.diagnostics()
        return result
