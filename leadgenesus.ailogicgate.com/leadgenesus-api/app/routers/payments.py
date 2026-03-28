from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.user import User
from app.schemas.payment import CreateCheckoutRequest, CheckoutSessionResponse, PlanResponse
from app.services.stripe_service import StripeService
from app.utils.security import get_current_user

router = APIRouter(prefix="/payments", tags=["Payments"])


@router.get("/plans", response_model=list[PlanResponse])
def list_plans(db: Session = Depends(get_db)):
    return StripeService(db).list_plans()


@router.post("/checkout", response_model=CheckoutSessionResponse)
def create_checkout(
    payload: CreateCheckoutRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return StripeService(db).create_checkout_session(current_user, payload.plan_slug)


@router.post("/webhook")
async def stripe_webhook(request: Request, db: Session = Depends(get_db)):
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature", "")
    return StripeService(db).handle_webhook(payload, sig_header)
