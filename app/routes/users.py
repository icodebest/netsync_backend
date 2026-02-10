"""
User Routes - Profile management, settings, sessions, and accessibility preferences.
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime
from bson import ObjectId

from app.database import get_database
from app.utils.security import get_current_user, hash_password, verify_password
from app.utils.helpers import serialize_doc

router = APIRouter(prefix="/users")


class UpdateProfileRequest(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    phone: Optional[str] = None
    company: Optional[str] = None
    job_title: Optional[str] = None
    bio: Optional[str] = None
    avatar_url: Optional[str] = None
    interests: Optional[List[str]] = None
    skills: Optional[List[str]] = None
    industry: Optional[str] = None
    linkedin_url: Optional[str] = None
    twitter_url: Optional[str] = None


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class AccessibilityRequest(BaseModel):
    font_size: Optional[int] = None
    high_contrast: Optional[bool] = None
    screen_reader_mode: Optional[bool] = None
    voice_navigation: Optional[bool] = None


class Toggle2FARequest(BaseModel):
    enabled: bool


@router.get("/me")
async def get_profile(current_user: dict = Depends(get_current_user)):
    """Get current user profile."""
    user = dict(current_user)
    user.pop("password_hash", None)
    user.pop("two_factor_secret", None)
    user.pop("email_verification_token", None)
    user.pop("password_reset_token", None)
    user.pop("password_reset_expires", None)
    return user


@router.put("/me")
async def update_profile(req: UpdateProfileRequest, current_user: dict = Depends(get_current_user)):
    """Update user profile."""
    db = get_database()
    update_data = {k: v for k, v in req.model_dump().items() if v is not None}
    update_data["updated_at"] = datetime.utcnow()

    await db.users.update_one(
        {"_id": ObjectId(current_user["_id"])},
        {"$set": update_data},
    )
    return {"message": "Profile updated successfully"}


@router.post("/me/change-password")
async def change_password(req: ChangePasswordRequest, current_user: dict = Depends(get_current_user)):
    """Change user password."""
    if not verify_password(req.current_password, current_user.get("password_hash", "")):
        raise HTTPException(status_code=400, detail="Current password is incorrect")

    db = get_database()
    await db.users.update_one(
        {"_id": ObjectId(current_user["_id"])},
        {
            "$set": {
                "password_hash": hash_password(req.new_password),
                "last_password_change": datetime.utcnow(),
                "updated_at": datetime.utcnow(),
            }
        },
    )
    return {"message": "Password changed successfully"}


@router.put("/me/accessibility")
async def update_accessibility(req: AccessibilityRequest, current_user: dict = Depends(get_current_user)):
    """Update accessibility preferences."""
    db = get_database()
    update_data = {k: v for k, v in req.model_dump().items() if v is not None}
    update_data["updated_at"] = datetime.utcnow()

    await db.users.update_one(
        {"_id": ObjectId(current_user["_id"])},
        {"$set": update_data},
    )
    return {"message": "Accessibility settings updated"}


@router.post("/me/2fa")
async def toggle_2fa(req: Toggle2FARequest, current_user: dict = Depends(get_current_user)):
    """Enable or disable 2FA."""
    db = get_database()
    await db.users.update_one(
        {"_id": ObjectId(current_user["_id"])},
        {
            "$set": {
                "two_factor_enabled": req.enabled,
                "updated_at": datetime.utcnow(),
            }
        },
    )
    state = "enabled" if req.enabled else "disabled"
    return {"message": f"Two-factor authentication {state}"}


@router.get("/me/sessions")
async def get_active_sessions(current_user: dict = Depends(get_current_user)):
    """Get user's active login sessions."""
    return {"sessions": current_user.get("active_sessions", [])}


@router.delete("/me/sessions/{session_index}")
async def logout_session(session_index: int, current_user: dict = Depends(get_current_user)):
    """Logout a specific session."""
    db = get_database()
    sessions = current_user.get("active_sessions", [])
    if 0 <= session_index < len(sessions):
        sessions.pop(session_index)
        await db.users.update_one(
            {"_id": ObjectId(current_user["_id"])},
            {"$set": {"active_sessions": sessions}},
        )
    return {"message": "Session logged out"}
