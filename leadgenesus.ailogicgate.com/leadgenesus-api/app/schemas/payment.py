from pydantic import BaseModel
from datetime import datetime
from app.models.payment import PaymentStatus, PaymentType


class CreateCheckoutRequest(BaseModel):
    plan_slug: str


class CreateTopupRequest(BaseModel):
    credits: int
    amount_usd: float


class PaymentResponse(BaseModel):
    id: int
    amount: float
    currency: str
    status: PaymentStatus
    payment_type: PaymentType
    credits_granted: int | None
    created_at: datetime

    model_config = {"from_attributes": True}


class CheckoutSessionResponse(BaseModel):
    checkout_url: str
    session_id: str


class PlanResponse(BaseModel):
    id: int
    name: str
    slug: str
    price_monthly: float
    credits_per_month: int
    max_leads_per_job: int
    description: str | None

    model_config = {"from_attributes": True}
