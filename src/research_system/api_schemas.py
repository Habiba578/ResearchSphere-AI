"""Pydantic request and response schemas for the FastAPI application."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ResearchRequest(BaseModel):
    """Request to start a new research workflow."""

    model_config = ConfigDict(str_strip_whitespace=True)

    topic: str = Field(min_length=3, max_length=500)
    instructions: str = Field(default="", max_length=5000)


class ResumeRequest(BaseModel):
    """Human decision to resume a paused workflow."""

    model_config = ConfigDict(str_strip_whitespace=True)

    decision: Literal["approve", "reject"]
    feedback: str = Field(default="", max_length=5000)


class ResearchResponse(BaseModel):
    """Current state and approval information for a research run."""

    thread_id: str
    state: dict[str, Any]
    pending_interrupt: dict[str, Any] | None = None
    waiting_for_review: bool = False


class HistoryItem(BaseModel):
    """A previous research session."""

    model_config = ConfigDict(extra="ignore")

    thread_id: str
    topic: str
    status: str
    created_at: str
    updated_at: str
    has_final: bool = False


class HistoryResponse(BaseModel):
    """List of previous research sessions."""

    items: list[HistoryItem]
    total: int


class HealthResponse(BaseModel):
    """Basic API health information."""

    status: Literal["ok"] = "ok"
    service: str = "LangGraph Research API"
