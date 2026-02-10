"""
Networking Routes - AI-powered attendee matching and connection management.
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime
from bson import ObjectId

from app.database import get_database
from app.utils.security import get_current_user
from app.utils.helpers import serialize_doc, serialize_docs
from app.services.openai_service import OpenAIService

router = APIRouter(prefix="/networking")


class ConnectionRequest(BaseModel):
    target_user_id: str
    event_id: str
    message: Optional[str] = None


class ScheduleMeetingRequest(BaseModel):
    target_user_id: str
    event_id: str
    proposed_time: datetime
    location: Optional[str] = None
    note: Optional[str] = None


@router.get("/all-users")
async def get_all_users_for_networking(
    search: Optional[str] = None,
    role: Optional[str] = None,
    current_user: dict = Depends(get_current_user),
):
    """Get all platform users for networking (excluding current user)."""
    db = get_database()
    query = {"_id": {"$ne": ObjectId(current_user["_id"])}, "is_active": {"$ne": False}}
    if role and role != "all":
        query["role"] = role
    if search:
        query["$or"] = [
            {"first_name": {"$regex": search, "$options": "i"}},
            {"last_name": {"$regex": search, "$options": "i"}},
            {"company": {"$regex": search, "$options": "i"}},
            {"job_title": {"$regex": search, "$options": "i"}},
        ]

    users = await db.users.find(
        query,
        {"password_hash": 0, "two_factor_secret": 0},
    ).limit(50).to_list(50)

    # Get existing connections for current user
    connections = await db.connections.find({
        "$or": [
            {"from_user_id": current_user["_id"]},
            {"to_user_id": current_user["_id"]},
        ]
    }).to_list(500)
    connected_ids = set()
    pending_ids = set()
    for c in connections:
        other = c["to_user_id"] if c["from_user_id"] == current_user["_id"] else c["from_user_id"]
        if c.get("status") == "accepted":
            connected_ids.add(other)
        else:
            pending_ids.add(other)

    result = []
    for u in users:
        uid = str(u["_id"])
        result.append({
            "user_id": uid,
            "name": f"{u.get('first_name', '')} {u.get('last_name', '')}".strip(),
            "role": u.get("role", "attendee"),
            "company": u.get("company", ""),
            "job_title": u.get("job_title", ""),
            "industry": u.get("industry", ""),
            "interests": u.get("interests", []),
            "skills": u.get("skills", []),
            "bio": u.get("bio", ""),
            "avatar_url": u.get("avatar_url", ""),
            "connection_status": "connected" if uid in connected_ids else "pending" if uid in pending_ids else None,
        })

    return {"users": result, "total": len(result)}


@router.get("/matches/{event_id}")
async def get_ai_matches(event_id: str, current_user: dict = Depends(get_current_user)):
    """Get AI-powered networking matches for the current user at an event."""
    db = get_database()

    # Get all registered attendees for this event (excluding current user)
    registrations = await db.registrations.find({
        "event_id": event_id,
        "user_id": {"$ne": current_user["_id"]},
    }).to_list(100)

    if not registrations:
        return {"matches": [], "message": "No other attendees registered yet"}

    # Get user profiles
    user_ids = [ObjectId(r["user_id"]) for r in registrations]
    candidates = await db.users.find(
        {"_id": {"$in": user_ids}},
        {"password_hash": 0, "two_factor_secret": 0},
    ).to_list(100)

    candidate_profiles = []
    for c in candidates:
        candidate_profiles.append({
            "user_id": str(c["_id"]),
            "name": f"{c.get('first_name', '')} {c.get('last_name', '')}",
            "company": c.get("company", ""),
            "job_title": c.get("job_title", ""),
            "industry": c.get("industry", ""),
            "interests": c.get("interests", []),
            "skills": c.get("skills", []),
            "bio": c.get("bio", ""),
        })

    user_profile = {
        "name": f"{current_user.get('first_name', '')} {current_user.get('last_name', '')}",
        "company": current_user.get("company", ""),
        "job_title": current_user.get("job_title", ""),
        "industry": current_user.get("industry", ""),
        "interests": current_user.get("interests", []),
        "skills": current_user.get("skills", []),
        "bio": current_user.get("bio", ""),
    }

    matches = await OpenAIService.generate_matches(user_profile, candidate_profiles)
    return {"matches": matches}


@router.post("/connect")
async def send_connection(req: ConnectionRequest, current_user: dict = Depends(get_current_user)):
    """Send a networking connection request."""
    db = get_database()

    # Check if already connected
    existing = await db.connections.find_one({
        "$or": [
            {"from_user_id": current_user["_id"], "to_user_id": req.target_user_id},
            {"from_user_id": req.target_user_id, "to_user_id": current_user["_id"]},
        ],
        "event_id": req.event_id,
    })
    if existing:
        raise HTTPException(status_code=400, detail="Connection already exists")

    connection_doc = {
        "from_user_id": current_user["_id"],
        "to_user_id": req.target_user_id,
        "event_id": req.event_id,
        "message": req.message,
        "status": "pending",
        "created_at": datetime.utcnow(),
    }
    result = await db.connections.insert_one(connection_doc)
    connection_doc["_id"] = str(result.inserted_id)
    return connection_doc


@router.get("/connections")
async def get_connections(event_id: Optional[str] = None, current_user: dict = Depends(get_current_user)):
    """Get user's networking connections."""
    db = get_database()
    query = {
        "$or": [
            {"from_user_id": current_user["_id"]},
            {"to_user_id": current_user["_id"]},
        ],
    }
    if event_id:
        query["event_id"] = event_id

    cursor = db.connections.find(query).sort("created_at", -1)
    connections = await cursor.to_list(length=100)
    return {"connections": serialize_docs(connections)}


@router.post("/connections/{connection_id}/accept")
async def accept_connection(connection_id: str, current_user: dict = Depends(get_current_user)):
    db = get_database()
    result = await db.connections.update_one(
        {"_id": ObjectId(connection_id), "to_user_id": current_user["_id"]},
        {"$set": {"status": "accepted", "accepted_at": datetime.utcnow()}},
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Connection not found")
    return {"message": "Connection accepted"}


@router.post("/schedule-meeting")
async def schedule_meeting(req: ScheduleMeetingRequest, current_user: dict = Depends(get_current_user)):
    """Schedule a coffee chat / meeting."""
    db = get_database()
    meeting_doc = {
        "organizer_id": current_user["_id"],
        "invitee_id": req.target_user_id,
        "event_id": req.event_id,
        "proposed_time": req.proposed_time,
        "location": req.location,
        "note": req.note,
        "status": "pending",
        "created_at": datetime.utcnow(),
    }
    result = await db.meetings.insert_one(meeting_doc)
    meeting_doc["_id"] = str(result.inserted_id)
    return meeting_doc
