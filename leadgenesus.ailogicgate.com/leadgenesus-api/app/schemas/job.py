from pydantic import BaseModel
from datetime import datetime
from app.models.job import JobStatus


class CreateJobRequest(BaseModel):
    category: str
    domain: str
    geography: str
    title: str | None = None


class JobResponse(BaseModel):
    id: int
    title: str | None
    category: str
    domain: str
    geography: str
    status: JobStatus
    credits_cost: int
    total_leads: int | None
    error_message: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class JobListResponse(BaseModel):
    items: list[JobResponse]
    total: int
    page: int
    page_size: int
