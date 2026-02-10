"""
Badge Template Model - Customizable badge designs for events.
"""

from datetime import datetime
from typing import Optional, List, Dict
from pydantic import BaseModel, Field


class BadgeField(BaseModel):
    id: str
    type: str  # name, role, company, qr, custom
    label: str
    x: float = 0
    y: float = 0
    width: float = 100
    height: float = 30
    font_size: int = 14
    font_weight: str = "normal"
    color: str = "#000000"
    alignment: str = "center"


class BadgeTemplateModel(BaseModel):
    id: Optional[str] = Field(None, alias="_id")
    event_id: str
    name: str
    orientation: str = "vertical"  # vertical | landscape
    width_inches: float = 3.5
    height_inches: float = 5.0
    dpi: int = 300
    background_color: str = "#FFFFFF"
    accent_color: str = "#f47b25"
    corner_radius: int = 12
    fields: List[BadgeField] = []
    background_image_url: Optional[str] = None
    logo_url: Optional[str] = None
    style: Dict = {}

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
