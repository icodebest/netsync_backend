"""
Ticket & Registration Models - Ticket types and attendee registrations.
"""

from datetime import datetime
from enum import Enum
from typing import Optional, List
from pydantic import BaseModel, Field


class TicketTier(str, Enum):
    GENERAL = "general"
    VIP = "vip"
    ACADEMIC = "academic"
    EARLY_BIRD = "early_bird"
    FREE = "free"


class PaymentStatus(str, Enum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
    REFUNDED = "refunded"


class TicketModel(BaseModel):
    id: Optional[str] = Field(None, alias="_id")
    event_id: str
    name: str
    tier: TicketTier = TicketTier.GENERAL
    price: float = 0.0
    currency: str = "USD"
    description: Optional[str] = None
    max_quantity: Optional[int] = None
    sold_count: int = 0
    sale_start: Optional[datetime] = None
    sale_end: Optional[datetime] = None
    is_active: bool = True

    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        json_encoders = {datetime: lambda v: v.isoformat()}


class RegistrationModel(BaseModel):
    id: Optional[str] = Field(None, alias="_id")
    user_id: str
    event_id: str
    ticket_id: str
    ticket_tier: TicketTier = TicketTier.GENERAL

    # Payment
    amount_paid: float = 0.0
    payment_status: PaymentStatus = PaymentStatus.PENDING
    payment_method: Optional[str] = None
    transaction_id: Optional[str] = None

    # Check-in
    is_checked_in: bool = False
    checked_in_at: Optional[datetime] = None
    qr_code_url: Optional[str] = None

    # Personal agenda - selected session IDs
    selected_sessions: List[str] = []
    bookmarked_sessions: List[str] = []

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        json_encoders = {datetime: lambda v: v.isoformat()}
