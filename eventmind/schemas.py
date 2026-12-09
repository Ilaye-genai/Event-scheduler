"""Input and structured-output schemas shared by the API and agents."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .config import local_today

Deliverable = Literal["schedule", "budget", "checklist"]
EventFormat = Literal["in_person", "virtual", "hybrid", "undecided"]


class EventRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, populate_by_name=True)

    event_type: str = Field(min_length=2, max_length=80)
    event_date: date = Field(alias="date")
    budget: Decimal = Field(gt=0, max_digits=15, decimal_places=2)
    currency: str = Field(default="NGN", pattern=r"^[A-Z]{3}$")
    guests: int = Field(gt=0, le=100_000)
    location: str | None = Field(default=None, max_length=120)
    event_format: EventFormat = "in_person"
    notes: str | None = Field(default=None, max_length=1_200)

    @field_validator("event_type")
    @classmethod
    def event_type_not_blank(cls, value: str) -> str:
        if len(value.strip()) < 2:
            raise ValueError("Enter an event type with at least 2 characters.")
        return value.strip()

    @field_validator("event_date")
    @classmethod
    def event_date_must_be_future(cls, value: date) -> date:
        if value <= local_today():
            raise ValueError("Choose a date after today.")
        return value

    @field_validator("budget")
    @classmethod
    def budget_must_be_at_least_one_minor_unit(cls, value: Decimal) -> Decimal:
        if value < Decimal("1.00"):
            raise ValueError("Budget must be at least 1.00 in the selected currency.")
        return value

    @field_validator("location", "notes")
    @classmethod
    def empty_optional_text_becomes_none(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None


class ScheduleItemDraft(BaseModel):
    day_offset: int = Field(description="Days relative to the event date; negative is before, zero is event day, positive is after.")
    time: str = Field(min_length=1, max_length=40, description="Suggested time, or 'All day' for a milestone.")
    title: str = Field(min_length=2, max_length=120)
    details: str = Field(min_length=2, max_length=500)
    owner: str = Field(min_length=2, max_length=100, description="A role or person responsible.")


class ScheduleDraft(BaseModel):
    items: list[ScheduleItemDraft] = Field(min_length=1, max_length=30)


class BudgetLineDraft(BaseModel):
    category: str = Field(min_length=2, max_length=80)
    share_percent: float = Field(gt=0, le=100, description="Proposed share of the full budget, as a percentage.")
    notes: str = Field(min_length=2, max_length=300)


class BudgetDraft(BaseModel):
    lines: list[BudgetLineDraft] = Field(min_length=3, max_length=12)


class ChecklistItemDraft(BaseModel):
    task: str = Field(min_length=2, max_length=180)
    due_offset_days: int = Field(description="Days relative to the event date; must be zero or negative.")
    priority: Literal["high", "medium", "low"]
    category: str = Field(min_length=2, max_length=70)
    details: str = Field(default="", max_length=300)


class ChecklistDraft(BaseModel):
    items: list[ChecklistItemDraft] = Field(min_length=1, max_length=40)


class Task(BaseModel):
    deliverable: Deliverable
    instructions: str = Field(min_length=10, max_length=1_200)


class MastermindPlan(BaseModel):
    summary: str = Field(min_length=10, max_length=400)
    assumptions: list[str] = Field(default_factory=list, max_length=10)
    risks_to_watch: list[str] = Field(default_factory=list, max_length=10)
    tasks: list[Task] = Field(min_length=3, max_length=3)


class Review(BaseModel):
    approved: bool
    issues: list[str] = Field(default_factory=list, max_length=12)


OUTPUT_SCHEMAS = {
    "schedule": ScheduleDraft,
    "budget": BudgetDraft,
    "checklist": ChecklistDraft,
}

DELIVERABLES: tuple[Deliverable, ...] = ("schedule", "budget", "checklist")
