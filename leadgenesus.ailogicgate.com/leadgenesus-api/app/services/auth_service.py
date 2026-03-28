from datetime import datetime, timezone, timedelta
from secrets import token_urlsafe
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from app.models.user import User
from app.models.credit import CreditBalance, CreditTransaction, TransactionType
from app.schemas.auth import RegisterRequest, LoginRequest, TokenResponse
from app.schemas.user import UpdateProfileRequest, ChangePasswordRequest
from app.utils.security import hash_password, verify_password, create_access_token, create_refresh_token, decode_token


class AuthService:
    def __init__(self, db: Session):
        self.db = db

    def register(self, payload: RegisterRequest) -> TokenResponse:
        if self.db.query(User).filter(User.email == payload.email).first():
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

        user = User(
            email=payload.email.lower(),
            password_hash=hash_password(payload.password),
            first_name=payload.first_name,
            last_name=payload.last_name,
        )
        self.db.add(user)
        self.db.flush()

        # Create initial credit balance with 500 welcome credits
        self.db.add(CreditBalance(user_id=user.id, balance=500))
        self.db.add(CreditTransaction(
            user_id=user.id,
            amount=500,
            balance_after=500,
            transaction_type=TransactionType.manual_adjustment,
            description="Welcome credits",
        ))
        self.db.commit()
        self.db.refresh(user)

        return TokenResponse(
            access_token=create_access_token(user.id),
            refresh_token=create_refresh_token(user.id),
        )

    def login(self, payload: LoginRequest) -> TokenResponse:
        user = self.db.query(User).filter(User.email == payload.email.lower()).first()
        if not user or not verify_password(payload.password, user.password_hash):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
        if not user.is_active:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated")

        user.last_login_at = datetime.now(timezone.utc)
        self.db.commit()

        return TokenResponse(
            access_token=create_access_token(user.id),
            refresh_token=create_refresh_token(user.id),
        )

    def refresh(self, refresh_token: str) -> TokenResponse:
        payload = decode_token(refresh_token)
        if payload.get("type") != "refresh":
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type")
        user_id = int(payload["sub"])
        return TokenResponse(
            access_token=create_access_token(user_id),
            refresh_token=create_refresh_token(user_id),
        )

    def forgot_password(self, email: str) -> None:
        user = self.db.query(User).filter(User.email == email.lower()).first()
        if not user:
            return  # Silently succeed — don't reveal if email exists

        token = token_urlsafe(32)
        user.reset_token = token
        user.reset_token_expires_at = datetime.now(timezone.utc) + timedelta(hours=1)
        self.db.commit()

        from app.config import get_settings
        settings = get_settings()
        reset_url = f"http://localhost:3000/reset-password?token={token}"

        from app.services.email_service import EmailService
        EmailService.send_smtp(
            to_email=user.email,
            to_name=user.full_name,
            subject="Reset your LeadGenesus password",
            body=(
                f"Hi {user.first_name},\n\n"
                f"Click the link below to reset your password. It expires in 1 hour.\n\n"
                f"{reset_url}\n\n"
                f"If you didn't request this, you can safely ignore this email.\n\n"
                f"— The LeadGenesus Team"
            ),
            from_name=settings.smtp_from_name,
            from_email=settings.smtp_from_email,
        )

    def reset_password_direct(self, email: str, new_password: str) -> None:
        user = self.db.query(User).filter(User.email == email.lower()).first()
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No account found with that email")
        user.password_hash = hash_password(new_password)
        self.db.commit()

    def reset_password(self, token: str, new_password: str) -> None:
        user = self.db.query(User).filter(User.reset_token == token).first()
        if not user or (user.reset_token_expires_at and user.reset_token_expires_at < datetime.now(timezone.utc)):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset token")
        user.password_hash = hash_password(new_password)
        user.reset_token = None
        user.reset_token_expires_at = None
        self.db.commit()

    def update_profile(self, user: User, payload: UpdateProfileRequest) -> User:
        if payload.first_name is not None:
            user.first_name = payload.first_name
        if payload.last_name is not None:
            user.last_name = payload.last_name
        self.db.commit()
        self.db.refresh(user)
        return user

    def change_password(self, user: User, payload: ChangePasswordRequest) -> None:
        if not verify_password(payload.current_password, user.password_hash):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
        user.password_hash = hash_password(payload.new_password)
        self.db.commit()
