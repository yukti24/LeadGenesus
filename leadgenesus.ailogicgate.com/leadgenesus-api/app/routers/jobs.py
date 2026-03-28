from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.user import User
from app.schemas.job import CreateJobRequest, JobResponse, JobListResponse
from app.schemas.lead import LeadPreviewResponse
from app.services.job_service import JobService
from app.utils.security import get_current_user, decode_token

router = APIRouter(prefix="/jobs", tags=["Jobs"])

_optional_oauth2 = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


def get_user_from_header_or_query(
    header_token: str | None = Depends(_optional_oauth2),
    query_token: str | None = Query(default=None, alias="token"),
    db: Session = Depends(get_db),
) -> User:
    token = header_token or query_token
    if not token:
        raise HTTPException(status_code=401, detail="Unauthorized")
    payload = decode_token(token)
    user = db.query(User).filter(User.id == int(payload["sub"]), User.is_active == True).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found or inactive")
    return user


@router.post("", response_model=JobResponse, status_code=status.HTTP_201_CREATED)
def create_job(
    payload: CreateJobRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return JobService(db).create_job(current_user, payload)


@router.get("", response_model=JobListResponse)
def list_jobs(
    page: int = 1,
    page_size: int = 20,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return JobService(db).list_jobs(current_user.id, page, page_size)


@router.get("/{job_id}", response_model=JobResponse)
def get_job(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return JobService(db).get_job(current_user.id, job_id)


@router.get("/{job_id}/preview", response_model=LeadPreviewResponse)
def preview_leads(
    job_id: int,
    page: int = 1,
    page_size: int = 20,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return JobService(db).preview_leads(current_user.id, job_id, page, page_size)


@router.get("/{job_id}/download/{file_format}")
def download_leads(
    job_id: int,
    file_format: str,
    current_user: User = Depends(get_user_from_header_or_query),
    db: Session = Depends(get_db),
):
    if file_format not in ("csv", "xlsx"):
        raise HTTPException(status_code=400, detail="Format must be csv or xlsx")
    return JobService(db).download_leads(current_user, job_id, file_format)


@router.post("/{job_id}/retry", response_model=JobResponse)
def retry_job(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Re-run a failed job. Credits are NOT re-deducted if already charged."""
    return JobService(db).retry_job(current_user.id, job_id)


@router.get("/{job_id}/status/stream")
def stream_job_status(
    job_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Server-Sent Events endpoint for real-time job progress."""
    return JobService(db).stream_status(current_user.id, job_id)
