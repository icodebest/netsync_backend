"""
Venue Routes - Venue and floor plan management.
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional, List, Dict
from datetime import datetime
from bson import ObjectId

from app.database import get_database
from app.utils.security import require_role
from app.utils.helpers import serialize_doc, serialize_docs

router = APIRouter(prefix="/venues")


class CreateVenueRequest(BaseModel):
    event_id: str
    name: str
    address: Optional[str] = None
    total_capacity: int = 0
    rooms: List[Dict] = []


class FloorPlanElementInput(BaseModel):
    id: str
    type: str
    label: str
    x: float = 0
    y: float = 0
    width: float = 100
    height: float = 100
    capacity: Optional[int] = None
    status: str = "available"
    price_tier: Optional[str] = None
    style: Dict = {}


class CreateFloorPlanRequest(BaseModel):
    event_id: str
    venue_id: str
    name: str
    canvas_width: int = 1200
    canvas_height: int = 800
    elements: List[FloorPlanElementInput] = []
    layers: List[Dict] = []


class UpdateFloorPlanRequest(BaseModel):
    elements: Optional[List[FloorPlanElementInput]] = None
    layers: Optional[List[Dict]] = None
    is_published: Optional[bool] = None


@router.post("", status_code=201)
async def create_venue(req: CreateVenueRequest, current_user: dict = Depends(require_role("organizer", "super_admin"))):
    db = get_database()
    venue_doc = {
        "event_id": req.event_id,
        "name": req.name,
        "address": req.address,
        "total_capacity": req.total_capacity,
        "current_occupancy": 0,
        "rooms": req.rooms,
        "floor_plans": [],
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
    }
    result = await db.venues.insert_one(venue_doc)
    venue_doc["_id"] = str(result.inserted_id)
    return venue_doc


@router.get("/event/{event_id}")
async def get_event_venues(event_id: str):
    db = get_database()
    cursor = db.venues.find({"event_id": event_id})
    venues = await cursor.to_list(length=20)
    return {"venues": serialize_docs(venues)}


@router.post("/floor-plans", status_code=201)
async def create_floor_plan(
    req: CreateFloorPlanRequest,
    current_user: dict = Depends(require_role("organizer", "super_admin")),
):
    db = get_database()
    plan_doc = {
        "event_id": req.event_id,
        "venue_id": req.venue_id,
        "name": req.name,
        "canvas_width": req.canvas_width,
        "canvas_height": req.canvas_height,
        "elements": [e.model_dump() for e in req.elements],
        "layers": req.layers,
        "is_published": False,
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
    }
    result = await db.floor_plans.insert_one(plan_doc)
    plan_doc["_id"] = str(result.inserted_id)

    # Link to venue
    await db.venues.update_one(
        {"_id": ObjectId(req.venue_id)},
        {"$push": {"floor_plans": str(result.inserted_id)}},
    )
    return plan_doc


@router.get("/floor-plans/{plan_id}")
async def get_floor_plan(plan_id: str):
    db = get_database()
    plan = await db.floor_plans.find_one({"_id": ObjectId(plan_id)})
    if not plan:
        raise HTTPException(status_code=404, detail="Floor plan not found")
    return serialize_doc(plan)


@router.put("/floor-plans/{plan_id}")
async def update_floor_plan(
    plan_id: str,
    req: UpdateFloorPlanRequest,
    current_user: dict = Depends(require_role("organizer", "super_admin")),
):
    db = get_database()
    update_data = {}
    if req.elements is not None:
        update_data["elements"] = [e.model_dump() for e in req.elements]
    if req.layers is not None:
        update_data["layers"] = req.layers
    if req.is_published is not None:
        update_data["is_published"] = req.is_published
    update_data["updated_at"] = datetime.utcnow()

    await db.floor_plans.update_one({"_id": ObjectId(plan_id)}, {"$set": update_data})
    updated = await db.floor_plans.find_one({"_id": ObjectId(plan_id)})
    return serialize_doc(updated)
