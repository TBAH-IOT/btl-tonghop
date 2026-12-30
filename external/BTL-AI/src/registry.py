"""Stable group IDs. Legacy template ownership is intentionally unassigned."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Member:
    member_id: str
    display_name: str
    can_authenticate: bool = True

MEMBERS = (
    Member('xuan_huan','Xuân Huấn'), Member('anh_hao','Anh Hào'),
    Member('van_hoang','Văn Hoàng'), Member('nhat_trung','Nhật Trung'),
    Member('member_001','Legacy member_001 — owner unconfirmed'),
)
TEAM_IDS = tuple(m.member_id for m in MEMBERS if m.member_id != 'member_001')
ALLOWED_IDS = tuple(m.member_id for m in MEMBERS)
