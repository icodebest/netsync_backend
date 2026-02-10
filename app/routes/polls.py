"""
Poll & Q&A Routes - Live audience engagement with real-time polls and questions.
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime, timedelta
from bson import ObjectId
import uuid

from app.database import get_database
from app.utils.security import get_current_user, require_role
from app.utils.helpers import serialize_doc, serialize_docs

router = APIRouter(prefix="/polls")


class PollOptionInput(BaseModel):
    text: str


class CreatePollRequest(BaseModel):
    event_id: str
    session_id: Optional[str] = None
    question: str
    options: List[PollOptionInput]
    duration_seconds: int = 300


class VoteRequest(BaseModel):
    option_id: str


class CreateQuestionRequest(BaseModel):
    event_id: str
    session_id: Optional[str] = None
    text: str


# ─── Polls ───────────────────────────────────────
@router.post("", status_code=201)
async def create_poll(
    req: CreatePollRequest,
    current_user: dict = Depends(require_role("organizer", "staff", "super_admin")),
):
    db = get_database()
    options = [{"id": uuid.uuid4().hex[:8], "text": opt.text, "vote_count": 0} for opt in req.options]

    poll_doc = {
        "event_id": req.event_id,
        "session_id": req.session_id,
        "question": req.question,
        "options": options,
        "status": "draft",
        "total_votes": 0,
        "duration_seconds": req.duration_seconds,
        "created_by": current_user["_id"],
        "created_at": datetime.utcnow(),
    }

    result = await db.polls.insert_one(poll_doc)
    poll_doc["_id"] = str(result.inserted_id)
    return poll_doc


@router.post("/{poll_id}/launch")
async def launch_poll(poll_id: str, current_user: dict = Depends(require_role("organizer", "staff", "super_admin"))):
    db = get_database()
    poll = await db.polls.find_one({"_id": ObjectId(poll_id)})
    if not poll:
        raise HTTPException(status_code=404, detail="Poll not found")

    ends_at = datetime.utcnow() + timedelta(seconds=poll.get("duration_seconds", 300))
    await db.polls.update_one(
        {"_id": ObjectId(poll_id)},
        {"$set": {"status": "active", "ends_at": ends_at}},
    )
    return {"message": "Poll launched", "ends_at": ends_at.isoformat()}


@router.post("/{poll_id}/vote")
async def vote_on_poll(poll_id: str, req: VoteRequest, current_user: dict = Depends(get_current_user)):
    db = get_database()

    # Check if already voted
    existing_vote = await db.poll_votes.find_one({
        "poll_id": poll_id,
        "user_id": current_user["_id"],
    })
    if existing_vote:
        raise HTTPException(status_code=400, detail="Already voted on this poll")

    # Record vote
    await db.poll_votes.insert_one({
        "poll_id": poll_id,
        "user_id": current_user["_id"],
        "option_id": req.option_id,
        "created_at": datetime.utcnow(),
    })

    # Update poll counts
    await db.polls.update_one(
        {"_id": ObjectId(poll_id), "options.id": req.option_id},
        {"$inc": {"total_votes": 1, "options.$.vote_count": 1}},
    )
    return {"message": "Vote recorded"}


@router.get("/{poll_id}")
async def get_poll(poll_id: str):
    db = get_database()
    poll = await db.polls.find_one({"_id": ObjectId(poll_id)})
    if not poll:
        raise HTTPException(status_code=404, detail="Poll not found")
    return serialize_doc(poll)


@router.get("/event/{event_id}")
async def get_event_polls(event_id: str):
    db = get_database()
    cursor = db.polls.find({"event_id": event_id}).sort("created_at", -1)
    polls = await cursor.to_list(length=50)
    return {"polls": serialize_docs(polls)}


@router.post("/{poll_id}/close")
async def close_poll(poll_id: str, current_user: dict = Depends(require_role("organizer", "staff", "super_admin"))):
    db = get_database()
    await db.polls.update_one({"_id": ObjectId(poll_id)}, {"$set": {"status": "closed"}})
    return {"message": "Poll closed"}


# ─── Q&A Questions ───────────────────────────────
@router.post("/questions", status_code=201)
async def ask_question(req: CreateQuestionRequest, current_user: dict = Depends(get_current_user)):
    db = get_database()
    question_doc = {
        "event_id": req.event_id,
        "session_id": req.session_id,
        "user_id": current_user["_id"],
        "user_name": f"{current_user.get('first_name', '')} {current_user.get('last_name', '')}",
        "text": req.text,
        "upvotes": 0,
        "upvoted_by": [],
        "is_answered": False,
        "is_moderated": True,
        "is_hidden": False,
        "created_at": datetime.utcnow(),
    }
    result = await db.questions.insert_one(question_doc)
    question_doc["_id"] = str(result.inserted_id)
    return question_doc


@router.post("/questions/{question_id}/upvote")
async def upvote_question(question_id: str, current_user: dict = Depends(get_current_user)):
    db = get_database()
    question = await db.questions.find_one({"_id": ObjectId(question_id)})
    if not question:
        raise HTTPException(status_code=404, detail="Question not found")

    if current_user["_id"] in question.get("upvoted_by", []):
        # Remove upvote
        await db.questions.update_one(
            {"_id": ObjectId(question_id)},
            {"$inc": {"upvotes": -1}, "$pull": {"upvoted_by": current_user["_id"]}},
        )
        return {"message": "Upvote removed"}
    else:
        await db.questions.update_one(
            {"_id": ObjectId(question_id)},
            {"$inc": {"upvotes": 1}, "$push": {"upvoted_by": current_user["_id"]}},
        )
        return {"message": "Upvoted"}


@router.get("/questions/event/{event_id}")
async def get_event_questions(event_id: str, sort: str = "top"):
    db = get_database()
    sort_field = "upvotes" if sort == "top" else "created_at"
    cursor = db.questions.find({"event_id": event_id, "is_hidden": False}).sort(sort_field, -1)
    questions = await cursor.to_list(length=100)
    return {"questions": serialize_docs(questions)}
