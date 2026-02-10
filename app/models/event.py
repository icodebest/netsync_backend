"""
Event Model - Full event lifecycle with multi-format support.
"""

from datetime import datetime
from enum import Enum
from typing import Optional, List
from pydantic import BaseModel, Field


class EventStatus(str, Enum):
    DRAFT = "draft"
    PUBLISHED = "published"
    LIVE = "live"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class EventType(str, Enum):
    PHYSICAL = "physical"
    VIRTUAL = "virtual"
    HYBRID = "hybrid"


class LocationInfo(BaseModel):
    name: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    country: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    virtual_link: Optional[str] = None


class EventModel(BaseModel):
    id: Optional[str] = Field(None, alias="_id")
    organizer_id: str
    title: str
    slug: str
    description: Optional[str] = None
    event_type: EventType = EventType.PHYSICAL
    status: EventStatus = EventStatus.DRAFT
    category: Optional[str] = None

    # Dates
    start_date: datetime
    end_date: datetime
    timezone: str = "UTC"

    # Location
    location: LocationInfo = LocationInfo()

    # Media
    cover_image_url: Optional[str] = None
    logo_url: Optional[str] = None
    gallery_urls: List[str] = []

    # Settings
    max_attendees: Optional[int] = None
    is_public: bool = True
    requires_approval: bool = False
    event_code: Optional[str] = None  # e.g., "SYNC-2024"

    # Stats (denormalized for performance)
    total_registrations: int = 0
    total_checked_in: int = 0
    total_sessions: int = 0

    # Tags
    tags: List[str] = []

    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        json_encoders = {datetime: lambda v: v.isoformat()}
