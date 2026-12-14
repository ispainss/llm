from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


Priority = Literal["low", "normal", "high", "urgent"]
WorkOrderStatus = Literal["draft", "pending", "in_progress", "completed", "cancelled"]


class TextRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    text: str = Field(min_length=3, max_length=2000)


class ReportCreate(TextRequest):
    event_code: str | None = None
    priority: Priority | None = None


class DraftRequest(TextRequest):
    related_report_id: int | None = Field(default=None, gt=0)
    priority: Priority | None = None


class DraftFields(DraftRequest):
    title: str = Field(min_length=2, max_length=160)
    summary: str = Field(min_length=2, max_length=6000)
    generation_provider: str = Field(default="template", min_length=1, max_length=80)


class WorkOrderCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    report_id: int = Field(gt=0)
    related_report_id: int | None = Field(default=None, gt=0)
    title: str = Field(min_length=2, max_length=160)
    summary: str = Field(min_length=2, max_length=6000)
    generation_provider: str = Field(default="template", min_length=1, max_length=80)
    priority: Priority | None = None


class WorkOrderStatusUpdate(BaseModel):
    status: WorkOrderStatus


class ReportOut(BaseModel):
    id: int
    event_code: str | None
    raw_text: str
    building: str | None
    floor: str | None
    area: str | None
    device: str | None
    issue: str | None
    priority: Priority
    status: str
    created_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class WorkOrderOut(BaseModel):
    id: int
    report_id: int
    related_report_id: int | None
    title: str
    summary: str
    status: str
    generation_provider: str
    priority: Priority
    created_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)
