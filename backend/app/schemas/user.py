from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, field_validator


class UserBase(BaseModel):
    name: str | None = None
    email: EmailStr | None = None
    bio: str | None = None
    location: str | None = None
    preferred_language: str | None = None
    skill_level: str | None = None
    profile_picture: str | None = None
    department: str | None = None
    year_of_study: str | None = None
    preferred_communication: str | None = None

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip().lower()
        return value


class UserCreate(UserBase):
    name: str
    email: EmailStr
    password: str


class UserUpdate(UserBase):
    password: str | None = None


class UserPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: EmailStr
    bio: str | None = None
    location: str | None = None
    preferred_language: str | None = None
    skill_level: str | None = None
    profile_picture: str | None = None
    department: str | None = None
    year_of_study: str | None = None
    preferred_communication: str | None = None
    rating: float = 0.0
    total_sessions: int = 0
    completed_sessions: int = 0
    is_active: bool = True


class UserProfile(UserPublic):
    pass
