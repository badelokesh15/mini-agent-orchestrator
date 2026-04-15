"""
Domain models for the Mini Agent Orchestrator.

The core abstraction is a TaskStep — a unit of work the planner emits.
Steps form a linear DAG (each step depends on the previous one succeeding).
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Task / Step models
# ---------------------------------------------------------------------------

class StepStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"


class TaskStep(BaseModel):
    """A single action the orchestrator must execute."""
    id: int
    tool: str                          # e.g. "cancel_order", "send_email"
    args: dict[str, Any] = Field(default_factory=dict)
    depends_on: int | None = None      # id of the step that must succeed first
    status: StepStatus = StepStatus.PENDING
    result: str | None = None


class Plan(BaseModel):
    """The output of the Planner — an ordered list of steps."""
    intent_summary: str
    steps: list[TaskStep]


# ---------------------------------------------------------------------------
# API request / response
# ---------------------------------------------------------------------------

class AgentRequest(BaseModel):
    """Incoming user request."""
    message: str = Field(
        ...,
        min_length=1,
        examples=["Cancel my order #9921 and email me the confirmation at user@example.com."],
    )


class AgentResponse(BaseModel):
    """Final response returned to the caller."""
    success: bool
    intent_summary: str
    steps: list[TaskStep]
    message: str
