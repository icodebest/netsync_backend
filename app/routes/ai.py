"""
AI Routes - Chatbot, smart search, personalized agenda, and session summaries.
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import List, Optional, Dict
from bson import ObjectId

from app.database import get_database
from app.utils.security import get_current_user
from app.utils.helpers import serialize_docs
from app.services.openai_service import OpenAIService

router = APIRouter(prefix="/ai")


class ChatMessage(BaseModel):
    role: str  # "user" or "assistant"
    content: str


class ChatAttachment(BaseModel):
    type: str  # "image" or "document"
    data: str  # base64 for images, text content for documents
    filename: Optional[str] = None
    mime_type: Optional[str] = None


class ChatRequest(BaseModel):
    messages: List[ChatMessage]
    event_id: Optional[str] = None
    attachments: Optional[List[ChatAttachment]] = None


class SearchRequest(BaseModel):
    query: str
    event_id: Optional[str] = None


@router.post("/chat")
async def chat(req: ChatRequest, current_user: dict = Depends(get_current_user)):
    """AI chatbot with event context awareness."""
    event_context = None
    if req.event_id:
        db = get_database()
        event = await db.events.find_one({"_id": ObjectId(req.event_id)})
        if event:
            sessions = await db.sessions.find({"event_id": req.event_id}).to_list(50)
            event_context = {
                "event_title": event.get("title"),
                "event_type": event.get("event_type"),
                "start_date": str(event.get("start_date")),
                "end_date": str(event.get("end_date")),
                "location": event.get("location", {}),
                "event_code": event.get("event_code"),
                "sessions": [
                    {"title": s.get("title"), "time": str(s.get("start_time")), "room": s.get("room"), "track": s.get("track")}
                    for s in sessions
                ],
            }

    messages = [{"role": m.role, "content": m.content} for m in req.messages]
    attachments = [a.model_dump() for a in req.attachments] if req.attachments else None
    response = await OpenAIService.chat(messages, event_context, attachments)

    return {"response": response}


@router.post("/search")
async def smart_search(req: SearchRequest, current_user: dict = Depends(get_current_user)):
    """AI-enhanced search across events, sessions, and people."""
    db = get_database()

    search_context = {"events": [], "sessions": [], "users": []}

    if req.event_id:
        event = await db.events.find_one({"_id": ObjectId(req.event_id)})
        if event:
            event["_id"] = str(event["_id"])
            search_context["events"] = [{"id": event["_id"], "title": event.get("title"), "description": event.get("description", "")}]

            sessions = await db.sessions.find({"event_id": req.event_id}).to_list(100)
            search_context["sessions"] = [
                {"id": str(s["_id"]), "title": s.get("title"), "description": s.get("description", ""), "track": s.get("track"), "speakers": s.get("speakers", [])}
                for s in sessions
            ]
    else:
        events = await db.events.find({"is_public": True, "status": {"$in": ["published", "live"]}}).limit(20).to_list(20)
        search_context["events"] = [
            {"id": str(e["_id"]), "title": e.get("title"), "description": e.get("description", "")[:100]}
            for e in events
        ]

    result = await OpenAIService.smart_search(req.query, search_context)
    return result


@router.get("/agenda/{event_id}")
async def personalized_agenda(event_id: str, current_user: dict = Depends(get_current_user)):
    """Generate personalized AI-curated agenda for a user at an event."""
    db = get_database()

    sessions = await db.sessions.find({"event_id": event_id}).sort("start_time", 1).to_list(100)
    if not sessions:
        return {"agenda": [], "message": "No sessions available"}

    user_profile = {
        "interests": current_user.get("interests", []),
        "skills": current_user.get("skills", []),
        "industry": current_user.get("industry", ""),
        "job_title": current_user.get("job_title", ""),
    }

    session_data = [
        {
            "session_id": str(s["_id"]),
            "title": s.get("title"),
            "description": s.get("description", ""),
            "track": s.get("track"),
            "start_time": str(s.get("start_time")),
            "end_time": str(s.get("end_time")),
            "room": s.get("room"),
            "speakers": [sp.get("name", "") for sp in s.get("speakers", [])],
            "tags": s.get("ai_tags", []),
        }
        for s in sessions
    ]

    agenda = await OpenAIService.generate_personalized_agenda(user_profile, session_data)
    return {"agenda": agenda}


@router.get("/summary/{session_id}")
async def session_summary(session_id: str, current_user: dict = Depends(get_current_user)):
    """Get AI-generated summary for a session."""
    db = get_database()
    session = await db.sessions.find_one({"_id": ObjectId(session_id)})
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Check if summary already exists
    if session.get("summary"):
        return {"summary": session["summary"]}

    session_info = {
        "title": session.get("title"),
        "description": session.get("description", ""),
        "track": session.get("track"),
        "speakers": [s.get("name", "") for s in session.get("speakers", [])],
    }

    summary = await OpenAIService.generate_session_summary(session_info)

    # Cache the summary
    await db.sessions.update_one(
        {"_id": ObjectId(session_id)},
        {"$set": {"summary": summary}},
    )

    return {"summary": summary}
