"""
Poll & Q&A Models - Live audience engagement.
"""

from datetime import datetime
from enum import Enum
from typing import Optional, List
from pydantic import BaseModel, Field


class PollStatus(str, Enum):
    DRAFT = "draft"
    ACTIVE = "active"
    CLOSED = "closed"


class PollOption(BaseModel):
    id: str
    text: str
    vote_count: int = 0


class PollModel(BaseModel):
    id: Optional[str] = Field(None, alias="_id")
    event_id: str
    session_id: Optional[str] = None
    question: str
    options: List[PollOption] = []
    status: PollStatus = PollStatus.DRAFT
    total_votes: int = 0
    duration_seconds: Optional[int] = 300  # 5 minutes default
    ends_at: Optional[datetime] = None
    created_by: str

    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        json_encoders = {datetime: lambda v: v.isoformat()}


class QuestionModel(BaseModel):
    """Live Q&A questions from audience."""
    id: Optional[str] = Field(None, alias="_id")
    event_id: str
    session_id: Optional[str] = None
    user_id: str
    user_name: str
    text: str
    upvotes: int = 0
    upvoted_by: List[str] = []
    is_answered: bool = False
    is_moderated: bool = True
    is_hidden: bool = False

    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        json_encoders = {datetime: lambda v: v.isoformat()}
