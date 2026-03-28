from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from app.database import get_db
from app.utils.security import get_current_user, decode_token
from app.models.user import User
from app.models.pitch_document import PitchDocument
from app.services.pitch_service import PitchService
import os

router = APIRouter(prefix="/documents", tags=["documents"])

_optional_oauth2 = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)


def get_user_from_header_or_query(
    header_token: str | None = Depends(_optional_oauth2),
    query_token: str | None = Query(default=None, alias="token"),
    db: Session = Depends(get_db),
) -> User:
    from app.models.user import User as UserModel
    token = header_token or query_token
    if not token:
        raise HTTPException(status_code=401, detail="Unauthorized")
    payload = decode_token(token)
    user = db.query(UserModel).filter(
        UserModel.id == int(payload["sub"]), UserModel.is_active == True
    ).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found or inactive")
    return user


class PitchGenerateRequest(BaseModel):
    category: str
    domain: str
    geography: str
    sender_company: str
    sender_name: str
    sender_email: str
    job_id: Optional[int] = None


class PitchDocumentResponse(BaseModel):
    id: int
    title: str
    category: str
    domain: str
    geography: str
    sender_company: str
    sender_name: str
    sender_email: str
    file_size_bytes: Optional[int]
    created_at: str

    class Config:
        from_attributes = True


@router.post("/pitch", response_model=PitchDocumentResponse)
def generate_pitch(
    payload: PitchGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    svc = PitchService(db)
    doc = svc.generate(
        user_id=current_user.id,
        category=payload.category,
        domain=payload.domain,
        geography=payload.geography,
        sender_company=payload.sender_company,
        sender_name=payload.sender_name,
        sender_email=payload.sender_email,
        job_id=payload.job_id,
    )
    return PitchDocumentResponse(
        id=doc.id,
        title=doc.title,
        category=doc.category,
        domain=doc.domain,
        geography=doc.geography,
        sender_company=doc.sender_company,
        sender_name=doc.sender_name,
        sender_email=doc.sender_email,
        file_size_bytes=doc.file_size_bytes,
        created_at=doc.created_at.isoformat(),
    )


@router.get("", response_model=list[PitchDocumentResponse])
def list_documents(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    docs = (
        db.query(PitchDocument)
        .filter(PitchDocument.user_id == current_user.id)
        .order_by(PitchDocument.created_at.desc())
        .all()
    )
    return [
        PitchDocumentResponse(
            id=d.id,
            title=d.title,
            category=d.category,
            domain=d.domain,
            geography=d.geography,
            sender_company=d.sender_company,
            sender_name=d.sender_name,
            sender_email=d.sender_email,
            file_size_bytes=d.file_size_bytes,
            created_at=d.created_at.isoformat(),
        )
        for d in docs
    ]


@router.get("/{document_id}/download")
def download_document(
    document_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_user_from_header_or_query),
):
    doc = (
        db.query(PitchDocument)
        .filter(PitchDocument.id == document_id, PitchDocument.user_id == current_user.id)
        .first()
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if not doc.file_path or not os.path.exists(doc.file_path):
        raise HTTPException(status_code=404, detail="PDF file not found on disk")
    return FileResponse(
        path=doc.file_path,
        media_type="application/pdf",
        filename=f"{doc.title}.pdf",
    )
