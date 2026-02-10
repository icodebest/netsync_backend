"""
Attendance Routes - Face recognition enrollment, verification, and check-in.
Staff can enroll attendee faces (single or bulk) and verify via face recognition at entry.
"""

from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Query, Form
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime
from bson import ObjectId
import logging

from app.database import get_database
from app.utils.security import get_current_user, require_role
from app.utils.helpers import serialize_doc, serialize_docs
from app.services.face_recognition_service import (
    extract_embedding_from_bytes,
    verify_face,
    find_best_match,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/attendance")


# ─── Enroll a single attendee face ───────────────────────
@router.post("/enroll")
async def enroll_face(
    event_id: str = Form(...),
    user_id: str = Form(...),
    first_name: str = Form(""),
    last_name: str = Form(""),
    email: str = Form(""),
    ticket_tier: str = Form("general"),
    file: UploadFile = File(...),
    current_user: dict = Depends(require_role("organizer", "staff", "super_admin")),
):
    """
    Enroll an attendee's face for an event.
    Staff uploads a clear photo of the attendee's face.
    Extracts the 512-d embedding and stores it in the database.
    """
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="File must be an image")

    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Image too large (max 10MB)")

    try:
        embedding = extract_embedding_from_bytes(content)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    db = get_database()

    # Check if already enrolled for this event
    existing = await db.face_enrollments.find_one({
        "event_id": event_id,
        "user_id": user_id,
    })

    enrollment_doc = {
        "event_id": event_id,
        "user_id": user_id,
        "first_name": first_name,
        "last_name": last_name,
        "email": email,
        "ticket_tier": ticket_tier,
        "face_embedding": embedding,
        "enrolled_by": current_user["_id"],
        "updated_at": datetime.utcnow(),
    }

    if existing:
        await db.face_enrollments.update_one(
            {"_id": existing["_id"]},
            {"$set": enrollment_doc},
        )
        enrollment_doc["_id"] = str(existing["_id"])
        msg = "Face enrollment updated"
    else:
        enrollment_doc["created_at"] = datetime.utcnow()
        result = await db.face_enrollments.insert_one(enrollment_doc)
        enrollment_doc["_id"] = str(result.inserted_id)
        msg = "Face enrolled successfully"

    return {
        "message": msg,
        "enrollment_id": enrollment_doc["_id"],
        "user_id": user_id,
        "name": f"{first_name} {last_name}".strip(),
    }


# ─── Bulk enroll attendee faces ──────────────────────────
@router.post("/enroll-bulk")
async def enroll_faces_bulk(
    event_id: str = Form(...),
    user_ids: str = Form(..., description="Comma-separated user IDs"),
    first_names: str = Form("", description="Comma-separated first names"),
    last_names: str = Form("", description="Comma-separated last names"),
    emails: str = Form("", description="Comma-separated emails"),
    files: List[UploadFile] = File(...),
    current_user: dict = Depends(require_role("organizer", "staff", "super_admin")),
):
    """
    Bulk enroll multiple attendee faces.
    Each file corresponds to the user_id at the same index.
    """
    uid_list = [u.strip() for u in user_ids.split(",") if u.strip()]
    fn_list = [n.strip() for n in first_names.split(",")] if first_names else []
    ln_list = [n.strip() for n in last_names.split(",")] if last_names else []
    em_list = [e.strip() for e in emails.split(",")] if emails else []

    if len(files) != len(uid_list):
        raise HTTPException(
            status_code=400,
            detail=f"Number of files ({len(files)}) must match number of user_ids ({len(uid_list)})",
        )

    db = get_database()
    results = []

    for i, (file, uid) in enumerate(zip(files, uid_list)):
        fname = fn_list[i] if i < len(fn_list) else ""
        lname = ln_list[i] if i < len(ln_list) else ""
        email = em_list[i] if i < len(em_list) else ""

        try:
            content = await file.read()
            if not file.content_type or not file.content_type.startswith("image/"):
                results.append({"user_id": uid, "status": "error", "message": "Not an image file"})
                continue

            embedding = extract_embedding_from_bytes(content)

            existing = await db.face_enrollments.find_one({
                "event_id": event_id,
                "user_id": uid,
            })

            doc = {
                "event_id": event_id,
                "user_id": uid,
                "first_name": fname,
                "last_name": lname,
                "email": email,
                "ticket_tier": "general",
                "face_embedding": embedding,
                "enrolled_by": current_user["_id"],
                "updated_at": datetime.utcnow(),
            }

            if existing:
                await db.face_enrollments.update_one({"_id": existing["_id"]}, {"$set": doc})
                results.append({"user_id": uid, "status": "updated", "name": f"{fname} {lname}".strip()})
            else:
                doc["created_at"] = datetime.utcnow()
                await db.face_enrollments.insert_one(doc)
                results.append({"user_id": uid, "status": "enrolled", "name": f"{fname} {lname}".strip()})

        except ValueError as e:
            results.append({"user_id": uid, "status": "error", "message": str(e)})
        except Exception as e:
            logger.error(f"Bulk enroll error for {uid}: {e}")
            results.append({"user_id": uid, "status": "error", "message": "Processing failed"})

    enrolled = sum(1 for r in results if r["status"] in ("enrolled", "updated"))
    failed = sum(1 for r in results if r["status"] == "error")

    return {
        "message": f"Bulk enrollment complete: {enrolled} succeeded, {failed} failed",
        "total": len(results),
        "enrolled": enrolled,
        "failed": failed,
        "results": results,
    }


# ─── Verify face and check in ───────────────────────────
@router.post("/verify")
async def verify_and_checkin(
    event_id: str = Form(...),
    file: UploadFile = File(...),
    auto_checkin: bool = Form(True),
    current_user: dict = Depends(require_role("organizer", "staff", "super_admin")),
):
    """
    Verify an attendee by face recognition.
    Compares the uploaded photo against all enrolled faces for the event.
    If matched and auto_checkin is True, marks the attendee as checked in.
    """
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="File must be an image")

    content = await file.read()

    try:
        live_embedding = extract_embedding_from_bytes(content)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    db = get_database()

    # Get all enrolled faces for this event
    enrollments = await db.face_enrollments.find({"event_id": event_id}).to_list(5000)

    if not enrollments:
        raise HTTPException(status_code=404, detail="No faces enrolled for this event")

    # Find best match
    match_result = find_best_match(live_embedding, enrollments)

    if match_result.get("matched") and auto_checkin:
        user_id = match_result["user_id"]

        # Find registration and check in
        registration = await db.registrations.find_one({
            "event_id": event_id,
            "user_id": user_id,
        })

        if registration:
            if not registration.get("is_checked_in"):
                await db.registrations.update_one(
                    {"_id": registration["_id"]},
                    {"$set": {
                        "is_checked_in": True,
                        "checked_in_at": datetime.utcnow(),
                        "checked_in_method": "face_recognition",
                    }},
                )
                await db.events.update_one(
                    {"_id": ObjectId(event_id)},
                    {"$inc": {"total_checked_in": 1}},
                )
                match_result["checked_in"] = True
                match_result["check_in_time"] = datetime.utcnow().isoformat()
            else:
                match_result["checked_in"] = True
                match_result["already_checked_in"] = True
                match_result["check_in_time"] = str(registration.get("checked_in_at", ""))
        else:
            match_result["checked_in"] = False
            match_result["warning"] = "Face matched but no registration found for this event"

        # Log attendance
        await db.attendance_log.insert_one({
            "event_id": event_id,
            "user_id": user_id,
            "name": f"{match_result.get('first_name', '')} {match_result.get('last_name', '')}".strip(),
            "verified": True,
            "confidence": match_result["confidence_percent"],
            "method": "face_recognition",
            "checked_in_by": current_user["_id"],
            "timestamp": datetime.utcnow(),
        })

    elif not match_result.get("matched"):
        # Log failed attempt
        await db.attendance_log.insert_one({
            "event_id": event_id,
            "user_id": None,
            "name": "Unknown",
            "verified": False,
            "confidence": match_result.get("confidence_percent", 0),
            "method": "face_recognition",
            "checked_in_by": current_user["_id"],
            "timestamp": datetime.utcnow(),
        })

    return match_result


# ─── List enrolled faces for an event ────────────────────
@router.get("/enrollments/{event_id}")
async def list_enrollments(
    event_id: str,
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    search: Optional[str] = None,
    current_user: dict = Depends(require_role("organizer", "staff", "super_admin")),
):
    """List all enrolled attendees for an event (without embeddings for performance)."""
    db = get_database()

    query = {"event_id": event_id}
    if search:
        query["$or"] = [
            {"first_name": {"$regex": search, "$options": "i"}},
            {"last_name": {"$regex": search, "$options": "i"}},
            {"email": {"$regex": search, "$options": "i"}},
        ]

    skip = (page - 1) * limit

    # Project without face_embedding (too large)
    cursor = db.face_enrollments.find(
        query,
        {"face_embedding": 0},
    ).skip(skip).limit(limit).sort("created_at", -1)

    enrollments = await cursor.to_list(length=limit)
    total = await db.face_enrollments.count_documents(query)

    return {
        "enrollments": serialize_docs(enrollments),
        "total": total,
        "page": page,
        "pages": (total + limit - 1) // limit,
    }


# ─── Delete an enrollment ────────────────────────────────
@router.delete("/enrollments/{enrollment_id}")
async def delete_enrollment(
    enrollment_id: str,
    current_user: dict = Depends(require_role("organizer", "staff", "super_admin")),
):
    """Remove a face enrollment."""
    db = get_database()
    result = await db.face_enrollments.delete_one({"_id": ObjectId(enrollment_id)})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Enrollment not found")
    return {"message": "Enrollment deleted"}


# ─── Attendance log for an event ─────────────────────────
@router.get("/log/{event_id}")
async def get_attendance_log(
    event_id: str,
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    current_user: dict = Depends(require_role("organizer", "staff", "super_admin")),
):
    """Get the face recognition attendance log for an event."""
    db = get_database()
    skip = (page - 1) * limit

    cursor = db.attendance_log.find(
        {"event_id": event_id}
    ).skip(skip).limit(limit).sort("timestamp", -1)

    logs = await cursor.to_list(length=limit)
    total = await db.attendance_log.count_documents({"event_id": event_id})

    return {
        "logs": serialize_docs(logs),
        "total": total,
        "page": page,
        "pages": (total + limit - 1) // limit,
    }


# ─── Attendance stats for an event ───────────────────────
@router.get("/stats/{event_id}")
async def get_attendance_stats(
    event_id: str,
    current_user: dict = Depends(require_role("organizer", "staff", "super_admin")),
):
    """Get face recognition attendance statistics for an event."""
    db = get_database()

    total_enrolled = await db.face_enrollments.count_documents({"event_id": event_id})
    total_verified = await db.attendance_log.count_documents({"event_id": event_id, "verified": True})
    total_failed = await db.attendance_log.count_documents({"event_id": event_id, "verified": False})
    total_registered = await db.registrations.count_documents({"event_id": event_id})
    total_checked_in = await db.registrations.count_documents({"event_id": event_id, "is_checked_in": True})

    return {
        "total_enrolled": total_enrolled,
        "total_verified": total_verified,
        "total_failed": total_failed,
        "total_registered": total_registered,
        "total_checked_in": total_checked_in,
        "check_in_rate": round(total_checked_in / total_registered * 100, 1) if total_registered > 0 else 0,
    }
