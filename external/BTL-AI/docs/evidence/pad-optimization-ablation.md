# Offline pilot PAD temporal ablation

**PILOT_VALIDATION_OFFLINE_ABLATION**

Existing pilot predictions only; no new camera trial, PAD inference or official test.

No automatic best-policy selection. Parameters are validation candidates; ground truth never enters the decision engine.

Run `pad_pilot_20261104T005607_7abe7672`; retained attempts 22; planned IDs attempted 20/20.

## all_attempts

| Policy | Trials / binary / non-response | APCER print | APCER phone | APCER replay | BPCER | Attack accept | Bona fide denial | APNRR | BPNRR |
|---|---|---|---|---|---|---|---|---|---|
| last_frame_v1 | 22 / 12 / 10 | 0.00% (0/2) | 0.00% (0/4) | 0.00% (0/3) | 0.00% (0/3) | 0.00% (0/16) | 33.33% (2/6) | 43.75% (7/16) | 50.00% (3/6) |
| strict_fresh | 22 / 7 / 15 | 0.00% (0/1) | 0.00% (0/3) | 0.00% (0/1) | 0.00% (0/2) | 0.00% (0/16) | 50.00% (3/6) | 68.75% (11/16) | 66.67% (4/6) |
| strict_hold | 22 / 7 / 15 | 0.00% (0/1) | 0.00% (0/3) | 0.00% (0/1) | 0.00% (0/2) | 0.00% (0/16) | 50.00% (3/6) | 68.75% (11/16) | 66.67% (4/6) |
| rolling_hold | 22 / 8 / 14 | 0.00% (0/1) | 0.00% (0/3) | 0.00% (0/1) | 0.00% (0/3) | 0.00% (0/16) | 50.00% (3/6) | 68.75% (11/16) | 50.00% (3/6) |
| rolling_negative_latch | 22 / 13 / 9 | 0.00% (0/2) | 0.00% (0/4) | 0.00% (0/4) | 0.00% (0/3) | 0.00% (0/16) | 50.00% (3/6) | 37.50% (6/16) | 50.00% (3/6) |
## planned_only

| Policy | Trials / binary / non-response | APCER print | APCER phone | APCER replay | BPCER | Attack accept | Bona fide denial | APNRR | BPNRR |
|---|---|---|---|---|---|---|---|---|---|
| last_frame_v1 | 20 / 11 / 9 | 0.00% (0/2) | 0.00% (0/4) | 0.00% (0/2) | 0.00% (0/3) | 0.00% (0/15) | 40.00% (2/5) | 46.67% (7/15) | 40.00% (2/5) |
| strict_fresh | 20 / 6 / 14 | 0.00% (0/1) | 0.00% (0/3) | N/A | 0.00% (0/2) | 0.00% (0/15) | 40.00% (2/5) | 73.33% (11/15) | 60.00% (3/5) |
| strict_hold | 20 / 6 / 14 | 0.00% (0/1) | 0.00% (0/3) | N/A | 0.00% (0/2) | 0.00% (0/15) | 40.00% (2/5) | 73.33% (11/15) | 60.00% (3/5) |
| rolling_hold | 20 / 7 / 13 | 0.00% (0/1) | 0.00% (0/3) | N/A | 0.00% (0/3) | 0.00% (0/15) | 40.00% (2/5) | 73.33% (11/15) | 40.00% (2/5) |
| rolling_negative_latch | 20 / 12 / 8 | 0.00% (0/2) | 0.00% (0/4) | 0.00% (0/3) | 0.00% (0/3) | 0.00% (0/15) | 40.00% (2/5) | 40.00% (6/15) | 40.00% (2/5) |

Binary APCER/BPCER exclude UNKNOWN/NO_FACE/ERROR; availability and sticky acceptance are separate.
Full confusion/counts/denominators and candidate parameters are in [numeric ablation evidence](pad-optimization-ablation.json). FPS/latency of the new pipeline is NOT_EVALUABLE.

## Decision-only local replay benchmark

perf_counter_ns around update only, excluding model/camera/construction/CSV/I/O; not deployment pipeline latency.

| Policy | Update calls | Mean ms | p50 ms | p95 ms | p99 ms |
|---|---:|---:|---:|---:|---:|
| strict_fresh | 3377 | 0.009415 | 0.008422 | 0.015038 | 0.024734 |
| strict_hold | 3377 | 0.010718 | 0.009912 | 0.018475 | 0.030355 |
| rolling_hold | 3377 | 0.011766 | 0.011173 | 0.016683 | 0.028644 |
| rolling_negative_latch | 3377 | 0.010834 | 0.010603 | 0.016142 | 0.028370 |

## Changed final decisions

| Policy | Trial | Source final | New final | New sticky LIVE | Reason |
|---|---|---|---|---|---|
| strict_fresh | T01_P01_002_R001 | UNKNOWN | UNKNOWN | False | CONFLICTING_PAD_EVIDENCE |
| strict_fresh | T01_P01_005 | LIVE | UNKNOWN | True | LIVE_STABILIZING |
| strict_fresh | T02_P01_004 | SPOOF | UNKNOWN | False | SPOOF_STABILIZING |
| strict_fresh | T03_P01_003 | SPOOF | UNKNOWN | False | SPOOF_STABILIZING |
| strict_fresh | T04_P01_002 | SPOOF | UNKNOWN | False | SPOOF_STABILIZING |
| strict_fresh | T04_P01_003 | SPOOF | UNKNOWN | False | SPOOF_STABILIZING |
| strict_hold | T01_P01_002_R001 | UNKNOWN | UNKNOWN | False | CONFLICTING_PAD_EVIDENCE |
| strict_hold | T01_P01_005 | LIVE | UNKNOWN | True | LIVE_STABILIZING |
| strict_hold | T02_P01_004 | SPOOF | UNKNOWN | False | SPOOF_STABILIZING |
| strict_hold | T03_P01_003 | SPOOF | UNKNOWN | False | SPOOF_STABILIZING |
| strict_hold | T04_P01_002 | SPOOF | UNKNOWN | False | SPOOF_STABILIZING |
| strict_hold | T04_P01_003 | SPOOF | UNKNOWN | False | SPOOF_STABILIZING |
| rolling_hold | T01_P01_002_R001 | UNKNOWN | UNKNOWN | False | CONFLICTING_PAD_EVIDENCE |
| rolling_hold | T02_P01_004 | SPOOF | UNKNOWN | False | SPOOF_STABILIZING |
| rolling_hold | T03_P01_003 | SPOOF | UNKNOWN | False | SPOOF_STABILIZING |
| rolling_hold | T04_P01_002 | SPOOF | UNKNOWN | False | SPOOF_STABILIZING |
| rolling_hold | T04_P01_003 | SPOOF | UNKNOWN | False | SPOOF_STABILIZING |
| rolling_negative_latch | T01_P01_002_R001 | UNKNOWN | UNKNOWN | False | CONFLICTING_PAD_EVIDENCE |
| rolling_negative_latch | T04_P01_004 | UNKNOWN | SPOOF | False | SUSTAINED_NEGATIVE_TRIAL_EVIDENCE |

## Not evaluable from the old pilot

- adaptive_quality: NOT_EVALUABLE: missing raw frames, detector quality subreasons/confidence/blur
- crop_geometry: NOT_EVALUABLE: missing raw frames and bbox/context geometry
- track_continuity: NOT_EVALUABLE: no bbox, track ID or continuity epoch
- new_inference_fps_latency: NOT_EVALUABLE: CSV replay does not run camera/detector/PAD

## Scope and provenance

- scope: Validation selection only; official test still NOT_EVALUATED; no automatic best-policy selection
- causality: Temporal engine receives only predictions observed so far, never ground truth/attack/trial identity
- sticky: New-policy LIVE computed at each causal prefix, retained through later UNKNOWN/ERROR
- clock: Logged acquisition timestamps; finish at last observation, no invented inference-arrival/deadline clock
- continuity: track_key=None, unverified solo-sequence proxy; actual person continuity cannot be checked
- input_pixels: No images opened, generated or saved; unscored frames remain unscored
- quality: Scored baseline frame implies GOOD baseline gate; unscored quality_good remains unknown
- errors: Original ERROR and multi-face contamination retained; trials/retries never discarded
- metrics: All attempts and planned-only separately, same trial-level denominators as baseline
- compute_benchmark: perf_counter_ns around each replay update/finish, excluding construction/CSV/I/O; decision-only local microbenchmark, not end-to-end FPS
- generalization: P01 repeated validation data, not independent accuracy or resolution of old 104-LIVE replay

Original code commit: `f4840f0f0be7752d55944ede22a59d3b3cf344e3`; source/config/CSV and new replay source hashes in [numeric ablation evidence](pad-optimization-ablation.json).
Original CSVs and pilot reports remain unchanged. Stage3 PNGs were selected only after baseline scoring and cannot measure quality-recovery coverage.
