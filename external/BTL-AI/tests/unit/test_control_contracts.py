"""EXAMPLE_ONLY upstream pose and teacher byte fixtures; no hardware output."""
from dataclasses import replace
from pathlib import Path
import tempfile,unittest
from src.control.ownership import HandLink,resolve_owner,ActiveController
from src.control.transport import CommandMapper,MockTransport
from src.core.types import TrackAuthorization
from src.config import ROOT

class ControlContractsTest(unittest.TestCase):
    def link(self,key=(1,0)):
        return HandLink('handA',1,100,key,'EXAMPLE_ONLY_PERSON','poseA','left_wrist',.99,True)
    def auth(self,key=(1,0),name='xuan_huan'):
        return TrackAuthorization(*key,name,'ARMED','EXAMPLE_ONLY',1000,True)
    def test_explicit_link_only_and_ambiguous_wrong_epoch_rejected(self):
        c=ActiveController();a=[self.auth()];c.select(a,now_ms=100)
        o=resolve_owner([self.link()],hand_id='handA',frame_id=1,now_ms=100)
        self.assertTrue(c.accepts(o,a,now_ms=100))
        ambiguous=resolve_owner([self.link(),self.link((2,0))],hand_id='handA',frame_id=1,now_ms=100)
        self.assertFalse(c.accepts(ambiguous,a,now_ms=100))
        wrong=resolve_owner([self.link((1,1))],hand_id='handA',frame_id=1,now_ms=100)
        self.assertFalse(c.accepts(wrong,a,now_ms=100))
    def test_two_authorized_members_need_controller_choice_and_no_right_transfer(self):
        c=ActiveController();a=[self.auth(),self.auth((2,0),'anh_hao')]
        self.assertIsNone(c.select(a,now_ms=100));self.assertEqual(c.select(a,now_ms=100,requested_key=(2,0))[:2],(2,0))
        self.assertIsNone(c.select([],now_ms=101))
        self.assertIsNone(c.select(a,now_ms=1000))
    def test_stale_links_and_hand_without_pose_fail_closed(self):
        for link in (replace(self.link(),continuity_confirmed=False),replace(self.link(),wrist_id=''),replace(self.link(),frame_id=0)):
            self.assertIsNone(resolve_owner([link],hand_id='handA',frame_id=1,now_ms=100).owner_key)
        self.assertIsNone(resolve_owner([self.link()],hand_id='handA',frame_id=1,now_ms=601).owner_key)
    def test_missing_teacher_protocol_never_maps_command(self):
        m=CommandMapper(ROOT/'config/teacher_protocol.yaml')
        self.assertEqual(m.map('EXAMPLE_ONLY',owner_token=(1,0,'xuan_huan',1000),ownership_allowed=True).reason,'NOT_CONFIGURED')
    def test_duplicate_identity_and_boolean_confidence_never_grant_owner(self):
        c=ActiveController()
        self.assertIsNone(c.select([self.auth(),self.auth((2,0))],now_ms=100,requested_key=(1,0)))
        link=replace(self.link(),association_confidence=True)
        self.assertIsNone(resolve_owner([link],hand_id='handA',frame_id=1,now_ms=100).owner_key)
    def test_reviewed_fixture_mock_bytes_and_expiration(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);proto=p/'example.yaml'
            proto.write_text('status: CONFIGURED\ngestures: {EXAMPLE_ONLY: DEMO}\ncommands: {DEMO: [18, 52]}\n')
            token=(1,0,'xuan_huan',1000);m=CommandMapper(proto)
            command=m.map('EXAMPLE_ONLY',owner_token=token,ownership_allowed=True)
            out=MockTransport(p/'mock.jsonl')
            try:
                self.assertTrue(out.send(command,current_owner_token=token,now_ms=100))
                self.assertFalse(out.send(command,current_owner_token=token,now_ms=1000))
                self.assertFalse(out.send(command,current_owner_token=(2,0,'anh_hao',1000),now_ms=100))
                self.assertEqual(command.payload,bytes((18,52)))
            finally:out.close()
