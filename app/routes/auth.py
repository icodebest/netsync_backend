"""
Auth Routes - Registration, login, email verification, password reset, 2FA, token refresh.
"""

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, EmailStr
from typing import Optional

from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth")


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    first_name: str
    last_name: str
    role: str = "attendee"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class Verify2FARequest(BaseModel):
    user_id: str
    otp: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str


class VerifyOTPRequest(BaseModel):
    email: EmailStr
    otp: str


class ResendOTPRequest(BaseModel):
    email: EmailStr


class RefreshTokenRequest(BaseModel):
    refresh_token: str


@router.post("/register", status_code=status.HTTP_201_CREATED)
async def register(req: RegisterRequest):
    try:
        result = await AuthService.register(
            email=req.email,
            password=req.password,
            first_name=req.first_name,
            last_name=req.last_name,
            role=req.role,
        )
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/login")
async def login(req: LoginRequest):
    try:
        result = await AuthService.login(email=req.email, password=req.password)
        return result
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))


@router.post("/verify-2fa")
async def verify_2fa(req: Verify2FARequest):
    try:
        result = await AuthService.verify_2fa(user_id=req.user_id, otp=req.otp)
        return result
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))


@router.get("/verify-email")
async def verify_email(token: str):
    try:
        result = await AuthService.verify_email(token=token)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/verify-otp")
async def verify_otp(req: VerifyOTPRequest):
    """Verify email with 6-digit OTP code."""
    try:
        result = await AuthService.verify_email_otp(email=req.email, otp=req.otp)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/resend-otp")
async def resend_otp(req: ResendOTPRequest):
    """Resend verification OTP to email."""
    try:
        result = await AuthService.resend_verification_otp(email=req.email)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/forgot-password")
async def forgot_password(req: ForgotPasswordRequest):
    result = await AuthService.forgot_password(email=req.email)
    return result


@router.post("/reset-password")
async def reset_password(req: ResetPasswordRequest):
    try:
        result = await AuthService.reset_password(token=req.token, new_password=req.new_password)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/refresh")
async def refresh_token(req: RefreshTokenRequest):
    try:
        result = await AuthService.refresh_token(token=req.refresh_token)
        return result
    except ValueError as e:
        raise HTTPException(status_code=401, detail=str(e))
