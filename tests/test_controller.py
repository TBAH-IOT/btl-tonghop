from helpers import face, person
from tonghop.controller import AuthSession, DemoSession
from tonghop.linking import FaceBox, link_faces


def run(session, now, faces, persons):
    links = link_faces([FaceBox(f.key, f.bbox) for f in faces], persons)
    return session.update(now, faces, links, persons)


def test_verified_member_gets_control_and_keeps_it_through_short_face_gaps():
    session = AuthSession(reverify_ms=2500, person_gap_ms=400)
    a = person(1, center_x=0.5)
    grant = run(session, 0, [face(center=(0.5, 0.25))], [a])
    assert grant.status == "granted" and grant.identity == "xuan_huan" and grant.person is a
    pending = face(center=(0.5, 0.25), label="PENDING", eligible=False)
    assert run(session, 1000, [pending], [a]).status == "granted"
    assert run(session, 2400, [], [a]).status == "granted"
    late = run(session, 2600, [], [a])
    assert late.status == "none" and late.reason == "face_not_reverified"


def test_spoof_or_nonmember_on_the_controller_revokes_at_once():
    for label in ("SPOOF", "FALSE"):
        session = AuthSession()
        a = person(1, center_x=0.5)
        assert run(session, 0, [face(center=(0.5, 0.25))], [a]).status == "granted"
        bad = face(center=(0.5, 0.25), label=label, identity="UNKNOWN")
        grant = run(session, 100, [bad], [a])
        assert grant.status == "none" and grant.reason == "face_rejected"


def test_outsider_never_gets_control():
    session = AuthSession()
    outsider = face(center=(0.5, 0.25), label="FALSE", identity="UNKNOWN")
    assert run(session, 0, [outsider], [person(1, center_x=0.5)]).status == "none"


def test_control_is_bound_to_the_body_not_transferred():
    session = AuthSession(person_gap_ms=400)
    a, b = person(1, center_x=0.3), person(2, center_x=0.75)
    member = face(key=(1, 0), center=(0.3, 0.25))
    outsider = face(key=(2, 0), center=(0.75, 0.25), label="FALSE", identity="UNKNOWN")
    assert run(session, 0, [member, outsider], [a, b]).person is a
    assert run(session, 100, [outsider], [b]).status == "grace"
    gone = run(session, 600, [outsider], [b])
    assert gone.status == "none" and gone.reason == "person_lost"


def test_first_holder_stays_when_a_second_member_appears():
    session = AuthSession()
    a, b = person(1, center_x=0.3), person(2, center_x=0.75)
    first = face(key=(1, 0), center=(0.3, 0.25), identity="xuan_huan")
    second = face(key=(2, 0), center=(0.75, 0.25), identity="anh_hao", size=0.09)
    assert run(session, 0, [first], [a, b]).identity == "xuan_huan"
    assert run(session, 100, [first, second], [a, b]).identity == "xuan_huan"


def test_preferred_member_and_largest_face_rules():
    a, b = person(1, center_x=0.3), person(2, center_x=0.75)
    small = face(key=(1, 0), center=(0.3, 0.25), identity="xuan_huan")
    large = face(key=(2, 0), center=(0.75, 0.25), identity="anh_hao", size=0.09)
    assert run(AuthSession(), 0, [small, large], [a, b]).identity == "anh_hao"
    assert run(AuthSession(preferred_member="xuan_huan"), 0, [small, large], [a, b]).identity == "xuan_huan"


def test_verified_face_without_body_is_not_enough():
    session = AuthSession()
    grant = run(session, 0, [face(center=(0.5, 0.25))], [])
    assert grant.status == "none" and grant.reason == "verified_face_not_linked_to_person"


def test_challenge_session_has_a_hard_limit():
    session = AuthSession(reverify_ms=None, max_session_ms=1000)
    a = person(1, center_x=0.5)
    assert run(session, 0, [face(center=(0.5, 0.25))], [a]).status == "granted"
    assert run(session, 900, [], [a]).status == "granted"
    assert run(session, 1100, [], [a]).reason == "session_expired"


def test_demo_session_picks_largest_person_and_sticks():
    session = DemoSession()
    near, far = person(1, center_x=0.3, size=0.14), person(2, center_x=0.75, size=0.08)
    assert session.update(0, (), {}, [far, near]).person is near
    assert session.update(50, (), {}, [far, near]).person is near
    assert session.update(100, (), {}, []).status == "grace"
    assert session.update(900, (), {}, []).status == "none"
