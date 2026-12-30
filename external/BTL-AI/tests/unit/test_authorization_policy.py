"""Authorization transitions and revocation using synthetic metadata only."""

from dataclasses import replace
import unittest

from src.auth import AuthorizationPolicy
from src.config import DEFAULT_AUTH_CONFIG, load_config
from src.core.types import FaceAnalysis, FaceDetection, FaceTrack, TrackIdentity, TrackLiveness


class AuthorizationPolicyTests(unittest.TestCase):
    def setUp(self):
        self.config = load_config(DEFAULT_AUTH_CONFIG)
        self.policy = AuthorizationPolicy(self.config)
        self.face = FaceDetection((10, 10, 100, 110), .99, blur_score=100)

    def analysis(self, timestamp=1000, *, track_id=1, epoch=0, identity="member_001", deadline=10000,
                 track=None, face=None, identity_state=None, live=None):
        face = self.face if face is None else face
        track = track if track is not None else FaceTrack(track_id, face.bbox, .99, "GOOD", (), timestamp, continuity_epoch=epoch)
        identity_state = identity_state if identity_state is not None else TrackIdentity(track_id, epoch, identity, .9, "MATCHED", 5)
        live = live if live is not None else TrackLiveness(track_id, epoch, "LIVE", "LIVE", .99, "PASSED", "",
                                                         "PAD_AND_CHALLENGE_PASSED", 7, 7, deadline)
        return FaceAnalysis((face,), (track,), (identity_state,), stage=4, liveness=(live,))

    def evaluate(self, frame=0, timestamp=1000, *, now=None, analysis=None, **kwargs):
        if analysis is None:
            analysis = self.analysis(timestamp, **kwargs)
        return self.policy.evaluate(frame, timestamp, analysis, now_ms=timestamp if now is None else now)

    def arm(self):
        self.evaluate()
        return self.evaluate(1, 1100)[0]

    def test_first_pass_is_verified_then_next_fresh_frame_arms_only_owner(self):
        [first] = self.evaluate()
        self.assertEqual((first.auth_status, first.can_control), ("VERIFIED", False))
        [second] = self.evaluate(1, 1100)
        self.assertEqual((second.auth_status, second.can_control, second.identity), ("ARMED", True, "member_001"))
        self.assertFalse(second.safe_stop_required)

    def test_matched_active_challenge_has_no_control(self):
        live = TrackLiveness(1, 0, passive_status="LIVE", live_score=.99,
                             challenge_status="ACTIVE", prompt="LEFT", step_index=1, total_steps=7)
        [result] = self.evaluate(live=live)
        self.assertEqual((result.auth_status, result.can_control), ("CHALLENGE", False))

    def test_default_unknown_identity_cannot_control(self):
        [result] = self.evaluate(identity="UNKNOWN")
        self.assertEqual((result.auth_status, result.identity, result.can_control), ("LOCKED", "UNKNOWN", False))

    def test_unknown_outsider_next_to_member_never_borrows_member_rights(self):
        for frame, timestamp in ((0, 1000), (1, 1100)):
            member = self.analysis(timestamp)
            outside_face = replace(self.face, bbox=(200, 10, 290, 110))
            outsider = self.analysis(timestamp, track_id=2, identity="UNKNOWN", face=outside_face)
            combined = replace(member, detections=member.detections + outsider.detections,
                               tracks=member.tracks + outsider.tracks, identities=member.identities + outsider.identities,
                               liveness=member.liveness + outsider.liveness)
            results = self.evaluate(frame, timestamp, analysis=combined)
        self.assertEqual([(item.track_id, item.can_control) for item in results], [(1, True), (2, False)])

    def test_same_identity_on_two_current_tracks_locks_both(self):
        self.arm()
        member = self.analysis(1200)
        duplicate = self.analysis(1200, track_id=2, face=replace(self.face, bbox=(200, 10, 290, 110)))
        combined = replace(member, detections=member.detections + duplicate.detections,
                           tracks=member.tracks + duplicate.tracks, identities=member.identities + duplicate.identities,
                           liveness=member.liveness + duplicate.liveness)
        results = self.evaluate(2, 1200, analysis=combined)
        self.assertTrue(all(item.auth_status == "LOCKED" and item.reason == "IDENTITY_COLLISION" for item in results))
        self.assertEqual([item.safe_stop_required for item in results], [True, False])

    def test_deadline_is_fixed_and_uses_earliest_source_or_session_bound(self):
        self.policy = AuthorizationPolicy(replace(self.config, authorization=replace(self.config.authorization, session_max_ms=1000)))
        [first] = self.evaluate()
        self.assertEqual(first.valid_until_ms, 2000)
        for frame, timestamp in enumerate((1400, 1800, 1999), 1):
            [result] = self.evaluate(frame, timestamp)
            self.assertEqual(result.valid_until_ms, 2000)
            self.assertTrue(result.can_control)
        [expired] = self.evaluate(4, 2000)
        self.assertEqual((expired.auth_status, expired.safe_stop_required), ("LOCKED", True))
        [blocked] = self.evaluate(5, 2100)
        self.assertEqual((blocked.reason, blocked.safe_stop_required), ("REAUTH_REQUIRED", False))
        [renewed] = self.evaluate(6, 2200, deadline=11000)
        self.assertEqual((renewed.auth_status, renewed.valid_until_ms), ("VERIFIED", 3200))

    def test_source_deadline_expires_at_now_after_inference(self):
        self.evaluate(deadline=1400)
        self.evaluate(1, 1100, deadline=1400)
        [result] = self.evaluate(2, 1200, now=1400, deadline=1400)
        self.assertEqual((result.reason, result.can_control, result.safe_stop_required), ("SOURCE_EXPIRED", False, True))

    def test_new_source_deadline_cannot_refresh_an_armed_session_in_place(self):
        self.arm()
        [result] = self.evaluate(2, 1200, deadline=11000)
        self.assertEqual((result.auth_status, result.can_control, result.safe_stop_required), ("VERIFIED", False, True))

    def test_quality_pad_identity_or_tracking_loss_revokes_and_blocks_old_pass(self):
        for change in ("quality", "quality_flag", "detection_flag", "pad", "identity", "stable", "score", "tracking"):
            with self.subTest(change=change):
                self.policy = AuthorizationPolicy(self.config)
                self.arm()
                analysis = self.analysis(1200)
                if change == "quality":
                    analysis = replace(analysis, tracks=(replace(analysis.tracks[0], quality_status="UNCERTAIN"),))
                elif change == "quality_flag":
                    analysis = replace(analysis, tracks=(replace(analysis.tracks[0], quality_reasons=("REAUTH_REQUIRED",)),))
                elif change == "detection_flag":
                    analysis = replace(analysis, detections=(replace(self.face, quality_reasons=("BLUR",)),))
                elif change == "pad":
                    analysis = replace(analysis, liveness=(replace(analysis.liveness[0], passive_status="UNCERTAIN"),))
                elif change == "identity":
                    analysis = replace(analysis, identities=(replace(analysis.identities[0], identity="UNKNOWN"),))
                elif change == "stable":
                    analysis = replace(analysis, identities=(replace(analysis.identities[0], stable_frames=4),))
                elif change == "score":
                    analysis = replace(analysis, identities=(replace(analysis.identities[0], score=.54),))
                else:
                    analysis = replace(analysis, tracks=(replace(analysis.tracks[0], tracking_status="AMBIGUOUS"),))
                [revoked] = self.evaluate(2, 1200, analysis=analysis)
                self.assertFalse(revoked.can_control)
                self.assertTrue(revoked.safe_stop_required)
                [old_pass] = self.evaluate(3, 1300)
                self.assertEqual((old_pass.auth_status, old_pass.reason, old_pass.safe_stop_required), ("LOCKED", "REAUTH_REQUIRED", False))
                [new_pass] = self.evaluate(4, 1400, deadline=11000)
                self.assertEqual((new_pass.auth_status, new_pass.can_control), ("VERIFIED", False))

    def test_missing_track_revokes_once_and_new_epoch_cannot_reuse_old_pass(self):
        self.arm()
        [revoked] = self.evaluate(2, 1200, analysis=FaceAnalysis((), (), stage=4))
        self.assertTrue(revoked.safe_stop_required)
        self.assertEqual(self.evaluate(3, 1300, analysis=FaceAnalysis((), (), stage=4)), ())
        [returned] = self.evaluate(4, 1400, epoch=1)
        self.assertEqual((returned.auth_status, returned.reason), ("LOCKED", "REAUTH_REQUIRED"))
        [new_challenge] = self.evaluate(5, 1500, epoch=1, deadline=11000)
        self.assertEqual(new_challenge.auth_status, "VERIFIED")

    def test_observation_gap_revokes_old_token_but_accepts_a_fresh_challenge(self):
        self.arm()
        [result] = self.evaluate(2, 1700)
        self.assertEqual((result.reason, result.safe_stop_required), ("REAUTH_REQUIRED", True))
        [fresh] = self.evaluate(3, 1800, deadline=11000)
        self.assertEqual((fresh.auth_status, fresh.can_control), ("VERIFIED", False))

    def test_fresh_challenge_after_gap_starts_verified_and_reports_old_safe_stop(self):
        self.arm()
        [fresh] = self.evaluate(2, 1700, deadline=11000)
        self.assertEqual((fresh.auth_status, fresh.can_control, fresh.safe_stop_required), ("VERIFIED", False, True))
        [armed] = self.evaluate(3, 1800, deadline=11000)
        self.assertEqual((armed.auth_status, armed.safe_stop_required), ("ARMED", False))

    def test_direct_epoch_change_reports_old_revocation_and_requires_new_source(self):
        self.arm()
        old, current = self.evaluate(2, 1200, epoch=1)
        self.assertEqual((old.continuity_epoch, old.safe_stop_required), (0, True))
        self.assertEqual((current.continuity_epoch, current.reason), (1, "REAUTH_REQUIRED"))
        [fresh] = self.evaluate(3, 1300, epoch=1, deadline=11000)
        self.assertEqual(fresh.auth_status, "VERIFIED")

    def test_registered_identity_switch_cannot_inherit_another_members_pass(self):
        self.config = replace(self.config, recognition=replace(
            self.config.recognition, allowed_member_ids=("member_001", "member_002"),
        ))
        self.policy = AuthorizationPolicy(self.config)
        self.arm()
        [changed] = self.evaluate(2, 1200, identity="member_002")
        self.assertEqual((changed.reason, changed.safe_stop_required), ("IDENTITY_CHANGED", True))
        [blocked] = self.evaluate(3, 1300, identity="member_002")
        self.assertEqual(blocked.reason, "REAUTH_REQUIRED")
        [fresh] = self.evaluate(4, 1400, identity="member_002", deadline=11000)
        self.assertEqual((fresh.identity, fresh.auth_status), ("member_002", "VERIFIED"))

    def test_missing_or_ambiguous_current_evidence_cannot_preserve_control(self):
        for field in ("identities", "liveness", "detections", "duplicate_detection", "stale_track"):
            with self.subTest(field=field):
                self.policy = AuthorizationPolicy(self.config)
                self.arm()
                analysis = self.analysis(1200)
                if field == "duplicate_detection":
                    analysis = replace(analysis, detections=analysis.detections * 2)
                elif field == "stale_track":
                    analysis = replace(analysis, tracks=(replace(analysis.tracks[0], last_seen_ms=1199),))
                else:
                    analysis = replace(analysis, **{field: ()})
                [result] = self.evaluate(2, 1200, analysis=analysis)
                self.assertEqual((result.auth_status, result.can_control, result.safe_stop_required), ("LOCKED", False, True))

    def test_good_flags_with_insufficient_track_or_detection_confidence_revoke(self):
        for field in ("tracks", "detections"):
            with self.subTest(field=field):
                self.policy = AuthorizationPolicy(self.config)
                self.arm()
                analysis = self.analysis(1200)
                evidence = replace(getattr(analysis, field)[0], confidence=.85)
                analysis = replace(analysis, **{field: (evidence,)})
                [revoked] = self.evaluate(2, 1200, analysis=analysis)
                self.assertEqual((revoked.reason, revoked.can_control, revoked.safe_stop_required), ("LOW_QUALITY", False, True))
                [old_pass] = self.evaluate(3, 1300)
                self.assertEqual(old_pass.reason, "REAUTH_REQUIRED")

    def test_lost_id_and_new_id_cannot_transfer_old_passed_source(self):
        self.arm()
        old, new = self.evaluate(2, 1200, track_id=2)
        self.assertEqual((old.track_id, old.reason, old.safe_stop_required), (1, "TRACK_LOST", True))
        self.assertEqual((new.track_id, new.reason, new.can_control), (2, "REAUTH_REQUIRED", False))

    def test_passed_requires_all_configured_steps_and_real_pad_score(self):
        for change in ({"step_index": 6}, {"total_steps": 9}, {"prompt": "CENTER"},
                       {"status": "UNCERTAIN"}, {"live_score": .89}, {"live_score": None},
                       {"valid_until_ms": None}, {"valid_until_ms": 20000}):
            with self.subTest(change=change):
                self.policy = AuthorizationPolicy(self.config)
                live = replace(self.analysis().liveness[0], **change)
                [result] = self.evaluate(live=live)
                self.assertEqual((result.auth_status, result.can_control), ("LOCKED", False))

    def test_structural_errors_revoke_all_and_preserve_one_safe_stop_for_finally(self):
        for change in ("duplicate_track", "duplicate_identity", "duplicate_liveness", "orphan", "nan", "boolscore", "bbox"):
            with self.subTest(change=change):
                self.policy = AuthorizationPolicy(self.config)
                self.arm()
                analysis = self.analysis(1200)
                if change == "duplicate_track":
                    analysis = replace(analysis, tracks=analysis.tracks * 2)
                elif change == "duplicate_identity":
                    analysis = replace(analysis, identities=analysis.identities * 2)
                elif change == "duplicate_liveness":
                    analysis = replace(analysis, liveness=analysis.liveness * 2)
                elif change == "orphan":
                    analysis = replace(analysis, identities=(replace(analysis.identities[0], track_id=99),))
                elif change == "nan":
                    analysis = replace(analysis, liveness=(replace(analysis.liveness[0], live_score=float("nan")),))
                elif change == "boolscore":
                    analysis = replace(analysis, liveness=(replace(analysis.liveness[0], live_score=True),))
                else:
                    analysis = replace(analysis, detections=(replace(self.face, bbox=(0, 0, float("inf"), 1)),))
                with self.assertRaises(ValueError):
                    self.evaluate(2, 1200, analysis=analysis)
                [revoked] = self.policy.revoke_all("CAMERA_CLOSED", now_ms=1300)
                self.assertEqual((revoked.auth_status, revoked.can_control, revoked.safe_stop_required), ("LOCKED", False, True))
                self.assertEqual(self.policy.revoke_all("CAMERA_CLOSED", now_ms=1300), ())
                [blocked] = self.evaluate(3, 1400)
                self.assertEqual(blocked.reason, "REAUTH_REQUIRED")

    def test_invalid_clocks_and_stale_inference_fail_closed_with_queued_revocation(self):
        for frame, timestamp, now in ((1, 1200, 1200), (2, 1100, 1200), (2, 1200, 1199),
                                      (2, 1200, 1701), (2, 1200, True), (2, 1200, 1099)):
            with self.subTest(frame=frame, timestamp=timestamp, now=now):
                self.policy = AuthorizationPolicy(self.config)
                self.arm()
                with self.assertRaises(ValueError):
                    self.evaluate(frame, timestamp, now=now)
                [revoked] = self.policy.revoke_all("CAMERA_FAILURE", now_ms=1800)
                self.assertTrue(revoked.safe_stop_required)

    def test_frame_age_boundary_is_allowed_but_clock_is_checked_after_inference(self):
        [first] = self.evaluate(now=1500)
        self.assertEqual(first.auth_status, "VERIFIED")
        [armed] = self.evaluate(1, 1100, now=1600)
        self.assertTrue(armed.can_control)

    def test_camera_final_revoke_is_once_only_and_old_evidence_cannot_rearm(self):
        self.arm()
        [result] = self.policy.revoke_all("CAMERA_CLOSED", now_ms=1200)
        self.assertEqual((result.reason, result.safe_stop_required), ("CAMERA_CLOSED", True))
        self.assertEqual(self.policy.revoke_all("CAMERA_CLOSED", now_ms=1200), ())
        [blocked] = self.evaluate(2, 1300)
        self.assertEqual(blocked.reason, "REAUTH_REQUIRED")

    def test_nonarmed_revocation_never_requests_safe_stop(self):
        self.evaluate()
        [result] = self.policy.revoke_all("STOPPED", now_ms=1100)
        self.assertFalse(result.safe_stop_required)

    def test_multiple_input_errors_do_not_drop_pending_safe_stop(self):
        self.arm()
        for invalid in (True, -1):
            with self.assertRaises(ValueError):
                self.evaluate(2, 1200, now=invalid)
        [revocation] = self.policy.revoke_all("FINALLY", now_ms=1300)
        self.assertTrue(revocation.safe_stop_required)
        self.assertEqual(self.policy.revoke_all("FINALLY", now_ms=1300), ())

    def test_invalid_final_revoke_clock_still_preserves_stop_for_valid_cleanup(self):
        self.arm()
        with self.assertRaises(ValueError):
            self.policy.revoke_all("FINALLY", now_ms=True)
        [revocation] = self.policy.revoke_all("FINALLY", now_ms=1300)
        self.assertTrue(revocation.safe_stop_required)
        self.assertEqual(self.policy.revoke_all("FINALLY", now_ms=1300), ())

    def test_unconsumed_error_revocation_blocks_even_a_fresh_challenge(self):
        self.arm()
        with self.assertRaises(ValueError):
            self.evaluate(2, 1200, now=True)
        with self.assertRaisesRegex(ValueError, "Pending revocations"):
            self.evaluate(2, 1300, deadline=11000)
        [revoked] = self.policy.revoke_all("FINALLY", now_ms=1400)
        self.assertTrue(revoked.safe_stop_required)
        [fresh] = self.evaluate(3, 1500, deadline=11000)
        self.assertEqual((fresh.auth_status, fresh.can_control), ("VERIFIED", False))

    def test_invalid_config_type_ranges_or_missing_dependencies_are_rejected(self):
        for config in (None, replace(self.config, stage=3), replace(self.config, authorization=None),
                       replace(self.config, face_detector=None),
                       replace(self.config, face_detector=replace(self.config.face_detector, min_quality_score=float("nan"))),
                       replace(self.config, face_detector=replace(self.config.face_detector, min_quality_score=True)),
                       replace(self.config, authorization=replace(self.config.authorization, max_frame_age_ms=True)),
                       replace(self.config, authorization=replace(self.config.authorization, max_frame_age_ms=501)),
                       replace(self.config, authorization=replace(self.config.authorization, session_max_ms=10001)),
                       replace(self.config, recognition=replace(self.config.recognition, stable_frames=0)),
                       replace(self.config, recognition=replace(self.config.recognition, match_margin=float("nan"))),
                       replace(self.config, pad=replace(self.config.pad, live_threshold=True)),
                       replace(self.config, challenge=replace(self.config.challenge, turns=0))):
            with self.subTest(config=type(config)), self.assertRaises(ValueError):
                AuthorizationPolicy(config)


if __name__ == "__main__":
    unittest.main()
