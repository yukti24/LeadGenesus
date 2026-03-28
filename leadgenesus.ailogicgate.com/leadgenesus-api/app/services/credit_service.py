from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from app.models.credit import CreditBalance, CreditTransaction, TransactionType, ReferenceType
from app.schemas.user import CreditBalanceResponse
from app.schemas.credit import CreditTransactionListResponse


class CreditService:
    def __init__(self, db: Session):
        self.db = db

    def get_balance(self, user_id: int) -> CreditBalance:
        balance = self.db.query(CreditBalance).filter(CreditBalance.user_id == user_id).first()
        if not balance:
            raise HTTPException(status_code=404, detail="Credit balance not found")
        return balance

    def get_transactions(self, user_id: int, page: int, page_size: int) -> CreditTransactionListResponse:
        query = (
            self.db.query(CreditTransaction)
            .filter(CreditTransaction.user_id == user_id)
            .order_by(CreditTransaction.created_at.desc())
        )
        total = query.count()
        items = query.offset((page - 1) * page_size).limit(page_size).all()
        return CreditTransactionListResponse(items=items, total=total, page=page, page_size=page_size)

    def deduct(self, user_id: int, amount: int, job_id: int, description: str) -> None:
        balance = self.db.query(CreditBalance).filter(CreditBalance.user_id == user_id).with_for_update().first()
        if not balance or balance.balance < amount:
            raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail="Insufficient credits")

        balance.balance -= amount
        self.db.add(CreditTransaction(
            user_id=user_id,
            amount=-amount,
            balance_after=balance.balance,
            transaction_type=TransactionType.job_deduction,
            reference_id=job_id,
            reference_type=ReferenceType.job,
            description=description,
        ))
        self.db.commit()

    def grant(self, user_id: int, amount: int, transaction_type: TransactionType, reference_id: int | None, description: str) -> None:
        balance = self.db.query(CreditBalance).filter(CreditBalance.user_id == user_id).with_for_update().first()
        if not balance:
            balance = CreditBalance(user_id=user_id, balance=0)
            self.db.add(balance)
            self.db.flush()

        balance.balance += amount
        self.db.add(CreditTransaction(
            user_id=user_id,
            amount=amount,
            balance_after=balance.balance,
            transaction_type=transaction_type,
            reference_id=reference_id,
            reference_type=ReferenceType.payment if reference_id else None,
            description=description,
        ))
        self.db.commit()
