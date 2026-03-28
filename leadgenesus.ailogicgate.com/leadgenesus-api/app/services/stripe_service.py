import stripe
from datetime import datetime, timezone
from fastapi import HTTPException
from sqlalchemy.orm import Session
from app.config import get_settings
from app.models.plan import Plan
from app.models.payment import Payment, PaymentStatus, PaymentType
from app.models.subscription import Subscription, SubscriptionStatus
from app.models.user import User
from app.services.credit_service import CreditService
from app.models.credit import TransactionType

settings = get_settings()
stripe.api_key = settings.stripe_secret_key


class StripeService:
    def __init__(self, db: Session):
        self.db = db

    def list_plans(self) -> list[Plan]:
        return self.db.query(Plan).filter(Plan.is_active == True).order_by(Plan.price_monthly).all()

    def create_checkout_session(self, user: User, plan_slug: str) -> dict:
        plan = self.db.query(Plan).filter(Plan.slug == plan_slug, Plan.is_active == True).first()
        if not plan:
            raise HTTPException(status_code=404, detail="Plan not found")
        if not plan.stripe_price_id:
            raise HTTPException(status_code=400, detail="Plan not configured for payments yet")

        session = stripe.checkout.Session.create(
            customer_email=user.email,
            payment_method_types=["card"],
            line_items=[{"price": plan.stripe_price_id, "quantity": 1}],
            mode="subscription",
            success_url="http://localhost:3000/dashboard?payment=success",
            cancel_url="http://localhost:3000/pricing?payment=cancelled",
            metadata={"user_id": str(user.id), "plan_id": str(plan.id)},
        )
        return {"checkout_url": session.url, "session_id": session.id}

    def handle_webhook(self, payload: bytes, sig_header: str) -> dict:
        try:
            event = stripe.Webhook.construct_event(payload, sig_header, settings.stripe_webhook_secret)
        except stripe.error.SignatureVerificationError:
            raise HTTPException(status_code=400, detail="Invalid webhook signature")

        if event["type"] == "checkout.session.completed":
            self._handle_checkout_completed(event["data"]["object"])
        elif event["type"] == "invoice.payment_succeeded":
            self._handle_invoice_succeeded(event["data"]["object"])
        elif event["type"] == "customer.subscription.deleted":
            self._handle_subscription_cancelled(event["data"]["object"])

        return {"status": "ok"}

    def _handle_checkout_completed(self, session: dict) -> None:
        user_id = int(session["metadata"]["user_id"])
        plan_id = int(session["metadata"]["plan_id"])
        plan = self.db.query(Plan).filter(Plan.id == plan_id).first()
        if not plan:
            return

        # Record payment
        payment = Payment(
            user_id=user_id,
            stripe_payment_intent_id=session.get("payment_intent") or session["id"],
            stripe_customer_id=session.get("customer"),
            amount=session["amount_total"] / 100,
            status=PaymentStatus.succeeded,
            payment_type=PaymentType.subscription,
            credits_granted=plan.credits_per_month,
        )
        self.db.add(payment)
        self.db.flush()

        # Create/update subscription
        sub = Subscription(
            user_id=user_id,
            plan_id=plan_id,
            status=SubscriptionStatus.active,
            stripe_subscription_id=session.get("subscription"),
            stripe_customer_id=session.get("customer"),
            current_period_start=datetime.now(timezone.utc),
            current_period_end=datetime.now(timezone.utc).replace(month=datetime.now().month % 12 + 1),
        )
        self.db.add(sub)

        # Grant credits
        CreditService(self.db).grant(
            user_id=user_id,
            amount=plan.credits_per_month,
            transaction_type=TransactionType.subscription_grant,
            reference_id=payment.id,
            description=f"{plan.name} plan — monthly credits",
        )

    def _handle_invoice_succeeded(self, invoice: dict) -> None:
        # Recurring monthly renewal — grant credits again
        pass

    def _handle_subscription_cancelled(self, subscription: dict) -> None:
        sub = self.db.query(Subscription).filter(
            Subscription.stripe_subscription_id == subscription["id"]
        ).first()
        if sub:
            sub.status = SubscriptionStatus.cancelled
            sub.cancelled_at = datetime.now(timezone.utc)
            self.db.commit()
