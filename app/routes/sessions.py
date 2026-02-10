"""
Session Routes - CRUD for event sessions, speaker management, and scheduling.
"""

from fastapi import APIRouter, HTTPException, Depends, Query
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime
from bson import ObjectId

from app.database import get_database
from app.utils.security import get_current_user, require_role
from app.utils.helpers import serialize_doc, serialize_docs, paginate_params

router = APIRouter(prefix="/sessions")


class SpeakerInput(BaseModel):
    name: str
    title: Optional[str] = None
    company: Optional[str] = None
    bio: Optional[str] = None


class CreateSessionRequest(BaseModel):
    event_id: str
    title: str
    description: Optional[str] = None
    track: str = "engineering"
    start_time: datetime
    end_time: datetime
    room: Optional[str] = None
    room_capacity: Optional[int] = None
    speakers: List[SpeakerInput] = []
    max_capacity: Optional[int] = None


class UpdateSessionRequest(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    track: Optional[str] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    room: Optional[str] = None
    room_capacity: Optional[int] = None
    max_capacity: Optional[int] = None
    is_live: Optional[bool] = None


@router.post("", status_code=201)
async def create_session(
    req: CreateSessionRequest,
    current_user: dict = Depends(require_role("organizer", "super_admin")),
):
    db = get_database()
    session_doc = {
        "event_id": req.event_id,
        "title": req.title,
        "description": req.description,
        "track": req.track,
        "start_time": req.start_time,
        "end_time": req.end_time,
        "room": req.room,
        "room_capacity": req.room_capacity,
        "speakers": [s.model_dump() for s in req.speakers],
        "max_capacity": req.max_capacity,
        "is_live": False,
        "attendee_count": 0,
        "ai_tags": [],
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
    }

    result = await db.sessions.insert_one(session_doc)
    session_doc["_id"] = str(result.inserted_id)

    # Update event session count
    await db.events.update_one(
        {"_id": ObjectId(req.event_id)},
        {"$inc": {"total_sessions": 1}},
    )

    return session_doc


@router.get("")
async def list_sessions(
    event_id: str,
    track: Optional[str] = None,
    day: Optional[str] = None,
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=100),
):
    db = get_database()
    skip, limit = paginate_params(page, limit)
    query = {"event_id": event_id}
    if track:
        query["track"] = track

    cursor = db.sessions.find(query).sort("start_time", 1).skip(skip).limit(limit)
    sessions = await cursor.to_list(length=limit)
    total = await db.sessions.count_documents(query)

    return {"sessions": serialize_docs(sessions), "total": total}


@router.get("/{session_id}")
async def get_session(session_id: str):
    db = get_database()
    session = await db.sessions.find_one({"_id": ObjectId(session_id)})
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return serialize_doc(session)


@router.put("/{session_id}")
async def update_session(
    session_id: str,
    req: UpdateSessionRequest,
    current_user: dict = Depends(require_role("organizer", "super_admin")),
):
    db = get_database()
    update_data = {k: v for k, v in req.model_dump().items() if v is not None}
    update_data["updated_at"] = datetime.utcnow()

    result = await db.sessions.update_one({"_id": ObjectId(session_id)}, {"$set": update_data})
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Session not found")

    updated = await db.sessions.find_one({"_id": ObjectId(session_id)})
    return serialize_doc(updated)


@router.delete("/{session_id}")
async def delete_session(
    session_id: str,
    current_user: dict = Depends(require_role("organizer", "super_admin")),
):
    db = get_database()
    session = await db.sessions.find_one({"_id": ObjectId(session_id)})
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    await db.sessions.delete_one({"_id": ObjectId(session_id)})
    await db.events.update_one(
        {"_id": ObjectId(session["event_id"])},
        {"$inc": {"total_sessions": -1}},
    )
    return {"message": "Session deleted"}
