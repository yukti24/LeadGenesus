from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.user import User
from app.models.user_smtp import UserSmtpConfig
from app.schemas.user import UserResponse, UpdateProfileRequest, ChangePasswordRequest, CreditBalanceResponse
from app.schemas.credit import CreditTransactionListResponse
from app.services.auth_service import AuthService
from app.services.credit_service import CreditService
from app.utils.security import get_current_user

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.patch("/me", response_model=UserResponse)
def update_profile(
    payload: UpdateProfileRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return AuthService(db).update_profile(current_user, payload)


@router.post("/me/change-password", status_code=200)
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    AuthService(db).change_password(current_user, payload)
    return {"message": "Password changed successfully."}


@router.get("/me/credits", response_model=CreditBalanceResponse)
def get_credit_balance(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return CreditService(db).get_balance(current_user.id)


@router.get("/me/credit-transactions", response_model=CreditTransactionListResponse)
def get_credit_transactions(
    page: int = 1,
    page_size: int = 20,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return CreditService(db).get_transactions(current_user.id, page, page_size)


@router.post("/me/credits/buy", status_code=200)
def buy_credits(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.models.credit import TransactionType
    CreditService(db).grant(
        user_id=current_user.id,
        amount=500,
        transaction_type=TransactionType.manual_adjustment,
        reference_id=None,
        description="Purchased 500 credits",
    )
    return {"message": "500 credits added successfully"}


# ── SMTP configuration ──────────────────────────────────────────────────────

class SmtpConfigRequest(BaseModel):
    smtp_host: str
    smtp_port: int = 587
    smtp_user: str
    smtp_password: str
    smtp_tls: bool = True


class SmtpConfigResponse(BaseModel):
    smtp_host: str
    smtp_port: int
    smtp_user: str
    smtp_tls: bool

    model_config = {"from_attributes": True}


@router.get("/me/smtp", response_model=SmtpConfigResponse)
def get_smtp_config(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cfg = db.query(UserSmtpConfig).filter(UserSmtpConfig.user_id == current_user.id).first()
    if not cfg:
        raise HTTPException(status_code=404, detail="No SMTP config found")
    return cfg


@router.put("/me/smtp", response_model=SmtpConfigResponse)
def upsert_smtp_config(
    payload: SmtpConfigRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cfg = db.query(UserSmtpConfig).filter(UserSmtpConfig.user_id == current_user.id).first()
    if cfg:
        cfg.smtp_host = payload.smtp_host
        cfg.smtp_port = payload.smtp_port
        cfg.smtp_user = payload.smtp_user
        if payload.smtp_password:
            cfg.smtp_password = payload.smtp_password
        cfg.smtp_tls = payload.smtp_tls
    else:
        cfg = UserSmtpConfig(
            user_id=current_user.id,
            smtp_host=payload.smtp_host,
            smtp_port=payload.smtp_port,
            smtp_user=payload.smtp_user,
            smtp_password=payload.smtp_password,
            smtp_tls=payload.smtp_tls,
        )
        db.add(cfg)
    db.commit()
    db.refresh(cfg)
    return cfg
