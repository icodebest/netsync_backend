"""
Admin Routes - Super admin platform management, system health, and organization management.
"""

from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional
from datetime import datetime
from bson import ObjectId
import csv
import io

from app.database import get_database
from app.utils.security import require_role
from app.utils.helpers import serialize_doc, serialize_docs

router = APIRouter(prefix="/admin")


@router.get("/dashboard")
async def admin_dashboard(current_user: dict = Depends(require_role("super_admin"))):
    """Super admin dashboard with global KPIs."""
    db = get_database()

    total_users = await db.users.count_documents({})
    total_events = await db.events.count_documents({})
    active_events = await db.events.count_documents({"status": {"$in": ["published", "live"]}})
    total_registrations = await db.registrations.count_documents({})

    # System health (mock for demo)
    system_health = {
        "uptime": 99.98,
        "cpu_usage": 34,
        "memory_usage": 62,
        "db_connections": 18,
        "avg_response_time_ms": 45,
    }

    return {
        "total_users": total_users,
        "total_events": total_events,
        "active_events": active_events,
        "total_registrations": total_registrations,
        "system_health": system_health,
    }


@router.get("/users")
async def list_users(
    page: int = 1,
    limit: int = 50,
    role: Optional[str] = None,
    search: Optional[str] = None,
    current_user: dict = Depends(require_role("super_admin")),
):
    """List all platform users."""
    db = get_database()
    skip = (max(1, page) - 1) * limit
    query = {}
    if role:
        query["role"] = role
    if search:
        query["$or"] = [
            {"email": {"$regex": search, "$options": "i"}},
            {"first_name": {"$regex": search, "$options": "i"}},
            {"last_name": {"$regex": search, "$options": "i"}},
        ]

    cursor = db.users.find(query, {"password_hash": 0, "two_factor_secret": 0}).skip(skip).limit(limit)
    users = await cursor.to_list(length=limit)
    total = await db.users.count_documents(query)

    return {"users": serialize_docs(users), "total": total, "page": page}


@router.put("/users/{user_id}/role")
async def update_user_role(
    user_id: str,
    role: str,
    current_user: dict = Depends(require_role("super_admin")),
):
    """Update a user's role."""
    valid_roles = ["super_admin", "organizer", "staff", "attendee"]
    if role not in valid_roles:
        raise HTTPException(status_code=400, detail=f"Invalid role. Must be one of: {valid_roles}")

    db = get_database()
    result = await db.users.update_one(
        {"_id": ObjectId(user_id)},
        {"$set": {"role": role, "updated_at": datetime.utcnow()}},
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    return {"message": f"User role updated to {role}"}


@router.put("/users/{user_id}/status")
async def toggle_user_status(
    user_id: str,
    active: bool,
    current_user: dict = Depends(require_role("super_admin")),
):
    """Activate or deactivate a user."""
    db = get_database()
    result = await db.users.update_one(
        {"_id": ObjectId(user_id)},
        {"$set": {"is_active": active, "updated_at": datetime.utcnow()}},
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    status = "activated" if active else "deactivated"
    return {"message": f"User {status}"}


@router.get("/system/alerts")
async def system_alerts(current_user: dict = Depends(require_role("super_admin"))):
    """Get system alerts and notifications."""
    # In production, these would come from monitoring systems
    return {
        "alerts": [
            {
                "severity": "info",
                "title": "System Updated",
                "message": "NetSync v1.0.0 deployed successfully",
                "timestamp": datetime.utcnow().isoformat(),
            },
        ]
    }


@router.get("/deployment")
async def deployment_status(current_user: dict = Depends(require_role("super_admin", "staff"))):
    """Get deployment and infrastructure status."""
    return {
        "status": "healthy",
        "uptime_percentage": 99.998,
        "active_deployments": 3,
        "avg_build_time_seconds": 42,
        "lighthouse_score": 92,
        "services": [
            {"name": "API Gateway", "status": "healthy", "version": "1.0.0"},
            {"name": "Auth Service", "status": "healthy", "version": "1.0.0"},
            {"name": "Event Service", "status": "healthy", "version": "1.0.0"},
            {"name": "AI Service", "status": "healthy", "version": "1.0.0"},
            {"name": "WebSocket", "status": "healthy", "version": "1.0.0"},
            {"name": "MongoDB", "status": "healthy", "version": "7.0"},
            {"name": "Redis Cache", "status": "healthy", "version": "7.2"},
            {"name": "S3 Storage", "status": "healthy", "version": "latest"},
        ],
        "pipeline": ["Build ✓", "Test ✓", "Deploy ✓", "Verify ✓"],
    }


@router.get("/users/export")
async def export_users(
    role: Optional[str] = None,
    format: str = "csv",
    current_user: dict = Depends(require_role("super_admin")),
):
    """Export all users as CSV or JSON download."""
    db = get_database()
    query = {}
    if role and role != "all":
        query["role"] = role

    users = await db.users.find(
        query, {"password_hash": 0, "two_factor_secret": 0}
    ).to_list(10000)

    serialized = serialize_docs(users)

    if format == "json":
        import json
        content = json.dumps(serialized, indent=2, default=str)
        return StreamingResponse(
            io.BytesIO(content.encode()),
            media_type="application/json",
            headers={"Content-Disposition": "attachment; filename=netsync_users.json"},
        )

    # CSV format
    output = io.StringIO()
    fieldnames = [
        "id", "email", "first_name", "last_name", "role",
        "company", "job_title", "industry", "is_active",
        "created_at", "last_login",
    ]
    writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
    writer.writeheader()
    for u in serialized:
        writer.writerow({
            "id": u.get("_id", ""),
            "email": u.get("email", ""),
            "first_name": u.get("first_name", ""),
            "last_name": u.get("last_name", ""),
            "role": u.get("role", ""),
            "company": u.get("company", ""),
            "job_title": u.get("job_title", ""),
            "industry": u.get("industry", ""),
            "is_active": u.get("is_active", True),
            "created_at": u.get("created_at", ""),
            "last_login": u.get("last_login", ""),
        })
    csv_content = output.getvalue()
    return StreamingResponse(
        io.BytesIO(csv_content.encode()),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=netsync_users.csv"},
    )
