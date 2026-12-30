"""Camera and face overlays; matching never grants authorization."""

import os
from pathlib import Path
import subprocess
import sys
from textwrap import wrap


# session imports the UI before WebcamSource.open() first imports cv2, whose
# wheel configuration overwrites this variable even if the user supplied it.
_REQUESTED_FONT_DIR = os.environ.get("QT_QPA_FONTDIR")
_SYSTEM_FONT_DIRS = (
    Path("/usr/share/fonts/truetype/dejavu"),
    Path("/usr/share/fonts/truetype/liberation2"),
    Path("/usr/share/fonts/truetype/liberation"),
)


def _configure_qt_environment(cv2, requested_font_dir: str | None = None) -> None:
    """Use installed fonts after the Linux wheel has applied its import config.

    OpenCV 4.13 sets QT_QPA_FONTDIR to a missing cv2/qt/fonts directory. Apply
    this in each process after importing cv2 and before creating a Qt window.
    No wheel files or system settings are modified.
    """
    module_path = getattr(cv2, "__file__", None)
    if not sys.platform.startswith("linux") or not module_path:
        return
    qt_directory = Path(module_path).parent / "qt"
    if not qt_directory.is_dir():
        return
    candidates = [
        Path(value) for value in (requested_font_dir, os.environ.get("QT_QPA_FONTDIR")) if value
    ] + list(_SYSTEM_FONT_DIRS)
    for directory in candidates:
        if directory.is_dir() and any(
            path.is_file() for pattern in ("*.ttf", "*.otf") for path in directory.glob(pattern)
        ):
            os.environ["QT_QPA_FONTDIR"] = str(directory)
            break
    else:
        raise RuntimeError(
            "Không tìm thấy font cho cửa sổ Qt. Cài fonts-dejavu-core trên Ubuntu "
            "hoặc đặt QT_QPA_FONTDIR tới thư mục chứa font .ttf/.otf."
        )
    if (
        os.environ.get("DISPLAY")
        and not os.environ.get("QT_QPA_PLATFORM")
        and (qt_directory / "plugins/platforms/libqxcb.so").is_file()
    ):
        # The wheel ships xcb; GNOME can supply it through XWayland.
        os.environ["QT_QPA_PLATFORM"] = "xcb"


_GUI_PROBE = """
import os
if os.name == 'posix':
    import resource
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
requested_font_dir = os.environ.get('QT_QPA_FONTDIR')
import cv2
from src.ui.overlay import _configure_qt_environment
_configure_qt_environment(cv2, requested_font_dir)
cv2.namedWindow('BTL_AI_GUI_PREFLIGHT', cv2.WINDOW_NORMAL)
cv2.waitKey(1)
cv2.destroyAllWindows()
"""


def _check_gui() -> None:
    """Keep a native Qt/GTK initialization crash outside the camera process.

    The child receives no camera or image. It uses the same interpreter and
    inherited desktop environment as the preview, with core dumps disabled on
    POSIX. This detects a stale DISPLAY without risking a native abort here.
    """
    if sys.platform.startswith("linux") and not os.environ.get("DISPLAY"):
        raise RuntimeError("Preview cần phiên desktop DISPLAY; dùng benchmark ở môi trường headless")
    requested_font_dir = _REQUESTED_FONT_DIR or os.environ.get("QT_QPA_FONTDIR")
    import cv2
    _configure_qt_environment(cv2, requested_font_dir)
    try:
        result = subprocess.run(
            [sys.executable, "-c", _GUI_PROBE],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
            cwd=Path(__file__).resolve().parents[2],
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(
            "Kiểm tra GUI preview quá hạn 5 giây; kiểm tra phiên desktop/DISPLAY hoặc dùng benchmark"
        ) from exc
    except OSError as exc:
        raise RuntimeError(f"Không chạy được kiểm tra GUI preview: {exc}") from exc
    if result.returncode != 0:
        details = (result.stderr or result.stdout or "Không có thông tin từ GUI backend").strip()
        raise RuntimeError(
            f"Preview không khởi tạo được GUI (mã thoát {result.returncode}); "
            f"kiểm tra phiên desktop/DISPLAY hoặc dùng benchmark. {details[:600]}"
        )


class OverlayUI:
    def __init__(self, title: str, mirror: bool):
        _check_gui()
        import cv2

        self.cv2 = cv2
        self.title = title
        self.mirror = mirror
        self.show_crop_context = False
        from src.ui.crowd_labels import CrowdLabelPresentation
        self.crowd_presentation = CrowdLabelPresentation()
        self.opened = False
        cv2.namedWindow(title, cv2.WINDOW_NORMAL)
        self.opened = True

    def show(self, frame, fps: float, analysis=None) -> bool:
        if not self.opened:
            return False
        cv2 = self.cv2
        image = cv2.flip(frame.image, 1) if self.mirror else frame.image.copy()
        authorization_by_key = {}
        verified_keys = set()
        overall_auth = "LOCKED"
        automatic = False
        if analysis is not None and analysis.stage == 4:
            current_tracks = {(track.track_id, track.continuity_epoch): track for track in analysis.tracks}
            current_identities = {(item.track_id, item.continuity_epoch): item for item in analysis.identities}
            authorization_by_key = {
                (item.track_id, item.continuity_epoch): item for item in analysis.authorizations
                if (item.track_id, item.continuity_epoch) in current_tracks
            }
            for key, item in authorization_by_key.items():
                track, identity = current_tracks[key], current_identities.get(key)
                if (identity is not None and identity.identity != "UNKNOWN" and item.identity == identity.identity
                        and track.tracking_status == "ACTIVE" and track.quality_status == "GOOD"
                        and not track.quality_reasons
                        and (item.auth_status == "VERIFIED" or (item.auth_status == "ARMED" and item.can_control))):
                    verified_keys.add(key)
            for state in ("ARMED", "VERIFIED", "CHALLENGE"):
                if any(item.auth_status == state and (state == "CHALLENGE" or key in verified_keys)
                       for key, item in authorization_by_key.items()):
                    overall_auth = state
                    break
        if analysis is not None:
            width = image.shape[1]
            identity_by_track = {(identity.track_id, identity.continuity_epoch): identity
                                 for identity in analysis.identities}
            verdict_by_key = {(item.track_id, item.continuity_epoch): item for item in analysis.verdicts}
            liveness_by_key = {(item.track_id, item.continuity_epoch): item for item in analysis.liveness}
            automatic = analysis.crowd_label_mode == 'automatic_passive'
            display_by_key = (self.crowd_presentation.update(frame.frame_id, frame.timestamp_ms,
                              analysis.tracks, analysis.identities, analysis.verdicts) if automatic else {})
            contexts_by_key = {(item.track_id, item.continuity_epoch): item for item in analysis.crop_contexts}
            if self.show_crop_context:
                for context in analysis.crop_contexts:
                    if context.bbox is None:
                        continue
                    left, top, right, bottom = context.bbox
                    if self.mirror:
                        left, right = width - right, width - left
                    crop_color = (0, 0, 255) if context.blocking_track_ids else (180, 180, 180)
                    cv2.rectangle(image, (left, top), (right-1, bottom-1), crop_color, 1)
                    cv2.putText(image, f'PAD CROP ID {context.track_id}', (left, max(16, top+16)),
                                cv2.FONT_HERSHEY_SIMPLEX, .4, crop_color, 1, cv2.LINE_AA)
            for track in analysis.tracks:
                x1, y1, x2, y2 = track.bbox
                if self.mirror:
                    x1, x2 = width - x2, width - x1
                pt1 = (max(0, int(x1)), max(0, int(y1)))
                pt2 = (min(width - 1, int(x2)), min(image.shape[0] - 1, int(y2)))
                uncertain = track.quality_status != "GOOD" or track.tracking_status != "ACTIVE"
                color = (0, 165, 255) if uncertain else (0, 0, 255)
                result = identity_by_track.get((track.track_id, track.continuity_epoch))
                matched = result is not None and result.identity != "UNKNOWN"
                if matched:
                    color = (0, 215, 255)  # Face match is still waiting for liveness.
                authorization = authorization_by_key.get((track.track_id, track.continuity_epoch))
                auth_status = authorization.auth_status if authorization is not None else "LOCKED"
                if auth_status in {"VERIFIED", "ARMED"} and (track.track_id, track.continuity_epoch) not in verified_keys:
                    auth_status = "LOCKED"
                if (track.track_id, track.continuity_epoch) in verified_keys:
                    color = (0, 200, 0)
                name = result.identity if matched else ("UNCERTAIN" if uncertain else "UNKNOWN")
                label = f"ID {track.track_id} | {name} | {auth_status}"
                if result is not None and result.score is not None:
                    label += f" {result.score:.2f}"
                verdict = verdict_by_key.get((track.track_id, track.continuity_epoch))
                display = display_by_key.get((track.track_id, track.continuity_epoch))
                suspended = False
                if verdict is not None or display is not None:
                    shown_label = (display.confirmed_label or display.label) if display is not None else verdict.label
                    label = f'ID {track.track_id} | {shown_label}'
                    current_label = display.label if display is not None else shown_label
                    color = ((0, 200, 0) if current_label == 'TRUE' and (automatic or (track.track_id, track.continuity_epoch) in verified_keys)
                             else (0, 0, 255) if shown_label in ('FALSE', 'SPOOF') else (0, 165, 255))
                    if automatic and current_label != 'TRUE':
                        color = (0, 0, 255)
                    if display is not None and display.confirmed_label is not None:
                        label += ' | DA GHI NHAN'
                    suspended = display is not None and shown_label == 'TRUE' and current_label != 'TRUE'
                    if suspended:
                        label += ' | TAM KHOA'
                cv2.rectangle(image, pt1, pt2, color, 2)
                label_position = (max(0, min(pt1[0], width - 185)), max(18, pt1[1] - 8))
                if verdict is not None:
                    # Dark outline remains readable on a bright phone or shirt.
                    cv2.putText(image, label, label_position,
                                cv2.FONT_HERSHEY_SIMPLEX, .55, (0, 0, 0), 4, cv2.LINE_AA)
                cv2.putText(image, label, label_position,
                            cv2.FONT_HERSHEY_SIMPLEX, .55 if verdict is not None else .45,
                            (0, 200, 0) if automatic and shown_label == 'TRUE' else color,
                            2 if verdict is not None else 1, cv2.LINE_AA)
                if suspended:
                    cv2.putText(image, 'HIEN TAI: KHONG CHAP NHAN',
                                (pt1[0], min(image.shape[0]-8, pt2[1]+48)),
                                cv2.FONT_HERSHEY_SIMPLEX, .4, (0, 0, 255), 1, cv2.LINE_AA)
                if verdict is not None and matched:
                    automatic_true = automatic and display is not None and display.label == 'TRUE'
                    member_line = result.identity + (' | PAD LIVE; NO CONTROL' if automatic_true else ' | DA XAC THUC' if verdict.label == 'TRUE'
                                                     and (track.track_id, track.continuity_epoch) in verified_keys
                                                     else ' | CHUA XAC THUC')
                    cv2.putText(image, member_line, (pt1[0], min(image.shape[0] - 8, pt1[1] + 16)),
                                cv2.FONT_HERSHEY_SIMPLEX, .4, color, 1, cv2.LINE_AA)
                live = liveness_by_key.get((track.track_id, track.continuity_epoch))
                if live is not None:
                    live_label = f"PAD {live.passive_status} | Liveness {live.status} | {auth_status}"
                    if live.live_score is not None:
                        live_label += f" {live.live_score:.2f}"
                    if verdict is not None:
                        live_label = 'PAD score:' if automatic else f'PAD {live.passive_status}'
                        if live.live_score is not None:
                            live_label += f' {live.live_score:.2f}'
                        elif automatic:
                            live_label = 'PAD: chua du chat luong'
                    cv2.putText(image, live_label, (pt1[0], min(image.shape[0] - 8, pt2[1] + 16)),
                                cv2.FONT_HERSHEY_SIMPLEX, .4,
                                (0, 0, 255) if live.status == "SPOOF" else (0, 165, 255), 1, cv2.LINE_AA)
                if track.quality_reasons:
                    cv2.putText(image, "/".join(track.quality_reasons),
                                (pt1[0], min(image.shape[0] - 8, pt2[1] + (32 if live is not None else 16))),
                                cv2.FONT_HERSHEY_SIMPLEX, .4, color, 1, cv2.LINE_AA)
        lines = [
            {1: "STAGE 1 | MULTI-FACE TRACKING", 2: "STAGE 2 | MEMBER / UNKNOWN",
             3: "STAGE 3 | PAD + RANDOM CHALLENGE",
             4: "STAGE 4 | PER-TRACK AUTHORIZATION"}.get(analysis.stage, "FACE ANALYSIS") if analysis is not None else "STAGE 0 | WEBCAM BASELINE",
            "LOCKED | DENY | No authorization",
            f"Frame {frame.frame_id} | {image.shape[1]}x{image.shape[0]} | {fps:.1f} FPS",
            "Protocol NOT_CONFIGURED | No motor commands",
            "Q / ESC to quit",
        ]
        if analysis is not None:
            verified = len(verified_keys)
            lines[3] = f"Faces: {len(analysis.detections)} | Tracks: {len(analysis.tracks)} | Verified: {verified}"
            if analysis.stage == 4:
                lines[1] = f"{overall_auth} | Commands DENY | Chua co cu chi"
            lines.insert(4, {2: "Face match only | Liveness pending | No motor commands",
                             3: "PAD + random head turns | No motor commands",
                             4: "Quyen rieng tung nguoi | No motor commands"}.get(
                                 analysis.stage, "No identity/liveness yet | No motor commands"))
            if analysis.stage >= 3:
                prompts = []
                for live in analysis.liveness:
                    verdict = verdict_by_key.get((live.track_id, live.continuity_epoch))
                    if verdict is not None and verdict.label in ('TRUE', 'FALSE', 'SPOOF') and not live.prompt:
                        prompts.append(f'ID {live.track_id} | {verdict.label}')
                        continue
                    if live.prompt:
                        direction = live.prompt
                        if self.mirror and direction in {"LEFT", "RIGHT"}:
                            direction = "RIGHT" if direction == "LEFT" else "LEFT"
                        instruction = {
                            "CENTER": "NHIN THANG",
                            "LEFT": "QUAY MAT SANG TRAI TREN HINH",
                            "RIGHT": "QUAY MAT SANG PHAI TREN HINH",
                        }.get(direction, direction)
                        prompts.append(f"ID {live.track_id} | Buoc {live.step_index + 1}/{live.total_steps} | {instruction}")
                        feedback = {
                            "HOLDING_POSE": "DA DUNG HUONG - GIU YEN",
                            "WAITING_FOR_POSE": "QUAY DAU NHE; KHONG DICH CA NGUOI",
                            "STEP_COMPLETED": "SANG BUOC MOI",
                        }.get(live.reason)
                        if feedback:
                            prompts.append(f"ID {live.track_id} | {feedback}")
                    else:
                        guidance = {
                            "INSUFFICIENT_CONTEXT": "THU NHO MAT; CHUA VUNG QUANH MAT",
                            "PAD_CROP_OTHER_FACE": "TACH XA HAI MAT",
                            "LOW_QUALITY": "TANG ANH SANG DEU; GIU MAT YEN; THU LAI",
                            "IDENTITY_NOT_CONFIRMED": "Waiting for member match",
                            "PAD_STABILIZING": "Hold still; checking PAD",
                            "RETRY_COOLDOWN": "Wait briefly before the next challenge",
                        }.get(live.reason, live.reason)
                        prompts.append(f"ID {live.track_id} | {live.status} | {guidance}")
                lines[0:0] = prompts or ["Show the registered member, face clear and centered"]
            if analysis.enrollment_message:
                # Keep collection instructions readable on the 640px webcam.
                line_width = max(24, (image.shape[1] - 20) // 9)
                lines[0:0] = wrap(analysis.enrollment_message, width=line_width)
        text_x = 10
        line_spacing = 26
        if analysis is not None and analysis.verdicts:
            # Keep instructions outside the camera picture when several people
            # are present. This changes display only, never model inputs/crops.
            import numpy as np
            # Compact per-track cards keep four or more faces and instructions
            # readable, instead of repeating all evidence below a long header.
            automatic = analysis.crowd_label_mode == 'automatic_passive'
            lines = [('TU DONG: MEMBER + PAD; NO HEAD TURNS' if automatic else 'PER-FACE STATUS'),
                     f'Faces: {len(analysis.detections)} | Frame {frame.frame_id}',
                     f'{fps:.1f} FPS | Control: {overall_auth}',
                     'Commands DENY | Q / ESC: quit',
                     'C: hien/an vung PAD de canh khung']
            for track in analysis.tracks:
                key = (track.track_id, track.continuity_epoch)
                verdict = verdict_by_key.get(key)
                identity = identity_by_track.get(key)
                live = liveness_by_key.get(key)
                name = identity.identity if identity is not None else 'UNKNOWN'
                display = display_by_key.get(key)
                label = ((display.confirmed_label or display.label) if display is not None
                         else verdict.label if verdict is not None else 'UNKNOWN')
                if automatic and name == 'UNKNOWN':
                    name = 'CHUA_DINH_DANH'
                lines.append(f'ID {track.track_id} | {label} | {name}')
                if display is not None and display.confirmed_label is not None:
                    lines.append('Ket qua DA GHI NHAN cua track; khong phai quyen')
                    if display.label != display.confirmed_label:
                        lines.append('HIEN TAI: TAM KHOA - KHONG CHAP NHAN')
                lines.append(f'ID {track.track_id}: mat {track.bbox[2] - track.bbox[0]:.0f}x'
                             f'{track.bbox[3] - track.bbox[1]:.0f} px | {track.tracking_status}')
                if live is not None and live.prompt:
                    direction = live.prompt
                    if self.mirror and direction in ('LEFT', 'RIGHT'):
                        direction = 'RIGHT' if direction == 'LEFT' else 'LEFT'
                    instruction = {'CENTER': 'NHIN THANG', 'LEFT': 'QUAY TRAI TREN HINH',
                                   'RIGHT': 'QUAY PHAI TREN HINH'}.get(direction, direction)
                    lines.append(f'Buoc {live.step_index + 1}/{live.total_steps}: {instruction}')
                    if live.reason == 'HOLDING_POSE':
                        lines.append('DA DUNG HUONG - GIU YEN')
                else:
                    reason = (display.reason if display is not None and display.reason == 'DISPLAY_CONFIRMING_LIVE'
                              else live.reason if live is not None else verdict.reason if verdict is not None else 'NO_EVIDENCE')
                    context = contexts_by_key.get(key)
                    if reason == 'PAD_CROP_OTHER_FACE' and context is not None and context.blocking_track_ids:
                        ids = ','.join(str(i) for i in context.blocking_track_ids)
                        lines.append(f'Crop ID {track.track_id} chua mat ID {ids}: TACH XA')
                        continue
                    if reason == 'INSUFFICIENT_CONTEXT' and context is not None:
                        limit = (frame.image.shape[0]-1)/context.min_crop_scale
                        lines.append(f'LUI RA: mat cao < {limit:.0f}px; nen 1/3 hinh')
                        continue
                    lines.append({'PAD_CROP_OTHER_FACE': 'TACH XA CAC MAT; CROP CHUA MAT KHAC',
                                  'INSUFFICIENT_CONTEXT': 'LUI RA; CHUA VUNG QUANH MAT',
                                  'LOW_QUALITY': 'MAT MO/NHO/CHOI: CHINH ANH SANG',
                                  'IDENTITY_NOT_CONFIRMED': 'Chua khop gallery; dang kiem tra PAD',
                                  'DISPLAY_CONFIRMING_LIVE': 'GIU YEN: dang xac nhan hien thi TRUE',
                                  'PASSIVE_LIVE_NO_CHALLENGE': 'PAD LIVE; NHAN TU DONG; NO CONTROL',
                                  'PAD_AND_CHALLENGE_PASSED': 'Da xac thuc thanh vien'}.get(reason, reason))
            lines = [part for line in lines for part in wrap(line, width=48)]
            lines.extend(['TRUE: member + passive PAD; no control' if automatic else 'TRUE: verified member',
                          'FALSE: chua du dieu kien chap nhan' if automatic else 'FALSE: stable gallery nonmatch',
                          'SPOOF: sustained PAD evidence'])
            if not automatic:
                lines.append('PENDING / UNKNOWN: not accepted')
            else:
                lines.append('Khung do / TAM KHOA: bang chung hien tai chua du')
            line_spacing = 22
            height, width = image.shape[:2]
            panel = np.full((max(height, 30 + line_spacing * len(lines)), width + 420, 3), 24, np.uint8)
            panel[:height, :width] = image
            image, text_x = panel, width + 10
        for index, line in enumerate(lines):
            line_color = (0, 215, 255)
            if line.startswith("LOCKED"):
                line_color = (0, 0, 255)
            elif automatic:
                if line.startswith('ID ') and ' | TRUE | ' in line:
                    line_color = (0, 200, 0)
                elif line.startswith('ID ') and (' | FALSE | ' in line or ' | SPOOF | ' in line):
                    line_color = (0, 0, 255)
                elif line.startswith('HIEN TAI: TAM KHOA'):
                    line_color = (0, 0, 255)
            elif analysis is not None and analysis.stage == 4 and line.startswith(("VERIFIED |", "ARMED |")):
                line_color = (0, 200, 0)
            cv2.putText(image, line, (text_x, 24 + line_spacing * index), cv2.FONT_HERSHEY_SIMPLEX,
                        0.5, line_color, 1, cv2.LINE_AA)
        cv2.imshow(self.title, image)
        key = cv2.waitKey(1) & 0xFF
        if key in (ord('c'), ord('C')):
            self.show_crop_context = not self.show_crop_context
        if key in (ord("q"), ord("Q"), 27):
            return False
        try:
            visible = cv2.getWindowProperty(self.title, cv2.WND_PROP_VISIBLE)
        except cv2.error as exc:
            if not self._is_closed_qt_window(exc, "cvGetPropVisible_QT"):
                raise
            # Qt can delete its GUI receiver while waitKey handles the X button.
            # This is normal user exit, and there is no window left to destroy.
            self.opened = False
            return False
        if visible < 1:
            self.opened = False
            return False
        return True

    def _is_closed_qt_window(self, error, function: str) -> bool:
        """Recognize only Qt's documented-in-source missing GUI receiver error.

        OpenCV 4.13 window_QT.cpp raises this after its last window is closed:
        https://github.com/opencv/opencv/blob/4.13.0/modules/highgui/src/window_QT.cpp
        Other null pointers, backend failures and programming errors propagate.
        """
        message = getattr(error, "err", "") or getattr(error, "msg", "") or ""
        return (
            error.code == self.cv2.Error.StsNullPtr
            and error.func == function
            and "NULL guiReceiver" in message
        )

    def close(self) -> None:
        if self.opened:
            self.opened = False
            try:
                self.cv2.destroyWindow(self.title)
            except self.cv2.error as exc:
                if not self._is_closed_qt_window(exc, "cvDestroyWindow"):
                    raise
