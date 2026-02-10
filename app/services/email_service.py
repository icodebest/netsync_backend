"""
Email Service - Templated email sending for verification, 2FA, and notifications.
"""

import logging
from app.config import settings

logger = logging.getLogger(__name__)


class EmailService:
    """Service for sending transactional emails."""

    @staticmethod
    async def send_verification_otp(email: str, otp: str):
        """Send email verification OTP code."""
        subject = "Your NetSync Verification Code"
        body = f"""
        <h2>Welcome to NetSync!</h2>
        <p>Your email verification code is:</p>
        <div style="
            font-size: 36px;
            font-weight: bold;
            letter-spacing: 12px;
            padding: 20px;
            background: #f8f7f5;
            border-radius: 12px;
            text-align: center;
            color: #f47b25;
            border: 2px dashed #f47b25;
            margin: 16px 0;
        ">{otp}</div>
        <p>Enter this code to verify your account. It expires in 30 minutes.</p>
        <p>If you did not create an account, please ignore this email.</p>
        <p>— The NetSync Team</p>
        """
        await EmailService._send(email, subject, body)

    @staticmethod
    async def send_verification_email(email: str, token: str):
        """Send email verification link."""
        verification_url = f"{settings.FRONTEND_URL}/verify-email?token={token}"
        subject = "Verify your NetSync account"
        body = f"""
        <h2>Welcome to NetSync!</h2>
        <p>Please verify your email address by clicking the link below:</p>
        <a href="{verification_url}" style="
            display: inline-block;
            background: #f47b25;
            color: white;
            padding: 12px 32px;
            border-radius: 8px;
            text-decoration: none;
            font-weight: 600;
        ">Verify Email</a>
        <p>This link expires in 24 hours.</p>
        <p>— The NetSync Team</p>
        """
        await EmailService._send(email, subject, body)

    @staticmethod
    async def send_2fa_code(email: str, code: str):
        """Send 2FA verification code."""
        subject = "Your NetSync verification code"
        body = f"""
        <h2>Two-Factor Authentication</h2>
        <p>Your verification code is:</p>
        <div style="
            font-size: 32px;
            font-weight: bold;
            letter-spacing: 8px;
            padding: 16px;
            background: #f8f7f5;
            border-radius: 8px;
            text-align: center;
        ">{code}</div>
        <p>This code expires in 10 minutes.</p>
        <p>If you did not request this code, please ignore this email.</p>
        """
        await EmailService._send(email, subject, body)

    @staticmethod
    async def send_password_reset_email(email: str, token: str):
        """Send password reset link."""
        reset_url = f"{settings.FRONTEND_URL}/reset-password?token={token}"
        subject = "Reset your NetSync password"
        body = f"""
        <h2>Password Reset Request</h2>
        <p>Click the link below to reset your password:</p>
        <a href="{reset_url}" style="
            display: inline-block;
            background: #f47b25;
            color: white;
            padding: 12px 32px;
            border-radius: 8px;
            text-decoration: none;
            font-weight: 600;
        ">Reset Password</a>
        <p>This link expires in 1 hour.</p>
        """
        await EmailService._send(email, subject, body)

    @staticmethod
    async def send_registration_confirmation(email: str, event_name: str, ticket_id: str):
        """Send event registration confirmation."""
        subject = f"Registration confirmed - {event_name}"
        body = f"""
        <h2>You're registered! 🎉</h2>
        <p>Your registration for <strong>{event_name}</strong> has been confirmed.</p>
        <p>Ticket ID: <code>{ticket_id}</code></p>
        <p>You can view your ticket and QR code in your NetSync dashboard.</p>
        """
        await EmailService._send(email, subject, body)

    @staticmethod
    async def _send(to: str, subject: str, html_body: str):
        """Send an email using SMTP."""
        try:
            import aiosmtplib
            from email.mime.text import MIMEText
            from email.mime.multipart import MIMEMultipart

            message = MIMEMultipart("alternative")
            message["From"] = f"{settings.EMAILS_FROM_NAME} <{settings.SMTP_USER}>"
            message["To"] = to
            message["Subject"] = subject
            message.attach(MIMEText(html_body, "html"))

            await aiosmtplib.send(
                message,
                hostname=settings.SMTP_HOST,
                port=settings.SMTP_PORT,
                start_tls=True,
                username=settings.SMTP_USER,
                password=settings.SMTP_PASSWORD,
            )
            logger.info(f"[EMAIL SENT] To: {to} | Subject: {subject}")
        except Exception as e:
            logger.error(f"Failed to send email to {to}: {e}")
