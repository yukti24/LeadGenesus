from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional, Any
from app.database import get_db
from app.utils.security import get_current_user
from app.models.user import User
from app.services.profile_service import ProfileService

router = APIRouter(prefix="/jobs/{job_id}/profile", tags=["profiles"])


class ProfileResponse(BaseModel):
    id: int
    job_id: int
    market_overview: Optional[str]
    key_players: Optional[Any]
    industry_trends: Optional[Any]
    decision_maker_insights: Optional[Any]
    engagement_recommendations: Optional[Any]
    created_at: str

    class Config:
        from_attributes = True


@router.get("", response_model=ProfileResponse)
def get_or_generate_profile(
    job_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    svc = ProfileService(db)
    profile = svc.get_or_generate(user_id=current_user.id, job_id=job_id)
    return ProfileResponse(
        id=profile.id,
        job_id=profile.job_id,
        market_overview=profile.market_overview,
        key_players=profile.key_players,
        industry_trends=profile.industry_trends,
        decision_maker_insights=profile.decision_maker_insights,
        engagement_recommendations=profile.engagement_recommendations,
        created_at=profile.created_at.isoformat(),
    )
