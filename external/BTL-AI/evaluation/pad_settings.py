"""Versioned, explicit validation profiles; never alter the original AI config."""

from dataclasses import asdict, fields
import hashlib
from pathlib import Path

import yaml

from src.vision.adaptive_quality import AdaptiveQualityConfig, validate_quality_options
from src.vision.face_detector import VisionError
from src.vision.temporal_decision import TemporalConfig


def load_optimization(path, profile):
    path=Path(path).resolve()
    if not isinstance(profile,str) or not profile:
        raise ValueError("Select an explicit optimization profile")
    raw=path.read_bytes()
    try:
        config=yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid optimization configuration: {exc}") from exc
    if not isinstance(config,dict) or set(config)!={'schema_version','profiles'} or type(config['schema_version']) is not int or config['schema_version']!=1:
        raise ValueError("Optimization settings require schema_version: 1 and profiles")
    if not isinstance(config['profiles'],dict) or profile not in config['profiles']:
        raise ValueError(f"Unknown optimization profile: {profile}")
    selected=config['profiles'][profile]
    if not isinstance(selected,dict) or set(selected)!={'decision_policy','quality','temporal','tracking'}:
        raise ValueError("A profile needs decision_policy, quality, temporal, tracking")
    if type(selected['tracking']) is not bool:
        raise ValueError("tracking must be boolean")
    quality=selected['quality']
    if not isinstance(quality,dict) or set(quality)!={f.name for f in fields(AdaptiveQualityConfig)}:
        raise ValueError("Quality settings must contain exactly the declared parameters")
    quality=dict(quality)
    if not isinstance(quality['retry_scales'],list):
        raise ValueError("retry_scales must be a YAML list")
    quality['retry_scales']=tuple(quality['retry_scales'])
    try:
        quality=asdict(validate_quality_options(AdaptiveQualityConfig(**quality)))
    except (ValueError, VisionError) as exc:
        raise ValueError(f"Invalid quality settings: {exc}") from exc
    # The frozen record uses the same JSON-compatible representation in memory,
    # config.json, CSV diagnostics and the current fingerprint comparison.
    quality['retry_scales']=list(quality['retry_scales'])
    temporal=selected['temporal']
    policy=selected['decision_policy']
    if policy not in ('last_frame_v1','temporal_v2'):
        raise ValueError("Unknown decision_policy")
    if policy=='temporal_v2':
        if not selected['tracking']:
            raise ValueError("Live temporal profiles require current track continuity")
        if not isinstance(temporal,dict) or set(temporal)!={f.name for f in fields(TemporalConfig)}:
            raise ValueError("Temporal settings must contain exactly the declared parameters")
        temporal=asdict(TemporalConfig(**temporal))
    elif temporal is not None:
        raise ValueError("last_frame_v1 must not silently apply temporal settings")
    return {'path':str(path),'sha256':hashlib.sha256(raw).hexdigest(),'profile':profile,
            'settings':{'profile':profile,'decision_policy':policy,'quality':quality,
                        'temporal':temporal,'tracking':selected['tracking']}}
