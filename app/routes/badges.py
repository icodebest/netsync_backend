"""
Badge Routes - Badge template management and PDF generation.
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional, List, Dict
from datetime import datetime
from bson import ObjectId

from app.database import get_database
from app.utils.security import require_role
from app.utils.helpers import serialize_doc, serialize_docs

router = APIRouter(prefix="/badges")


class BadgeFieldInput(BaseModel):
    id: str
    type: str
    label: str
    x: float = 0
    y: float = 0
    width: float = 100
    height: float = 30
    font_size: int = 14
    font_weight: str = "normal"
    color: str = "#000000"
    alignment: str = "center"


class CreateBadgeTemplateRequest(BaseModel):
    event_id: str
    name: str
    orientation: str = "vertical"
    width_inches: float = 3.5
    height_inches: float = 5.0
    dpi: int = 300
    background_color: str = "#FFFFFF"
    accent_color: str = "#f47b25"
    corner_radius: int = 12
    fields: List[BadgeFieldInput] = []
    style: Dict = {}


class UpdateBadgeTemplateRequest(BaseModel):
    name: Optional[str] = None
    fields: Optional[List[BadgeFieldInput]] = None
    background_color: Optional[str] = None
    accent_color: Optional[str] = None
    corner_radius: Optional[int] = None
    style: Optional[Dict] = None


@router.post("", status_code=201)
async def create_badge_template(
    req: CreateBadgeTemplateRequest,
    current_user: dict = Depends(require_role("organizer", "super_admin")),
):
    db = get_database()
    template_doc = {
        "event_id": req.event_id,
        "name": req.name,
        "orientation": req.orientation,
        "width_inches": req.width_inches,
        "height_inches": req.height_inches,
        "dpi": req.dpi,
        "background_color": req.background_color,
        "accent_color": req.accent_color,
        "corner_radius": req.corner_radius,
        "fields": [f.model_dump() for f in req.fields],
        "style": req.style,
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow(),
    }
    result = await db.badge_templates.insert_one(template_doc)
    template_doc["_id"] = str(result.inserted_id)
    return template_doc


@router.get("/event/{event_id}")
async def get_event_badges(event_id: str):
    db = get_database()
    cursor = db.badge_templates.find({"event_id": event_id})
    templates = await cursor.to_list(length=20)
    return {"templates": serialize_docs(templates)}


@router.get("/{template_id}")
async def get_badge_template(template_id: str):
    db = get_database()
    template = await db.badge_templates.find_one({"_id": ObjectId(template_id)})
    if not template:
        raise HTTPException(status_code=404, detail="Badge template not found")
    return serialize_doc(template)


@router.put("/{template_id}")
async def update_badge_template(
    template_id: str,
    req: UpdateBadgeTemplateRequest,
    current_user: dict = Depends(require_role("organizer", "super_admin")),
):
    db = get_database()
    update_data = {k: v for k, v in req.model_dump().items() if v is not None}
    if "fields" in update_data:
        update_data["fields"] = [f if isinstance(f, dict) else f.model_dump() for f in update_data["fields"]]
    update_data["updated_at"] = datetime.utcnow()

    await db.badge_templates.update_one({"_id": ObjectId(template_id)}, {"$set": update_data})
    updated = await db.badge_templates.find_one({"_id": ObjectId(template_id)})
    return serialize_doc(updated)
