"""
Event Routes - CRUD operations for events with organizer access control.
"""

from fastapi import APIRouter, HTTPException, Depends, Query
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime
from bson import ObjectId

from app.database import get_database
from app.utils.security import get_current_user, require_role
from app.utils.helpers import generate_slug, generate_event_code, serialize_doc, serialize_docs, paginate_params

router = APIRouter(prefix="/events")


class CreateEventRequest(BaseModel):
    title: str
    description: Optional[str] = None
    event_type: str = "physical"
    category: Optional[str] = None
    start_date: datetime
    end_date: datetime
    timezone: str = "UTC"
    location_name: Optional[str] = None
    location_address: Optional[str] = None
    location_city: Optional[str] = None
    location_country: Optional[str] = None
    virtual_link: Optional[str] = None
    max_attendees: Optional[int] = None
    is_public: bool = True
    tags: List[str] = []


class UpdateEventRequest(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    event_type: Optional[str] = None
    status: Optional[str] = None
    category: Optional[str] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    timezone: Optional[str] = None
    location_name: Optional[str] = None
    location_address: Optional[str] = None
    max_attendees: Optional[int] = None
    is_public: Optional[bool] = None
    tags: Optional[List[str]] = None


@router.post("", status_code=201)
async def create_event(
    req: CreateEventRequest,
    current_user: dict = Depends(require_role("organizer", "super_admin")),
):
    """Create a new event."""
    db = get_database()
    event_doc = {
        "organizer_id": current_user["_id"],
        "title": req.title,
        "slug": generate_slug(req.title),
        "description": req.description,
        "event_type": req.event_type,
        "status": "draft",
        "category": req.category,
        "start_date": req.start_date,
        "end_date": req.end_date,
        "timezone": req.timezone,
        "location": {
            "name": req.location_name,
            "address": req.location_address,
            "city": req.location_city,
            "country": req.location_country,
            "virtual_link": req.virtual_link,
        },
        "max_attendees": req.max_attendees,
        "is_public": req.is_public,
        "event_code": generate_event_code(),
        "tags": req.tags,
        "total_registrations": 0,
        "total_checked_in": 0,
        "total_sessions": 0,
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
    }

    result = await db.events.insert_one(event_doc)
    event_doc["_id"] = str(result.inserted_id)
    return event_doc


@router.get("")
async def list_events(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    status: Optional[str] = None,
    search: Optional[str] = None,
    current_user: dict = Depends(get_current_user),
):
    """List events. Organizers see their events; others see public events."""
    db = get_database()
    skip, limit = paginate_params(page, limit)

    query = {}
    if current_user.get("role") in ("organizer",):
        query["organizer_id"] = current_user["_id"]
    elif current_user.get("role") in ("super_admin", "staff"):
        pass  # see all events
    else:
        query["is_public"] = True
        query["status"] = {"$in": ["published", "live"]}

    if status:
        query["status"] = status
    if search:
        query["title"] = {"$regex": search, "$options": "i"}

    cursor = db.events.find(query).sort("start_date", -1).skip(skip).limit(limit)
    events = await cursor.to_list(length=limit)
    total = await db.events.count_documents(query)

    return {
        "events": serialize_docs(events),
        "total": total,
        "page": page,
        "pages": (total + limit - 1) // limit,
    }


@router.get("/{event_id}")
async def get_event(event_id: str):
    """Get event details by ID."""
    db = get_database()
    event = await db.events.find_one({"_id": ObjectId(event_id)})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    return serialize_doc(event)


@router.put("/{event_id}")
async def update_event(
    event_id: str,
    req: UpdateEventRequest,
    current_user: dict = Depends(require_role("organizer", "super_admin")),
):
    """Update event details."""
    db = get_database()
    event = await db.events.find_one({"_id": ObjectId(event_id)})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    if str(event["organizer_id"]) != current_user["_id"] and current_user["role"] != "super_admin":
        raise HTTPException(status_code=403, detail="Not authorized to edit this event")

    update_data = {k: v for k, v in req.model_dump().items() if v is not None}
    update_data["updated_at"] = datetime.utcnow()

    await db.events.update_one({"_id": ObjectId(event_id)}, {"$set": update_data})
    updated = await db.events.find_one({"_id": ObjectId(event_id)})
    return serialize_doc(updated)


@router.delete("/{event_id}")
async def delete_event(
    event_id: str,
    current_user: dict = Depends(require_role("organizer", "super_admin")),
):
    """Delete an event."""
    db = get_database()
    event = await db.events.find_one({"_id": ObjectId(event_id)})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    if str(event["organizer_id"]) != current_user["_id"] and current_user["role"] != "super_admin":
        raise HTTPException(status_code=403, detail="Not authorized")

    await db.events.delete_one({"_id": ObjectId(event_id)})
    # Clean up related data
    await db.sessions.delete_many({"event_id": event_id})
    await db.tickets.delete_many({"event_id": event_id})
    await db.polls.delete_many({"event_id": event_id})

    return {"message": "Event deleted successfully"}


@router.post("/{event_id}/publish")
async def publish_event(
    event_id: str,
    current_user: dict = Depends(require_role("organizer", "super_admin")),
):
    """Publish a draft event."""
    db = get_database()
    result = await db.events.update_one(
        {"_id": ObjectId(event_id), "organizer_id": current_user["_id"]},
        {"$set": {"status": "published", "updated_at": datetime.utcnow()}},
    )
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Event not found or not authorized")
    return {"message": "Event published"}
