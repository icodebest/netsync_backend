"""
Calendar Service - Google Calendar and Outlook integration for session syncing.
"""

import logging
from typing import Dict, Optional
from datetime import datetime

from app.config import settings

logger = logging.getLogger(__name__)


class CalendarService:
    """Integration with Google Calendar and Microsoft Outlook."""

    @staticmethod
    async def get_google_auth_url(user_id: str, redirect_uri: str) -> str:
        """Generate Google OAuth2 authorization URL for calendar access."""
        from google_auth_oauthlib.flow import Flow

        flow = Flow.from_client_config(
            {
                "web": {
                    "client_id": settings.GOOGLE_CLIENT_ID,
                    "client_secret": settings.GOOGLE_CLIENT_SECRET,
                    "redirect_uris": [redirect_uri],
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                }
            },
            scopes=["https://www.googleapis.com/auth/calendar.events"],
        )
        flow.redirect_uri = redirect_uri
        auth_url, _ = flow.authorization_url(prompt="consent", state=user_id)
        return auth_url

    @staticmethod
    async def add_session_to_google_calendar(
        credentials: Dict,
        session_data: Dict,
    ) -> Optional[str]:
        """Add an event session to user's Google Calendar."""
        try:
            from googleapiclient.discovery import build
            from google.oauth2.credentials import Credentials

            creds = Credentials(**credentials)
            service = build("calendar", "v3", credentials=creds)

            event = {
                "summary": session_data.get("title", "NetSync Session"),
                "description": session_data.get("description", ""),
                "start": {
                    "dateTime": session_data["start_time"],
                    "timeZone": session_data.get("timezone", "UTC"),
                },
                "end": {
                    "dateTime": session_data["end_time"],
                    "timeZone": session_data.get("timezone", "UTC"),
                },
                "location": session_data.get("room", ""),
                "reminders": {
                    "useDefault": False,
                    "overrides": [
                        {"method": "popup", "minutes": 15},
                    ],
                },
            }

            result = service.events().insert(calendarId="primary", body=event).execute()
            return result.get("id")
        except Exception as e:
            logger.error(f"Google Calendar error: {e}")
            return None

    @staticmethod
    async def generate_ics_file(session_data: Dict) -> str:
        """Generate an ICS calendar file content for universal calendar import."""
        start = session_data.get("start_time", "")
        end = session_data.get("end_time", "")

        # Format dates for ICS
        def fmt(dt_str):
            if isinstance(dt_str, str):
                dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
            else:
                dt = dt_str
            return dt.strftime("%Y%m%dT%H%M%SZ")

        ics = f"""BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//NetSync//Event//EN
BEGIN:VEVENT
DTSTART:{fmt(start)}
DTEND:{fmt(end)}
SUMMARY:{session_data.get('title', 'NetSync Session')}
DESCRIPTION:{session_data.get('description', '')}
LOCATION:{session_data.get('room', '')}
STATUS:CONFIRMED
END:VEVENT
END:VCALENDAR"""
        return ics
