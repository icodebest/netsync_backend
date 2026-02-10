"""
User Model - Supports multi-role authentication (Super Admin, Organizer, Staff, Attendee).
"""

from datetime import datetime
from enum import Enum
from typing import Optional, List
from pydantic import BaseModel, Field, EmailStr


class UserRole(str, Enum):
    SUPER_ADMIN = "super_admin"
    ORGANIZER = "organizer"
    STAFF = "staff"
    ATTENDEE = "attendee"


class ActiveSession(BaseModel):
    device: str = ""
    browser: str = ""
    ip_address: str = ""
    last_active: datetime = Field(default_factory=datetime.utcnow)
    is_current: bool = False


class UserModel(BaseModel):
    id: Optional[str] = Field(None, alias="_id")
    email: EmailStr
    password_hash: str
    first_name: str
    last_name: str
    role: UserRole = UserRole.ATTENDEE
    avatar_url: Optional[str] = None
    phone: Optional[str] = None
    company: Optional[str] = None
    job_title: Optional[str] = None
    bio: Optional[str] = None

    # Verification & Security
    is_verified: bool = False
    is_active: bool = True
    two_factor_enabled: bool = False
    two_factor_secret: Optional[str] = None
    email_verification_token: Optional[str] = None
    password_reset_token: Optional[str] = None
    password_reset_expires: Optional[datetime] = None
    last_password_change: Optional[datetime] = None

    # Profile preferences
    interests: List[str] = []
    skills: List[str] = []
    industry: Optional[str] = None
    linkedin_url: Optional[str] = None
    twitter_url: Optional[str] = None

    # Accessibility preferences
    font_size: int = 16
    high_contrast: bool = False
    screen_reader_mode: bool = False
    voice_navigation: bool = False

    # Sessions
    active_sessions: List[ActiveSession] = []

    # Timestamps
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        json_encoders = {datetime: lambda v: v.isoformat()}

    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"
