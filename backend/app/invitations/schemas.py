from datetime import date as Date
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

InvitationStatus = Literal["open", "locked", "completed", "cancelled"]


class InvitationCreate(BaseModel):
    reservation_id: int
    title: str = Field(min_length=1, max_length=50)
    max_players: int = Field(ge=2, le=20)  # 含發起人（BR-03）
    min_level_id: int
    max_level_id: int


class VenueRef(BaseModel):
    id: int
    name: str


class SlotInfo(BaseModel):
    date: Date
    start_time: str
    end_time: str


class LevelRef(BaseModel):
    id: int
    name: str


class HostRef(BaseModel):
    nickname: str


class InvitationSummary(BaseModel):
    id: int
    title: str
    status: InvitationStatus
    venue: VenueRef
    court_no: str
    slot: SlotInfo
    max_players: int
    current_count: int
    min_level: LevelRef
    max_level: LevelRef
    settle_at: datetime
    total_fee: int
    per_person_fee: int
    host: HostRef


class Participant(BaseModel):
    """其他人只看得到暱稱與分級（NFR-06）；查看者是發起人時另外附 user_id、出席與付款狀態（docs/04 5.5，S-10 用）。"""
    nickname: str
    level: str | None
    is_host: bool
    user_id: int | None = None
    attend_status: Literal["registered", "attended", "no_show"] | None = None
    pay_status: Literal["unpaid", "paid"] | None = None


class InvitationDetail(InvitationSummary):
    participants: list[Participant]
    my_status: Literal["not_joined", "joined", "host"]


class JoinOut(BaseModel):
    id: int
    current_count: int
    per_person_fee: int
    my_status: Literal["joined"]


class AttendanceMark(BaseModel):
    user_id: int
    result: Literal["attended", "no_show"]


class AttendanceIn(BaseModel):
    marks: list[AttendanceMark]  # 必須涵蓋除發起人之外的所有參加者


class PenaltyOut(BaseModel):
    user_id: int
    type: str
    points: int


class AttendanceOut(BaseModel):
    status: Literal["completed"]
    penalties: list[PenaltyOut]


class ParticipantPayIn(BaseModel):
    pay_status: Literal["unpaid", "paid"]


class ParticipantPayOut(BaseModel):
    invitation_id: int
    user_id: int
    pay_status: Literal["unpaid", "paid"]


class SettleOut(BaseModel):
    id: int
    status: Literal["locked"]
    locked_headcount: int
    locked_at: datetime
    per_person_fee: int
