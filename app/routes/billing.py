"""
Billing Routes - Plans, invoices, and payment methods management.
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime
from bson import ObjectId

from app.database import get_database
from app.utils.security import get_current_user, require_role
from app.utils.helpers import serialize_doc, serialize_docs, generate_invoice_number

router = APIRouter(prefix="/billing")


class CreatePaymentMethodRequest(BaseModel):
    type: str  # visa, mastercard, paypal
    last_four: str
    expiry: str
    is_primary: bool = False


@router.get("/plans")
async def list_plans():
    """List available subscription plans."""
    db = get_database()
    cursor = db.plans.find({"is_active": True})
    plans = await cursor.to_list(length=10)
    if not plans:
        # Return default plans if none exist
        return {
            "plans": [
                {
                    "name": "Free",
                    "tier": "free",
                    "price_monthly": 0,
                    "max_seats": 5,
                    "max_events": 3,
                    "max_ai_credits": 100,
                    "features": ["Basic event creation", "Up to 50 attendees", "Email support"],
                },
                {
                    "name": "Professional",
                    "tier": "professional",
                    "price_monthly": 99,
                    "max_seats": 15,
                    "max_events": 20,
                    "max_ai_credits": 500,
                    "features": ["AI matchmaking", "Analytics dashboard", "Custom branding", "Priority support"],
                },
                {
                    "name": "Enterprise",
                    "tier": "enterprise",
                    "price_monthly": 499,
                    "max_seats": 100,
                    "max_events": -1,
                    "max_ai_credits": 5000,
                    "features": ["Unlimited events", "SSO", "Dedicated support", "Custom integrations", "SLA"],
                },
            ]
        }
    return {"plans": serialize_docs(plans)}


@router.get("/invoices")
async def get_invoices(current_user: dict = Depends(get_current_user)):
    db = get_database()
    cursor = db.invoices.find({"user_id": current_user["_id"]}).sort("created_at", -1)
    invoices = await cursor.to_list(length=50)
    return {"invoices": serialize_docs(invoices)}


@router.get("/invoices/{invoice_id}")
async def get_invoice(invoice_id: str, current_user: dict = Depends(get_current_user)):
    db = get_database()
    invoice = await db.invoices.find_one({"_id": ObjectId(invoice_id), "user_id": current_user["_id"]})
    if not invoice:
        raise HTTPException(status_code=404, detail="Invoice not found")
    return serialize_doc(invoice)


@router.get("/payment-methods")
async def get_payment_methods(current_user: dict = Depends(get_current_user)):
    db = get_database()
    cursor = db.payment_methods.find({"user_id": current_user["_id"]})
    methods = await cursor.to_list(length=10)
    return {"payment_methods": serialize_docs(methods)}


@router.post("/payment-methods", status_code=201)
async def add_payment_method(req: CreatePaymentMethodRequest, current_user: dict = Depends(get_current_user)):
    db = get_database()

    if req.is_primary:
        # Unset existing primary
        await db.payment_methods.update_many(
            {"user_id": current_user["_id"]},
            {"$set": {"is_primary": False}},
        )

    method_doc = {
        "user_id": current_user["_id"],
        "type": req.type,
        "last_four": req.last_four,
        "expiry": req.expiry,
        "is_primary": req.is_primary,
        "created_at": datetime.utcnow(),
    }
    result = await db.payment_methods.insert_one(method_doc)
    method_doc["_id"] = str(result.inserted_id)
    return method_doc


@router.get("/usage")
async def get_usage(current_user: dict = Depends(get_current_user)):
    """Get current plan usage for the user."""
    db = get_database()
    event_count = await db.events.count_documents({"organizer_id": current_user["_id"]})
    return {
        "seats_used": 1,
        "events_created": event_count,
        "ai_credits_used": 0,
    }
