from pydantic import BaseModel
from datetime import datetime
from app.models.credit import TransactionType, ReferenceType


class CreditTransactionResponse(BaseModel):
    id: int
    amount: int
    balance_after: int
    transaction_type: TransactionType
    reference_id: int | None
    reference_type: ReferenceType | None
    description: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class CreditTransactionListResponse(BaseModel):
    items: list[CreditTransactionResponse]
    total: int
    page: int
    page_size: int
