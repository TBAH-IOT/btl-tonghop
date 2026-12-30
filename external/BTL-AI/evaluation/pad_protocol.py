"""Immutable run plans and local, private evaluation artifacts."""

from contextlib import contextmanager
import csv
from dataclasses import asdict
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import uuid

from src.config import ROOT, load_config
from evaluation.pad_runner import (DECISION_POLICY, EXTRA_TRIAL_COLUMNS, FRAME_COLUMNS,
                                   DIAGNOSTIC_FRAME_COLUMNS)
from evaluation.pad_metrics import TRIAL_COLUMNS, load_trials, validate_trials


GROUPS = (("T01", "LIVE", "NONE"), ("T02", "SPOOF", "PRINT"),
          ("T03", "SPOOF", "PHONE_PHOTO"), ("T04", "SPOOF", "REPLAY_VIDEO"))
ALL_TRIAL_COLUMNS = tuple(TRIAL_COLUMNS) + EXTRA_TRIAL_COLUMNS


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False, default=str).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def file_hash(path):
    checksum = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(chunk)
    return checksum.hexdigest()


def write_json(path, value, *, exclusive=False):
    flags = os.O_WRONLY | os.O_CREAT | (os.O_EXCL if exclusive else os.O_TRUNC)
    with os.fdopen(os.open(path, flags, 0o600), "w", encoding="utf-8") as stream:
        stream.write(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False, default=str) + "\n")
        stream.flush()
        os.fsync(stream.fileno())


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def fingerprint(config_path):
    """Freeze effective inference, decision source, installed versions and model bytes."""
    import cv2
    import numpy
    config = load_config(config_path)
    if config.pad is None or config.face_detector is None:
        raise ValueError("Use a configuration with passive PAD and face detection")
    try:
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                         text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        commit = "UNVERSIONED"
    sources = [*sorted((ROOT / "src").rglob("*.py")),
               *sorted((ROOT / "evaluation").glob("*.py")), ROOT / "scripts/eval_pad.sh",
               ROOT / "scripts/pad_audit.sh"]
    models = {}
    for name, model in (("face_detector", config.face_detector), ("pad", config.pad)):
        actual = file_hash(model.model_path)
        if actual != model.model_sha256:
            raise ValueError(f"{name} model SHA256 mismatch")
        models[name] = {"path": str(model.model_path), "sha256": actual}
    return {
        "commit": commit, "source_sha256": {str(p.relative_to(ROOT)): file_hash(p) for p in sources},
        "config_sha256": file_hash(config_path), "config_path": str(Path(config_path).resolve()),
        "camera": asdict(config.camera), "face_detector": asdict(config.face_detector),
        "pad": asdict(config.pad), "models": models,
        "python": sys.version, "opencv": cv2.__version__, "numpy": numpy.__version__,
        "platform": platform.platform(), "machine": platform.machine(),
        "processor": platform.processor(), "python_executable": sys.executable,
        "cpu_logical_count": os.cpu_count(),
        "decision_policy": DECISION_POLICY,
        "decision_definition": "Last processed frame at deadline; any multi-face => UNKNOWN; any error => ERROR",
        "valid_processed_definition": "Final LIVE/SPOOF only; UNKNOWN (including gray zone), NO_FACE, ERROR are non-response",
        "acceptance_scope": "PASSIVE_CLASSIFIER_ONLY; sticky any valid single-face passive LIVE, not authorization",
        "smoothing": "None added; existing PassivePAD thresholds unchanged. Validate last_frame_v1 on pilot before official test.",
        "score_meaning": "MiniFASNet softmax class 1, higher=LIVE; not a calibrated probability",
        "active_challenge": "NOT_MEASURED: existing seven-step challenge needs a separate longer protocol",
        "raw_capture": False,
    }


def _normal(value):
    return json.loads(canonical(value))


def configured_fingerprint(config_path, optimization=None):
    """Extend the legacy fingerprint only for an explicitly selected candidate.

    Reload the settings file on every runtime check. Neither a changed profile
    nor modified effective parameters can reuse an old validation run.
    """
    current = fingerprint(config_path)
    if optimization is not None:
        from evaluation.pad_settings import load_optimization
        if not isinstance(optimization, dict):
            raise ValueError("Invalid optimization record")
        loaded = load_optimization(optimization['path'], optimization['profile'])
        if _normal(loaded) != _normal(optimization):
            raise ValueError("Optimization settings changed; create a new validation run")
        current['optimization'] = loaded
        current['decision_policy'] = loaded['settings']['decision_policy']
        if current['decision_policy'] == 'temporal_v2':
            current['decision_definition'] = (
                "Causal quality-gated sustained evidence; any reliable SPOOF vetoes LIVE; "
                "conflicting evidence => UNKNOWN; no-face, age and track continuity gates; "
                "final negative-only trial latch if explicitly configured; any error => ERROR")
            current['acceptance_scope'] = (
                "PASSIVE_TEMPORAL_CLASSIFIER_ONLY; sticky any current temporal LIVE; not authorization")
        current['smoothing'] = (
            "Explicit frozen optimization profile; model score/quality thresholds and "
            "MiniFASNet preprocessing unchanged; validation candidate, not an accuracy pass")
    return current


def frame_columns(config):
    return DIAGNOSTIC_FRAME_COLUMNS if config.get('optimization') else FRAME_COLUMNS


def check_run(directory, *, check_fingerprint=True):
    directory = Path(directory)
    config = read_json(directory / "config.json")
    manifest = read_json(directory / "manifest.json")
    if digest(manifest) != config["manifest_sha256"]:
        raise ValueError("Manifest changed after planning; create a new run instead")
    if digest(config["fingerprint"]) != config["fingerprint_sha256"]:
        raise ValueError("Stored fingerprint checksum mismatch")
    if config.get('optimization') != config['fingerprint'].get('optimization'):
        raise ValueError("Optimization record does not match stored fingerprint")
    if config.get('protocol') == 'team50_v1':
        from evaluation.team_protocol import validate_team
        validate_team(config, manifest, runtime=check_fingerprint)
    if check_fingerprint and _normal(configured_fingerprint(
            config["fingerprint"]["config_path"], config.get('optimization'))) != config["fingerprint"]:
        raise ValueError("Code/model/config/environment changed; create a new run and validate again")
    return config, manifest


@contextmanager
def run_lock(directory):
    fd = os.open(Path(directory) / ".run.lock", os.O_CREAT | os.O_RDWR, 0o600)
    with os.fdopen(fd, "a") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


def append_csv(path, columns, rows):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600),
                   "a", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="raise")
        if stream.tell() == 0:
            writer.writeheader()
        for row in rows:
            writer.writerow({key: ("true" if value else "false") if isinstance(value, bool)
                             else "" if value is None else value for key, value in row.items()})
        stream.flush()
        os.fsync(stream.fileno())


def replace_csv(path, columns, rows):
    """Publish a complete CSV atomically so a kill cannot truncate an old row."""
    path = Path(path)
    temporary = path.with_name(path.name + ".tmp")
    with os.fdopen(os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600),
                   "w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="raise")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: ("true" if value else "false") if isinstance(value, bool)
                             else "" if value is None else value for key, value in row.items()})
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def validate_run_trials(config, manifest, trials):
    """Reject copied runs, relabelled results and changed predeclared conditions."""
    validated = validate_trials(trials)
    specs = {row["trial_id"]: row for row in manifest}
    seen = set()
    for row in validated:
        if row["run_id"] != config["run_id"]:
            raise ValueError("Trial run_id does not match config/manifest")
        base = re.sub(r"_R[0-9]+$", "", row["trial_id"])
        if base not in specs:
            raise ValueError(f"Trial is not in the planned manifest: {row['trial_id']}")
        spec = specs[base]
        if row["trial_id"] != base:
            parent = row.get("repeat_of")
            if parent not in seen or re.sub(r"_R[0-9]+$", "", parent) != base:
                raise ValueError("A retry must link to an earlier retained attempt of the same planned trial")
        elif row.get("repeat_of"):
            raise ValueError("An original planned trial cannot have repeat_of")
        for key in ("person_id", "ground_truth", "attack_type", "lighting", "distance_cm",
                    "angle_deg", "display_device", "source_id", "phase"):
            if row.get(key) != spec[key]:
                raise ValueError(f"Trial {row['trial_id']} changed manifest field: {key}")
        seen.add(row["trial_id"])
    return validated


def plan_run(directory, config_path, *, phase="pilot", seconds=8, validation=None,
             conditions=None, sources=None, optimization=None, profile=None):
    if phase not in ("pilot", "test") or not 5 <= seconds <= 10:
        raise ValueError("phase must be pilot/test; seconds must be 5-10")
    if (optimization is None) != (profile is None):
        raise ValueError("Use --optimization and --profile together")
    optimization_record = None
    if optimization is not None:
        from evaluation.pad_settings import load_optimization
        optimization_record = load_optimization(optimization, profile)
    freeze = None
    if phase == "test":
        if validation is None:
            raise ValueError("Official test requires a reviewed, frozen pilot (--validation)")
        old_config, _ = check_run(validation)
        if old_config.get('protocol')=='team50_v1':
            raise ValueError('A team50 validation must use plan-team for held-out test')
        freeze = read_json(Path(validation) / "freeze.json")
        if old_config["phase"] != "pilot" or freeze["fingerprint_sha256"] != old_config["fingerprint_sha256"]:
            raise ValueError("Invalid pilot validation freeze")
        if freeze["trials_sha256"] != file_hash(Path(validation) / "trials.csv"):
            raise ValueError("Pilot data changed after validation")
        if freeze["frames_sha256"] != file_hash(Path(validation) / "frame_predictions.csv"):
            raise ValueError("Pilot frame evidence changed after validation")
        if seconds != old_config["duration_seconds"]:
            raise ValueError("Decision window duration must match the reviewed pilot")
        if optimization_record is None:
            optimization_record = old_config.get('optimization')
    current = _normal(configured_fingerprint(config_path, optimization_record))
    if freeze and freeze["fingerprint_sha256"] != digest(current):
        raise ValueError("Official test must use exactly the reviewed pilot code/config/models")
    schedule = [
        {"lighting": "normal", "distance_cm": 60, "angle_deg": 0},
        {"lighting": "bright", "distance_cm": 60, "angle_deg": -15},
        {"lighting": "low", "distance_cm": 60, "angle_deg": 15},
        {"lighting": "normal", "distance_cm": 45, "angle_deg": -15},
        {"lighting": "normal", "distance_cm": 80, "angle_deg": 15},
    ] if conditions is None else conditions
    if not isinstance(schedule, list) or not schedule:
        raise ValueError("conditions must be a nonempty list")
    for item in schedule:
        if (not isinstance(item, dict) or set(item) != {"lighting", "distance_cm", "angle_deg"}
                or not isinstance(item["lighting"], str) or not item["lighting"].strip()):
            raise ValueError("Each condition needs lighting, distance_cm, angle_deg")
        import math
        if (isinstance(item["distance_cm"], bool) or not isinstance(item["distance_cm"], (int, float))
                or not math.isfinite(item["distance_cm"]) or item["distance_cm"] <= 0
                or isinstance(item["angle_deg"], bool) or not isinstance(item["angle_deg"], (int, float))
                or not math.isfinite(item["angle_deg"]) or not -90 <= item["angle_deg"] <= 90):
            raise ValueError("Condition distance/angle is invalid")
    run_id = f'pad_{phase}_{datetime.now(timezone.utc):%Y%m%dT%H%M%S}_{uuid.uuid4().hex[:8]}'
    count = 5 if phase == "pilot" else 20
    sources = sources or {attack: f"P01_{attack}_{phase}" for _, _, attack in GROUPS}
    if phase == "test":
        _, old_manifest = check_run(validation)
        prior_sources = {row["source_id"] for row in old_manifest if row["ground_truth"] == "SPOOF"}
        if any(sources[attack] in prior_sources for _, _, attack in GROUPS if attack != "NONE"):
            raise ValueError("Official attack source IDs must be separate from pilot/validation assets")
    manifest = []
    for group, truth, attack in GROUPS:
        source = sources[attack]
        if not isinstance(source, str) or not source.strip():
            raise ValueError("Each group needs an operator-provided source identifier")
        for index in range(count):
            manifest.append(dict(run_id=run_id, trial_id=f"{group}_P01_{index+1:03d}",
                                 person_id="P01", ground_truth=truth, attack_type=attack,
                                 **schedule[index % len(schedule)],
                                 display_device="operator_phone" if attack in ("PHONE_PHOTO", "REPLAY_VIDEO") else "NONE",
                                 source_id=source, phase=phase, duration_seconds=seconds, repeat_of="", notes=""))
    directory = Path(directory)
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    planned_config = {
        "schema_version": 2 if optimization_record else 1, "run_id": run_id, "phase": phase, "subjects": ["P01"],
        "planned_per_group": count, "duration_seconds": seconds,
        "fingerprint": current, "fingerprint_sha256": digest(current),
        "manifest_sha256": digest(manifest), "validation": freeze,
        "source_split_declaration": "Operator must use new test assets/sessions, never pilot/training material",
        "conditions": "Planned values, must be set physically before each trial; use notes for deviations",
    }
    if optimization_record is not None:
        planned_config['optimization'] = _normal(optimization_record)
    write_json(directory / "config.json", planned_config, exclusive=True)
    write_json(directory / "manifest.json", manifest, exclusive=True)
    append_csv(directory / "trials.csv", ALL_TRIAL_COLUMNS, [])
    append_csv(directory / "frame_predictions.csv", frame_columns(planned_config), [])
    return run_id


def freeze_pilot(directory, note):
    if not isinstance(note, str) or not note.strip():
        raise ValueError("Record an operator validation review note")
    with run_lock(directory):
        config, manifest = check_run(directory)
        if config["phase"] != "pilot":
            raise ValueError("Only a pilot run can be frozen")
        if (Path(directory) / "pending_trial.json").exists():
            raise ValueError("Recover the interrupted pending trial before validation")
        trials = validate_run_trials(config, manifest, load_trials(Path(directory) / "trials.csv"))
        completed = {row["trial_id"] for row in trials}
        if not all(row["trial_id"] in completed for row in manifest):
            raise ValueError(f"Attempt all {len(manifest)} planned pilot trials before validation; retain failures")
        # Validate complete frame evidence, sticky LIVE and the frozen final-frame
        # rule before accepting the operator's review. There is no accuracy gate.
        from evaluation.pad_report import report_run
        report_run(directory, plots=False)
        value = {"run_id": config["run_id"], "fingerprint_sha256": config["fingerprint_sha256"],
                 "trials_sha256": file_hash(Path(directory) / "trials.csv"),
                 "frames_sha256": file_hash(Path(directory) / "frame_predictions.csv"),
                 "manifest_sha256": config["manifest_sha256"],
                 "review_note": note, "review_time": datetime.now(timezone.utc).isoformat(),
                 "meaning": "Operator reviewed labels, logging and decision policy; not an accuracy pass"}
        write_json(Path(directory) / "freeze.json", value, exclusive=True)
        return value


def choose_trial(config, manifest, trials, trial_id=None, repeat_of=None):
    existing = {row["trial_id"]: row for row in trials}
    specs = {row["trial_id"]: row for row in manifest}
    if repeat_of:
        if repeat_of not in existing:
            raise ValueError("--repeat-of must reference a retained trial in this run")
        base = re.sub(r"_R[0-9]+$", "", repeat_of)
        if base not in specs:
            raise ValueError("Retry does not reference a planned trial")
        spec = dict(specs[base])
        suffix = 1
        while f"{base}_R{suffix:03d}" in existing:
            suffix += 1
        spec.update(trial_id=f"{base}_R{suffix:03d}", repeat_of=repeat_of)
        return spec
    if trial_id is None:
        trial_id = next((row["trial_id"] for row in manifest if row["trial_id"] not in existing), None)
    if trial_id not in specs:
        raise ValueError("No pending trial, or unknown --trial-id")
    if trial_id in existing:
        raise ValueError("Trial already exists; retain it and use --repeat-of")
    return dict(specs[trial_id])


def save_trial(directory, trial, frames):
    # Validate the complete CSV again before appending, including duplicate IDs.
    old = load_trials(Path(directory) / "trials.csv")
    config, manifest = check_run(directory, check_fingerprint=False)
    validate_run_trials(config, manifest, [*old, trial])
    frame_path = Path(directory) / "frame_predictions.csv"
    with frame_path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream, strict=True)
        if tuple(reader.fieldnames or ()) != tuple(frame_columns(config)):
            raise ValueError("Frame CSV header does not match the frozen decision profile")
        existing_frames = list(reader)
    # After a hard kill, this trial's frames may have been published before its
    # trial row. Replace that exact trial from the durable journal, never append
    # an incomplete prefix twice or discard samples from other trials.
    others = [row for row in existing_frames if row["trial_id"] != trial["trial_id"]]
    if any(row["run_id"] != trial["run_id"] or row["trial_id"] != trial["trial_id"] for row in frames):
        raise ValueError("Frame records do not belong to this trial")
    replace_csv(frame_path, frame_columns(config), [*others, *frames])
    replace_csv(Path(directory) / "trials.csv", ALL_TRIAL_COLUMNS, [*old, trial])
