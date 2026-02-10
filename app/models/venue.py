"""
Venue & Floor Plan Models - Venue capacity and interactive floor plan data.
"""

from datetime import datetime
from enum import Enum
from typing import Optional, List, Dict
from pydantic import BaseModel, Field


class SeatStatus(str, Enum):
    AVAILABLE = "available"
    RESERVED = "reserved"
    OCCUPIED = "occupied"


class ZoneType(str, Enum):
    SEATING = "seating"
    STAGE = "stage"
    BOOTH = "booth"
    NETWORKING = "networking"
    ENTRANCE = "entrance"
    FOOD = "food"
    RESTROOM = "restroom"


class FloorPlanElement(BaseModel):
    id: str
    type: ZoneType
    label: str
    x: float = 0
    y: float = 0
    width: float = 100
    height: float = 100
    capacity: Optional[int] = None
    status: SeatStatus = SeatStatus.AVAILABLE
    price_tier: Optional[str] = None
    style: Dict = {}  # Custom styling (color, border, etc.)


class FloorPlanModel(BaseModel):
    id: Optional[str] = Field(None, alias="_id")
    event_id: str
    venue_id: str
    name: str
    canvas_width: int = 1200
    canvas_height: int = 800
    elements: List[FloorPlanElement] = []
    layers: List[Dict] = []
    is_published: bool = False
    svg_url: Optional[str] = None

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True


class VenueModel(BaseModel):
    id: Optional[str] = Field(None, alias="_id")
    event_id: str
    name: str
    address: Optional[str] = None
    total_capacity: int = 0
    current_occupancy: int = 0
    rooms: List[Dict] = []  # {name, capacity, floor}
    floor_plans: List[str] = []  # FloorPlan IDs
    map_image_url: Optional[str] = None

    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
