"""
Ticket Routes - Ticket types, registration, check-in, and QR code generation.
"""

from fastapi import APIRouter, HTTPException, Depends, Query
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime
from bson import ObjectId

from app.database import get_database
from app.utils.security import get_current_user, require_role
from app.utils.helpers import serialize_doc, serialize_docs, generate_ticket_id, paginate_params
from app.services.email_service import EmailService

router = APIRouter(prefix="/tickets")


class CreateTicketTypeRequest(BaseModel):
    event_id: str
    name: str
    tier: str = "general"
    price: float = 0.0
    currency: str = "USD"
    description: Optional[str] = None
    max_quantity: Optional[int] = None
    sale_start: Optional[datetime] = None
    sale_end: Optional[datetime] = None


class RegisterRequest(BaseModel):
    event_id: str
    ticket_id: str
    payment_method: Optional[str] = None


class CheckInRequest(BaseModel):
    registration_id: str


# ─── Ticket Type Management ─────────────────────
@router.post("/types", status_code=201)
async def create_ticket_type(
    req: CreateTicketTypeRequest,
    current_user: dict = Depends(require_role("organizer", "super_admin")),
):
    db = get_database()
    ticket_doc = {
        "event_id": req.event_id,
        "name": req.name,
        "tier": req.tier,
        "price": req.price,
        "currency": req.currency,
        "description": req.description,
        "max_quantity": req.max_quantity,
        "sold_count": 0,
        "sale_start": req.sale_start,
        "sale_end": req.sale_end,
        "is_active": True,
        "created_at": datetime.utcnow(),
    }
    result = await db.tickets.insert_one(ticket_doc)
    ticket_doc["_id"] = str(result.inserted_id)
    return ticket_doc


@router.get("/types")
async def list_ticket_types(event_id: str):
    db = get_database()
    cursor = db.tickets.find({"event_id": event_id, "is_active": True})
    tickets = await cursor.to_list(length=20)
    return {"tickets": serialize_docs(tickets)}


# ─── Registration ────────────────────────────────
@router.post("/register", status_code=201)
async def register_for_event(req: RegisterRequest, current_user: dict = Depends(get_current_user)):
    db = get_database()

    # Check if already registered
    existing = await db.registrations.find_one({
        "user_id": current_user["_id"],
        "event_id": req.event_id,
    })
    if existing:
        raise HTTPException(status_code=400, detail="Already registered for this event")

    # Get ticket details
    ticket = await db.tickets.find_one({"_id": ObjectId(req.ticket_id)})
    if not ticket:
        raise HTTPException(status_code=404, detail="Ticket type not found")

    if ticket.get("max_quantity") and ticket["sold_count"] >= ticket["max_quantity"]:
        raise HTTPException(status_code=400, detail="Ticket sold out")

    ticket_uid = generate_ticket_id()
    registration_doc = {
        "user_id": current_user["_id"],
        "event_id": req.event_id,
        "ticket_id": req.ticket_id,
        "ticket_tier": ticket["tier"],
        "ticket_uid": ticket_uid,
        "amount_paid": ticket["price"],
        "payment_status": "completed" if ticket["price"] == 0 else "pending",
        "payment_method": req.payment_method,
        "is_checked_in": False,
        "selected_sessions": [],
        "bookmarked_sessions": [],
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
    }

    result = await db.registrations.insert_one(registration_doc)
    registration_doc["_id"] = str(result.inserted_id)

    # Update counters
    await db.tickets.update_one({"_id": ObjectId(req.ticket_id)}, {"$inc": {"sold_count": 1}})
    await db.events.update_one({"_id": ObjectId(req.event_id)}, {"$inc": {"total_registrations": 1}})

    # Send confirmation email
    event = await db.events.find_one({"_id": ObjectId(req.event_id)})
    if event:
        await EmailService.send_registration_confirmation(
            current_user["email"],
            event["title"],
            ticket_uid,
        )

    return registration_doc


@router.get("/my-registrations")
async def get_my_registrations(current_user: dict = Depends(get_current_user)):
    db = get_database()
    cursor = db.registrations.find({"user_id": current_user["_id"]}).sort("created_at", -1)
    registrations = await cursor.to_list(length=50)
    return {"registrations": serialize_docs(registrations)}


@router.get("/event/{event_id}/registrations")
async def get_event_registrations(
    event_id: str,
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    current_user: dict = Depends(require_role("organizer", "staff", "super_admin")),
):
    db = get_database()
    skip, limit = paginate_params(page, limit)
    cursor = db.registrations.find({"event_id": event_id}).skip(skip).limit(limit)
    registrations = await cursor.to_list(length=limit)
    total = await db.registrations.count_documents({"event_id": event_id})
    return {"registrations": serialize_docs(registrations), "total": total}


# ─── Check-in ────────────────────────────────────
@router.post("/check-in")
async def check_in(
    req: CheckInRequest,
    current_user: dict = Depends(require_role("organizer", "staff", "super_admin")),
):
    db = get_database()
    result = await db.registrations.update_one(
        {"_id": ObjectId(req.registration_id)},
        {"$set": {"is_checked_in": True, "checked_in_at": datetime.utcnow()}},
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Registration not found")

    reg = await db.registrations.find_one({"_id": ObjectId(req.registration_id)})
    await db.events.update_one(
        {"_id": ObjectId(reg["event_id"])},
        {"$inc": {"total_checked_in": 1}},
    )
    return {"message": "Check-in successful"}


# ─── Session Selection ───────────────────────────
@router.post("/registrations/{reg_id}/sessions")
async def update_selected_sessions(
    reg_id: str,
    session_ids: List[str],
    current_user: dict = Depends(get_current_user),
):
    db = get_database()
    await db.registrations.update_one(
        {"_id": ObjectId(reg_id), "user_id": current_user["_id"]},
        {"$set": {"selected_sessions": session_ids, "updated_at": datetime.utcnow()}},
    )
    return {"message": "Sessions updated"}


# ─── QR Ticket ───────────────────────────────────
@router.get("/my-qr/{registration_id}")
async def get_qr_ticket(registration_id: str, current_user: dict = Depends(get_current_user)):
    """Generate QR code for a registration ticket."""
    import qrcode
    import io
    import base64
    import json

    db = get_database()
    reg = await db.registrations.find_one({
        "_id": ObjectId(registration_id),
        "user_id": current_user["_id"],
    })
    if not reg:
        raise HTTPException(status_code=404, detail="Registration not found")

    event = await db.events.find_one({"_id": ObjectId(reg["event_id"])})
    event_title = event["title"] if event else "Unknown Event"

    qr_data = json.dumps({
        "ticket_uid": reg.get("ticket_uid", ""),
        "registration_id": str(reg["_id"]),
        "event_id": reg["event_id"],
        "user_id": current_user["_id"],
        "name": f"{current_user.get('first_name', '')} {current_user.get('last_name', '')}",
        "tier": reg.get("ticket_tier", "general"),
    })

    qr = qrcode.QRCode(version=1, error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=10, border=4)
    qr.add_data(qr_data)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    qr_base64 = base64.b64encode(buf.getvalue()).decode()

    return {
        "qr_image": f"data:image/png;base64,{qr_base64}",
        "ticket_uid": reg.get("ticket_uid", ""),
        "event_title": event_title,
        "tier": reg.get("ticket_tier", "general"),
        "checked_in": reg.get("is_checked_in", False),
        "registration_id": str(reg["_id"]),
    }
