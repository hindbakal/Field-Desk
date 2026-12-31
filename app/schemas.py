from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .models import Role, StoryStatus


class LoginIn(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    email: str
    role: Role


class TokenOut(BaseModel):
    token: str
    user: UserOut


class StoryIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(default="", max_length=50_000)
    place: str = Field(default="", max_length=200)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    language: str = "en"

    @field_validator("language")
    @classmethod
    def _lang(cls, value: str) -> str:
        if value not in ("en", "fr"):
            raise ValueError("language must be 'en' or 'fr'")
        return value


class StoryPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    body: str | None = Field(default=None, max_length=50_000)
    place: str | None = Field(default=None, max_length=200)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


class ActionIn(BaseModel):
    action: str
    note: str = Field(default="", max_length=2000)


class MediaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    kind: str
    mime_type: str
    original_name: str
    size_bytes: int
    caption: str
    url: str = ""


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    action: str
    from_status: str | None
    to_status: str
    note: str
    created_at: datetime
    actor_name: str = ""


class StoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    title: str
    body: str
    place: str
    latitude: float | None
    longitude: float | None
    language: str
    status: StoryStatus
    editor_note: str
    author: UserOut
    created_at: datetime
    updated_at: datetime
    published_at: datetime | None
    word_count: int = 0
    media: list[MediaOut] = []
    events: list[EventOut] = []
    missing: list[str] = []
