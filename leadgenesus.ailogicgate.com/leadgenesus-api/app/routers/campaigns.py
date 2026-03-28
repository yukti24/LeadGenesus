from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from pydantic import BaseModel, EmailStr
from typing import Optional
from app.database import get_db
from app.utils.security import get_current_user
from app.models.user import User
from app.models.email_campaign import EmailCampaign, EmailLog
from app.services.email_service import EmailService

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


class CampaignCreateRequest(BaseModel):
    job_id: int
    name: str
    subject: str
    body_template: str
    from_name: str
    from_email: EmailStr


class CampaignResponse(BaseModel):
    id: int
    job_id: int
    name: str
    subject: str
    from_name: str
    from_email: str
    status: str
    total_recipients: int
    sent_count: int
    failed_count: int
    created_at: str
    started_at: Optional[str]
    completed_at: Optional[str]

    class Config:
        from_attributes = True


class EmailLogResponse(BaseModel):
    id: int
    lead_id: int
    email_address: str
    status: str
    personalized_subject: Optional[str]
    error_message: Optional[str]
    sent_at: Optional[str]

    class Config:
        from_attributes = True


def _campaign_to_response(c: EmailCampaign) -> CampaignResponse:
    return CampaignResponse(
        id=c.id,
        job_id=c.job_id,
        name=c.name,
        subject=c.subject,
        from_name=c.from_name,
        from_email=c.from_email,
        status=c.status.value,
        total_recipients=c.total_recipients or 0,
        sent_count=c.sent_count or 0,
        failed_count=c.failed_count or 0,
        created_at=c.created_at.isoformat(),
        started_at=c.started_at.isoformat() if c.started_at else None,
        completed_at=c.completed_at.isoformat() if c.completed_at else None,
    )


@router.post("", response_model=CampaignResponse)
def create_campaign(
    payload: CampaignCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    svc = EmailService(db)
    campaign = svc.create_campaign(
        user_id=current_user.id,
        job_id=payload.job_id,
        name=payload.name,
        subject=payload.subject,
        body_template=payload.body_template,
        from_name=payload.from_name,
        from_email=payload.from_email,
    )
    return _campaign_to_response(campaign)


@router.post("/{campaign_id}/send", response_model=CampaignResponse)
def send_campaign(
    campaign_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    svc = EmailService(db)
    campaign = svc.send_campaign(user_id=current_user.id, campaign_id=campaign_id)
    return _campaign_to_response(campaign)


@router.get("", response_model=dict)
def list_campaigns(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    svc = EmailService(db)
    result = svc.list_campaigns(user_id=current_user.id, page=page, page_size=page_size)
    return {
        "items": [_campaign_to_response(c) for c in result["items"]],
        "total": result["total"],
        "page": result["page"],
        "page_size": result["page_size"],
    }


@router.get("/{campaign_id}", response_model=CampaignResponse)
def get_campaign(
    campaign_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    svc = EmailService(db)
    campaign = svc.get_campaign(user_id=current_user.id, campaign_id=campaign_id)
    return _campaign_to_response(campaign)


@router.get("/{campaign_id}/logs", response_model=list[EmailLogResponse])
def get_campaign_logs(
    campaign_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    # Verify ownership
    svc = EmailService(db)
    campaign = svc.get_campaign(user_id=current_user.id, campaign_id=campaign_id)

    logs = (
        db.query(EmailLog)
        .filter(EmailLog.campaign_id == campaign.id)
        .order_by(EmailLog.id)
        .all()
    )
    return [
        EmailLogResponse(
            id=log.id,
            lead_id=log.lead_id,
            email_address=log.email_address,
            status=log.status.value,
            personalized_subject=log.personalized_subject,
            error_message=log.error_message,
            sent_at=log.sent_at.isoformat() if log.sent_at else None,
        )
        for log in logs
    ]
