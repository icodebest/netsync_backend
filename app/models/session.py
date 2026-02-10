"""
Session Model - Event sessions with track colors and speaker management.
"""

from datetime import datetime
from enum import Enum
from typing import Optional, List
from pydantic import BaseModel, Field


class SessionTrack(str, Enum):
    ENGINEERING = "engineering"
    DESIGN = "design"
    PRODUCT = "product"
    BUSINESS = "business"
    WORKSHOP = "workshop"
    KEYNOTE = "keynote"
    SOCIAL = "social"


class Speaker(BaseModel):
    user_id: Optional[str] = None
    name: str
    title: Optional[str] = None
    company: Optional[str] = None
    avatar_url: Optional[str] = None
    bio: Optional[str] = None


class SessionModel(BaseModel):
    id: Optional[str] = Field(None, alias="_id")
    event_id: str
    title: str
    description: Optional[str] = None
    track: SessionTrack = SessionTrack.ENGINEERING

    # Schedule
    start_time: datetime
    end_time: datetime
    room: Optional[str] = None
    room_capacity: Optional[int] = None

    # Speakers
    speakers: List[Speaker] = []

    # Content
    summary: Optional[str] = None  # AI-generated summary
    ai_tags: List[str] = []
    materials_urls: List[str] = []
    recording_url: Optional[str] = None

    # Status
    is_live: bool = False
    attendee_count: int = 0
    max_capacity: Optional[int] = None

    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        json_encoders = {datetime: lambda v: v.isoformat()}
