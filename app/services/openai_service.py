"""
OpenAI Service - Centralized AI integration for chatbot, matching, agenda, search, and analytics.
"""

import json
import logging
from typing import List, Dict, Optional
from openai import AsyncOpenAI

from app.config import settings

logger = logging.getLogger(__name__)

_client: Optional[AsyncOpenAI] = None


def get_openai_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
    return _client


class OpenAIService:
    """Centralized OpenAI integration for all AI-powered features."""

    # ─── Chatbot (Responses API with multimodal) ──────
    @staticmethod
    async def chat(
        messages: List[Dict],
        event_context: Optional[Dict] = None,
        attachments: Optional[List[Dict]] = None,
    ) -> str:
        """Context-aware event chatbot using OpenAI Responses API with image/document support."""
        client = get_openai_client()

        system_prompt = """You are NetSync AI Assistant, a helpful and friendly chatbot for the NetSync event management platform.
You help attendees with event information, schedules, networking, navigation, and general event queries.
Be concise, helpful, and professional. Use the provided event context to give accurate answers.
If an image is provided, analyze it and respond helpfully. If a document is provided, summarize or answer questions about it."""

        if event_context:
            system_prompt += f"\n\nCurrent Event Context:\n{json.dumps(event_context, default=str)}"

        # Build input array for Responses API
        # Note: Responses API uses "developer" role instead of "system"
        input_items = [{"role": "developer", "content": system_prompt}]

        for msg in messages:
            if msg["role"] == "user":
                input_items.append({"role": "user", "content": msg["content"]})
            elif msg["role"] == "assistant":
                input_items.append({"role": "assistant", "content": msg["content"]})

        # Handle attachments on the last user message
        if attachments:
            content_parts = []
            # Find last user message text
            last_text = ""
            if input_items and input_items[-1]["role"] == "user":
                last_text = input_items[-1]["content"]
                input_items.pop()

            if last_text:
                content_parts.append({"type": "input_text", "text": last_text})

            for att in attachments:
                if att.get("type") == "image" and att.get("data"):
                    content_parts.append({
                        "type": "input_image",
                        "image_base64": att["data"],
                    })
                elif att.get("type") == "document" and att.get("data"):
                    fname = att.get("filename", "document")
                    content_parts.append({
                        "type": "input_text",
                        "text": f"[Uploaded Document: {fname}]\n\n{att['data']}",
                    })

            input_items.append({"role": "user", "content": content_parts})

        try:
            response = await client.responses.create(
                model="gpt-5-nano-2025-08-07",
                input=input_items,
            )
            # Extract text from response
            if hasattr(response, 'output_text') and response.output_text:
                return response.output_text
            # Fallback: iterate output items
            for item in (response.output or []):
                if hasattr(item, 'content'):
                    for part in item.content:
                        if hasattr(part, 'text'):
                            return part.text
            return "I received your message but couldn't generate a response."
        except Exception as e:
            logger.error(f"OpenAI chat error: {e}")
            return "I'm having trouble processing your request. Please try again in a moment."

    # ─── Attendee Matchmaking ──────────────────────────
    @staticmethod
    async def generate_matches(
        user_profile: Dict,
        candidate_profiles: List[Dict],
        max_matches: int = 5,
    ) -> List[Dict]:
        """AI-powered attendee networking matchmaking."""
        client = get_openai_client()

        prompt = f"""Analyze the following user profile and candidate profiles to find the best networking matches.

User Profile:
{json.dumps(user_profile, default=str)}

Candidate Profiles:
{json.dumps(candidate_profiles, default=str)}

Return a JSON array of the top {max_matches} matches with:
- "user_id": candidate's user ID
- "match_score": percentage (0-100)
- "reasons": array of 2-3 short reasons why they're a good match
- "conversation_starters": array of 2 suggested conversation starters

Return only valid JSON array, no markdown."""

        try:
            response = await client.chat.completions.create(
                model=settings.OPENAI_MODEL,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=2000,
                temperature=0.5,
            )
            result = response.choices[0].message.content.strip()
            # Clean markdown code blocks if present
            if result.startswith("```"):
                result = result.split("\n", 1)[1].rsplit("```", 1)[0]
            return json.loads(result)
        except Exception as e:
            logger.error(f"OpenAI matchmaking error: {e}")
            return []

    # ─── Personalized Agenda ───────────────────────────
    @staticmethod
    async def generate_personalized_agenda(
        user_profile: Dict,
        available_sessions: List[Dict],
    ) -> List[Dict]:
        """Generate AI-curated personalized agenda."""
        client = get_openai_client()

        prompt = f"""Based on the user's profile and interests, recommend the best sessions for them from the available sessions.

User Profile:
{json.dumps(user_profile, default=str)}

Available Sessions:
{json.dumps(available_sessions, default=str)}

Return a JSON array of recommended sessions, each with:
- "session_id": the session ID
- "relevance_score": 0-100
- "reason": why this session is recommended (1 sentence)
- "is_must_see": boolean for highly recommended sessions
- "conflicts_with": array of session_ids that overlap in time

Sort by relevance_score descending. Return only valid JSON array."""

        try:
            response = await client.chat.completions.create(
                model=settings.OPENAI_MODEL,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=2000,
                temperature=0.4,
            )
            result = response.choices[0].message.content.strip()
            if result.startswith("```"):
                result = result.split("\n", 1)[1].rsplit("```", 1)[0]
            return json.loads(result)
        except Exception as e:
            logger.error(f"OpenAI agenda error: {e}")
            return []

    # ─── Smart Search ──────────────────────────────────
    @staticmethod
    async def smart_search(
        query: str,
        search_context: Dict,
    ) -> Dict:
        """AI-enhanced search and discovery across events, sessions, and people."""
        client = get_openai_client()

        prompt = f"""Process this search query and return structured results.

Search Query: "{query}"

Available Data Context:
{json.dumps(search_context, default=str)}

Return a JSON object with:
- "interpreted_query": what the user is looking for
- "results": array of matched items with "type" (event/session/person), "id", "title", "relevance", "snippet"
- "suggestions": array of 3 related search suggestions
- "filters_applied": any implicit filters from the query

Return only valid JSON."""

        try:
            response = await client.chat.completions.create(
                model=settings.OPENAI_MODEL,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=2000,
                temperature=0.3,
            )
            result = response.choices[0].message.content.strip()
            if result.startswith("```"):
                result = result.split("\n", 1)[1].rsplit("```", 1)[0]
            return json.loads(result)
        except Exception as e:
            logger.error(f"OpenAI search error: {e}")
            return {"results": [], "suggestions": []}

    # ─── Session Summary ───────────────────────────────
    @staticmethod
    async def generate_session_summary(session_info: Dict) -> str:
        """Generate AI summary of a completed session."""
        client = get_openai_client()

        prompt = f"""Generate a concise, professional summary of this event session:

Session: {json.dumps(session_info, default=str)}

Write a 2-3 paragraph summary covering key topics, highlights, and takeaways.
Keep it under 200 words."""

        try:
            response = await client.chat.completions.create(
                model=settings.OPENAI_MODEL,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=500,
                temperature=0.5,
            )
            return response.choices[0].message.content
        except Exception as e:
            logger.error(f"OpenAI summary error: {e}")
            return ""

    # ─── Analytics Insights ────────────────────────────
    @staticmethod
    async def generate_analytics_insights(analytics_data: Dict) -> List[str]:
        """Generate AI-powered insights from event analytics."""
        client = get_openai_client()

        prompt = f"""Analyze this event analytics data and provide 3-5 actionable insights for the organizer.

Analytics Data:
{json.dumps(analytics_data, default=str)}

Return a JSON array of insight strings. Each should be 1-2 sentences, actionable, and data-driven.
Return only valid JSON array."""

        try:
            response = await client.chat.completions.create(
                model=settings.OPENAI_MODEL,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=800,
                temperature=0.5,
            )
            result = response.choices[0].message.content.strip()
            if result.startswith("```"):
                result = result.split("\n", 1)[1].rsplit("```", 1)[0]
            return json.loads(result)
        except Exception as e:
            logger.error(f"OpenAI analytics error: {e}")
            return []
