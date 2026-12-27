from datetime import date, time
from typing import Literal

from pydantic import BaseModel, Field, HttpUrl


class SkillLinkCreate(BaseModel):
    skill_id: int
    proficiency_level: str = Field(default="Intermediate", max_length=50)


class SkillSuggestionCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    category: str | None = Field(default=None, max_length=80)


class ExchangeRequestCreate(BaseModel):
    receiver_id: int
    skill_offered_id: int
    skill_requested_id: int
    message: str | None = Field(default=None, max_length=2000)


class ExchangeRequestUpdate(BaseModel):
    status: str = Field(pattern="^(accepted|declined|rejected|cancelled|completed)$")


class SessionCreate(BaseModel):
    exchange_request_id: int
    session_date: date
    start_time: time
    end_time: time
    meeting_link: str | None = Field(default=None, max_length=2048)
    notes: str | None = Field(default=None, max_length=2000)
    topic: str | None = Field(default=None, max_length=200)
    exchange_mode: Literal["online", "in_person"] = "online"
    location: str | None = Field(default=None, max_length=1000)


class SessionUpdate(BaseModel):
    session_date: date | None = None
    start_time: time | None = None
    end_time: time | None = None
    meeting_link: str | None = Field(default=None, max_length=2048)
    notes: str | None = Field(default=None, max_length=2000)
    topic: str | None = Field(default=None, max_length=200)
    exchange_mode: Literal["online", "in_person"] | None = None
    location: str | None = Field(default=None, max_length=1000)


class AssessmentCreate(BaseModel):
    session_id: int
    skill_id: int
    before_score: int = Field(ge=0, le=100)
    after_score: int = Field(ge=0, le=100)
    goal_achieved: bool = False


class ReviewCreate(BaseModel):
    session_id: int
    reviewed_user_id: int
    communication: float = Field(ge=1, le=5)
    teaching_quality: float = Field(ge=1, le=5)
    helpfulness: float = Field(ge=1, le=5)
    feedback: str | None = Field(default=None, max_length=2000)


class MessageCreate(BaseModel):
    receiver_id: int
    content: str = Field(min_length=1, max_length=5000)


ProficiencyLevel = Literal["Beginner", "Intermediate", "Advanced", "Expert"]
LearningGoalStatus = Literal["active", "completed", "paused", "cancelled"]
LearningModeName = Literal["group", "individual", "teach"]
GroupPostType = Literal["experience", "tip", "resource", "problem", "solution"]
DayOfWeek = Literal["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


class LearningGoalCreate(BaseModel):
    skill_id: int
    current_proficiency: ProficiencyLevel
    target_proficiency: ProficiencyLevel
    target_date: date
    description: str | None = Field(default=None, max_length=2000)
    milestones: list[str] = Field(default_factory=list, max_length=20)


class LearningGoalUpdate(BaseModel):
    current_proficiency: ProficiencyLevel | None = None
    target_proficiency: ProficiencyLevel | None = None
    target_date: date | None = None
    description: str | None = Field(default=None, max_length=2000)
    status: LearningGoalStatus | None = None
    milestones: list[str] | None = Field(default=None, max_length=20)


class LearningGoalRead(BaseModel):
    id: int
    skill_id: int
    skill_name: str
    current_proficiency: ProficiencyLevel
    target_proficiency: ProficiencyLevel
    target_date: date
    description: str | None
    status: LearningGoalStatus
    progress_percentage: int
    milestones: list[str]


class LearningModeEntry(BaseModel):
    skill_id: int
    modes: list[LearningModeName] = Field(min_length=1, max_length=3)
    current_proficiency: ProficiencyLevel | None = None


class LearningModeUpdate(BaseModel):
    entries: list[LearningModeEntry] = Field(max_length=50)


class LearningGroupCreate(BaseModel):
    skill_id: int
    name: str = Field(min_length=3, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    level: str = Field(default="All levels", max_length=50)


class LearningGroupUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    level: str | None = Field(default=None, max_length=50)


class LearningGroupPostCreate(BaseModel):
    post_type: GroupPostType = "experience"
    title: str = Field(min_length=3, max_length=180)
    content: str = Field(min_length=2, max_length=5000)
    resource_url: str | None = Field(default=None, max_length=2048)


class LearningGroupPostUpdate(BaseModel):
    post_type: GroupPostType | None = None
    title: str | None = Field(default=None, min_length=3, max_length=180)
    content: str | None = Field(default=None, min_length=2, max_length=5000)
    resource_url: str | None = Field(default=None, max_length=2048)


class LearningGroupProgressUpdate(BaseModel):
    current_progress: int = Field(ge=0, le=100)


class LearningGroupSessionCreate(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    description: str | None = Field(default=None, max_length=2000)
    session_date: date
    start_time: time
    end_time: time
    meeting_link: str | None = Field(default=None, max_length=2048)


class LearningGroupSessionUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=180)
    description: str | None = Field(default=None, max_length=2000)
    session_date: date | None = None
    start_time: time | None = None
    end_time: time | None = None
    meeting_link: str | None = Field(default=None, max_length=2048)


class GroupAttendanceUpdate(BaseModel):
    attended: bool


class IndividualLearningRequestCreate(BaseModel):
    teacher_id: int
    skill_id: int
    message: str | None = Field(default=None, max_length=2000)


class LearningRequestDecision(BaseModel):
    status: Literal["accepted", "declined", "cancelled"]
    session_date: date | None = None
    start_time: time | None = None
    end_time: time | None = None
    meeting_link: str | None = Field(default=None, max_length=2048)


class UserReportCreate(BaseModel):
    reason: Literal["harassment", "spam", "inappropriate", "unsafe", "other"]
    details: str | None = Field(default=None, max_length=3000)


class AvailabilitySlot(BaseModel):
    day_of_week: DayOfWeek
    start_time: time
    end_time: time
    timezone: str | None = Field(default=None, max_length=80)


class AvailabilityUpdate(BaseModel):
    slots: list[AvailabilitySlot] = Field(max_length=28)


class ResourceCreate(BaseModel):
    title: str = Field(min_length=3, max_length=180)
    description: str | None = Field(default=None, max_length=3000)
    resource_type: Literal["documentation", "tutorial", "video", "notes", "reference", "link"] = "link"
    url: HttpUrl
    skill_id: int | None = None
    group_id: int | None = None


class ResourceUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=180)
    description: str | None = Field(default=None, max_length=3000)
    resource_type: Literal["documentation", "tutorial", "video", "notes", "reference", "link"] | None = None
    url: HttpUrl | None = None