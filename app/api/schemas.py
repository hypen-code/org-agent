"""Request/response models. Pydantic validates all input at the API boundary."""
from __future__ import annotations

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    thread_id: str | None = None


class ResumeRequest(BaseModel):
    thread_id: str
    decision: str = Field(description="approve / reject")


class FeedbackRequest(BaseModel):
    thread_id: str
    rating: int = Field(ge=-1, le=1, description="-1 down, 1 up")
    message_id: str = ""
    comment: str = Field("", max_length=2000)


class LoginResponse(BaseModel):
    identity: str
    role: str
    permissions: list[str]
    departments: list[str]
    access_level: int


class ThreadSummary(BaseModel):
    thread_id: str
    title: str | None = None
    summary: str | None = None
