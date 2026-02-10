"""
Billing & Invoice Models - Subscription plans, invoices, and payment methods.
"""

from datetime import datetime
from enum import Enum
from typing import Optional, List
from pydantic import BaseModel, Field


class PlanTier(str, Enum):
    FREE = "free"
    STARTER = "starter"
    PROFESSIONAL = "professional"
    ENTERPRISE = "enterprise"


class InvoiceStatus(str, Enum):
    PAID = "paid"
    PENDING = "pending"
    OVERDUE = "overdue"
    CANCELLED = "cancelled"


class PaymentMethod(BaseModel):
    id: str
    type: str  # visa, mastercard, paypal
    last_four: str = ""
    expiry: str = ""
    is_primary: bool = False


class PlanModel(BaseModel):
    id: Optional[str] = Field(None, alias="_id")
    name: str
    tier: PlanTier = PlanTier.FREE
    price_monthly: float = 0.0
    price_yearly: float = 0.0
    currency: str = "USD"
    max_seats: int = 5
    max_events: int = 3
    max_ai_credits: int = 100
    features: List[str] = []
    is_active: bool = True

    class Config:
        populate_by_name = True


class InvoiceModel(BaseModel):
    id: Optional[str] = Field(None, alias="_id")
    user_id: str
    plan_id: str
    invoice_number: str
    amount: float
    currency: str = "USD"
    status: InvoiceStatus = InvoiceStatus.PENDING
    due_date: Optional[datetime] = None
    paid_at: Optional[datetime] = None
    pdf_url: Optional[str] = None

    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        json_encoders = {datetime: lambda v: v.isoformat()}
