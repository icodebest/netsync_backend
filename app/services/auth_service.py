"""
Auth Service - Registration, login, email verification, password reset, 2FA.
"""

from datetime import datetime, timedelta
from typing import Optional, Dict
from bson import ObjectId

from app.config import settings
from app.database import get_database
from app.utils.security import hash_password, verify_password, create_access_token, create_refresh_token
from app.utils.helpers import generate_otp, serialize_doc
from app.services.email_service import EmailService


class AuthService:
    """Authentication service for user management."""

    @staticmethod
    async def register(
        email: str,
        password: str,
        first_name: str,
        last_name: str,
        role: str = "attendee",
    ) -> Dict:
        db = get_database()

        # Check for existing user
        existing = await db.users.find_one({"email": email.lower()})
        if existing:
            raise ValueError("Email already registered")

        verification_token = generate_otp(6)
        user_doc = {
            "email": email.lower(),
            "password_hash": hash_password(password),
            "first_name": first_name,
            "last_name": last_name,
            "role": role,
            "is_verified": False,
            "is_active": True,
            "two_factor_enabled": False,
            "email_verification_token": verification_token,
            "interests": [],
            "skills": [],
            "active_sessions": [],
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow(),
        }

        result = await db.users.insert_one(user_doc)
        user_doc["_id"] = str(result.inserted_id)

        # Send verification OTP email
        await EmailService.send_verification_otp(email, verification_token)

        return {
            "id": user_doc["_id"],
            "email": email,
            "first_name": first_name,
            "last_name": last_name,
            "role": role,
            "message": "Registration successful. Please verify your email.",
        }

    @staticmethod
    async def login(email: str, password: str) -> Dict:
        db = get_database()
        user = await db.users.find_one({"email": email.lower()})

        if not user or not verify_password(password, user.get("password_hash", "")):
            raise ValueError("Invalid email or password")

        if not user.get("is_active", True):
            raise ValueError("Account is deactivated")

        if not user.get("is_verified", False):
            # Resend verification OTP
            otp = generate_otp(6)
            await db.users.update_one(
                {"_id": user["_id"]},
                {"$set": {"email_verification_token": otp, "updated_at": datetime.utcnow()}},
            )
            await EmailService.send_verification_otp(email, otp)
            raise ValueError("Email not verified. A new verification code has been sent to your email.")

        user_id = str(user["_id"])

        # Check if 2FA is enabled
        if user.get("two_factor_enabled"):
            otp = generate_otp()
            await db.users.update_one(
                {"_id": user["_id"]},
                {"$set": {"two_factor_secret": otp, "updated_at": datetime.utcnow()}},
            )
            await EmailService.send_2fa_code(email, otp)
            return {"requires_2fa": True, "user_id": user_id, "message": "2FA code sent to your email"}

        # Generate tokens
        tokens = AuthService._generate_tokens(user_id, user["role"])
        return {
            **tokens,
            "user": {
                "id": user_id,
                "email": user["email"],
                "first_name": user["first_name"],
                "last_name": user["last_name"],
                "role": user["role"],
                "avatar_url": user.get("avatar_url"),
                "is_verified": user.get("is_verified", False),
            },
        }

    @staticmethod
    async def verify_2fa(user_id: str, otp: str) -> Dict:
        db = get_database()
        user = await db.users.find_one({"_id": ObjectId(user_id)})
        if not user:
            raise ValueError("User not found")

        if user.get("two_factor_secret") != otp:
            raise ValueError("Invalid 2FA code")

        # Clear the OTP
        await db.users.update_one(
            {"_id": user["_id"]},
            {"$set": {"two_factor_secret": None, "updated_at": datetime.utcnow()}},
        )

        tokens = AuthService._generate_tokens(str(user["_id"]), user["role"])
        return {
            **tokens,
            "user": {
                "id": str(user["_id"]),
                "email": user["email"],
                "first_name": user["first_name"],
                "last_name": user["last_name"],
                "role": user["role"],
                "avatar_url": user.get("avatar_url"),
            },
        }

    @staticmethod
    async def verify_email(token: str) -> Dict:
        db = get_database()
        user = await db.users.find_one({"email_verification_token": token})
        if not user:
            raise ValueError("Invalid verification token")

        await db.users.update_one(
            {"_id": user["_id"]},
            {
                "$set": {
                    "is_verified": True,
                    "email_verification_token": None,
                    "updated_at": datetime.utcnow(),
                }
            },
        )
        return {"message": "Email verified successfully"}

    @staticmethod
    async def verify_email_otp(email: str, otp: str) -> Dict:
        """Verify email with 6-digit OTP code."""
        db = get_database()
        user = await db.users.find_one({"email": email.lower()})
        if not user:
            raise ValueError("User not found")

        if user.get("is_verified"):
            raise ValueError("Email is already verified")

        if user.get("email_verification_token") != otp:
            raise ValueError("Invalid verification code")

        await db.users.update_one(
            {"_id": user["_id"]},
            {
                "$set": {
                    "is_verified": True,
                    "email_verification_token": None,
                    "updated_at": datetime.utcnow(),
                }
            },
        )

        # Auto-login after verification
        user_id = str(user["_id"])
        tokens = AuthService._generate_tokens(user_id, user["role"])
        return {
            **tokens,
            "user": {
                "id": user_id,
                "email": user["email"],
                "first_name": user["first_name"],
                "last_name": user["last_name"],
                "role": user["role"],
                "avatar_url": user.get("avatar_url"),
                "is_verified": True,
            },
            "message": "Email verified successfully",
        }

    @staticmethod
    async def resend_verification_otp(email: str) -> Dict:
        """Resend verification OTP."""
        db = get_database()
        user = await db.users.find_one({"email": email.lower()})
        if not user:
            raise ValueError("User not found")

        if user.get("is_verified"):
            raise ValueError("Email is already verified")

        otp = generate_otp(6)
        await db.users.update_one(
            {"_id": user["_id"]},
            {"$set": {"email_verification_token": otp, "updated_at": datetime.utcnow()}},
        )
        await EmailService.send_verification_otp(email, otp)
        return {"message": "Verification code resent to your email"}

    @staticmethod
    async def forgot_password(email: str) -> Dict:
        db = get_database()
        user = await db.users.find_one({"email": email.lower()})
        if not user:
            # Don't reveal if user exists
            return {"message": "If an account exists, a reset link has been sent"}

        reset_token = generate_otp(32)
        await db.users.update_one(
            {"_id": user["_id"]},
            {
                "$set": {
                    "password_reset_token": reset_token,
                    "password_reset_expires": datetime.utcnow() + timedelta(hours=1),
                    "updated_at": datetime.utcnow(),
                }
            },
        )
        await EmailService.send_password_reset_email(email, reset_token)
        return {"message": "If an account exists, a reset link has been sent"}

    @staticmethod
    async def reset_password(token: str, new_password: str) -> Dict:
        db = get_database()
        user = await db.users.find_one({
            "password_reset_token": token,
            "password_reset_expires": {"$gt": datetime.utcnow()},
        })
        if not user:
            raise ValueError("Invalid or expired reset token")

        await db.users.update_one(
            {"_id": user["_id"]},
            {
                "$set": {
                    "password_hash": hash_password(new_password),
                    "password_reset_token": None,
                    "password_reset_expires": None,
                    "last_password_change": datetime.utcnow(),
                    "updated_at": datetime.utcnow(),
                }
            },
        )
        return {"message": "Password reset successful"}

    @staticmethod
    async def refresh_token(token: str) -> Dict:
        from app.utils.security import decode_token
        payload = decode_token(token)
        if payload.get("type") != "refresh":
            raise ValueError("Invalid refresh token")

        user_id = payload.get("sub")
        db = get_database()
        user = await db.users.find_one({"_id": ObjectId(user_id)})
        if not user:
            raise ValueError("User not found")

        return AuthService._generate_tokens(str(user["_id"]), user["role"])

    @staticmethod
    def _generate_tokens(user_id: str, role: str) -> Dict:
        access_token = create_access_token({"sub": user_id, "role": role})
        refresh_token = create_refresh_token({"sub": user_id, "role": role})
        return {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
        }
