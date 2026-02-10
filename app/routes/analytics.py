"""
Analytics Routes - Event analytics, KPIs, and AI-powered insights.
"""

from fastapi import APIRouter, HTTPException, Depends
from typing import Optional
from bson import ObjectId

from app.database import get_database
from app.utils.security import require_role
from app.services.openai_service import OpenAIService

router = APIRouter(prefix="/analytics")


@router.get("/organizer/overview")
async def organizer_overview(current_user: dict = Depends(require_role("organizer", "super_admin"))):
    """Get organizer-level KPI overview."""
    db = get_database()
    user_id = current_user["_id"]

    total_events = await db.events.count_documents({"organizer_id": user_id})

    pipeline = [
        {"$match": {"organizer_id": user_id}},
        {"$group": {"_id": None, "total_regs": {"$sum": "$total_registrations"}, "total_checkins": {"$sum": "$total_checked_in"}}},
    ]
    agg = await db.events.aggregate(pipeline).to_list(1)

    total_regs = agg[0]["total_regs"] if agg else 0
    total_checkins = agg[0]["total_checkins"] if agg else 0
    attendance_rate = round((total_checkins / total_regs * 100), 1) if total_regs > 0 else 0

    # Revenue from registrations
    rev_pipeline = [
        {"$lookup": {"from": "events", "localField": "event_id", "foreignField": "_id", "as": "event_info"}},
        {"$match": {"payment_status": "completed"}},
        {"$group": {"_id": None, "total": {"$sum": "$amount_paid"}}},
    ]

    return {
        "total_events": total_events,
        "total_registrations": total_regs,
        "total_checked_in": total_checkins,
        "attendance_rate": attendance_rate,
        "revenue": 0,  # Simplified for now
    }


@router.get("/event/{event_id}")
async def event_analytics(
    event_id: str,
    current_user: dict = Depends(require_role("organizer", "super_admin")),
):
    """Get analytics for a specific event."""
    db = get_database()
    event = await db.events.find_one({"_id": ObjectId(event_id)})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    # Registration stats
    total_regs = await db.registrations.count_documents({"event_id": event_id})
    checked_in = await db.registrations.count_documents({"event_id": event_id, "is_checked_in": True})

    # Ticket tier breakdown
    tier_pipeline = [
        {"$match": {"event_id": event_id}},
        {"$group": {"_id": "$ticket_tier", "count": {"$sum": 1}, "revenue": {"$sum": "$amount_paid"}}},
    ]
    tier_stats = await db.registrations.aggregate(tier_pipeline).to_list(10)

    # Session popularity
    session_count = await db.sessions.count_documents({"event_id": event_id})

    return {
        "event_id": event_id,
        "event_title": event["title"],
        "total_registrations": total_regs,
        "total_checked_in": checked_in,
        "attendance_rate": round((checked_in / total_regs * 100), 1) if total_regs > 0 else 0,
        "ticket_breakdown": tier_stats,
        "total_sessions": session_count,
        "max_attendees": event.get("max_attendees"),
    }


@router.get("/event/{event_id}/insights")
async def event_insights(
    event_id: str,
    current_user: dict = Depends(require_role("organizer", "super_admin")),
):
    """Get AI-generated insights for an event."""
    db = get_database()
    event = await db.events.find_one({"_id": ObjectId(event_id)})
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    total_regs = await db.registrations.count_documents({"event_id": event_id})
    checked_in = await db.registrations.count_documents({"event_id": event_id, "is_checked_in": True})
    session_count = await db.sessions.count_documents({"event_id": event_id})

    analytics_data = {
        "event_title": event["title"],
        "total_registrations": total_regs,
        "total_checked_in": checked_in,
        "total_sessions": session_count,
        "max_attendees": event.get("max_attendees"),
        "event_type": event.get("event_type"),
    }

    insights = await OpenAIService.generate_analytics_insights(analytics_data)
    return {"insights": insights}
