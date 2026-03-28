from pydantic import BaseModel
from datetime import datetime
from app.models.lead import SeniorityLevel


class LeadResponse(BaseModel):
    id: int
    first_name: str | None
    last_name: str | None
    full_name: str | None
    job_title: str | None
    seniority_level: SeniorityLevel
    company_name: str | None
    company_domain: str | None
    company_industry: str | None
    company_size: str | None
    email: str | None
    phone: str | None
    linkedin_url: str | None
    geography: str | None
    enrichment_data: dict | None
    confidence_score: float | None
    created_at: datetime

    model_config = {"from_attributes": True}


class LeadPreviewResponse(BaseModel):
    items: list[LeadResponse]
    total: int
    preview_count: int
