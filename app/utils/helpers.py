"""
Helper Utilities - Common helper functions used across the application.
"""

import re
import secrets
import string
from datetime import datetime
from typing import Optional
from bson import ObjectId


def generate_slug(text: str) -> str:
    """Generate URL-friendly slug from text."""
    slug = text.lower().strip()
    slug = re.sub(r'[^\w\s-]', '', slug)
    slug = re.sub(r'[\s_]+', '-', slug)
    slug = re.sub(r'-+', '-', slug)
    return f"{slug}-{secrets.token_hex(4)}"


def generate_event_code(prefix: str = "SYNC") -> str:
    """Generate a unique event code like SYNC-2024."""
    year = datetime.utcnow().year
    rand = secrets.token_hex(2).upper()
    return f"{prefix}-{year}-{rand}"


def generate_otp(length: int = 6) -> str:
    """Generate a numeric OTP."""
    return ''.join(secrets.choice(string.digits) for _ in range(length))


def generate_invoice_number() -> str:
    """Generate an invoice number."""
    ts = datetime.utcnow().strftime("%Y%m%d")
    rand = secrets.token_hex(3).upper()
    return f"INV-{ts}-{rand}"


def generate_ticket_id() -> str:
    """Generate a human-readable ticket ID."""
    return f"TKT-{secrets.token_hex(6).upper()}"


def serialize_doc(doc: dict) -> dict:
    """Convert MongoDB document ObjectId to string."""
    if doc and "_id" in doc:
        doc["_id"] = str(doc["_id"])
    return doc


def serialize_docs(docs: list) -> list:
    """Serialize a list of MongoDB documents."""
    return [serialize_doc(doc) for doc in docs]


def to_object_id(id_str: str) -> Optional[ObjectId]:
    """Safely convert string to ObjectId."""
    try:
        return ObjectId(id_str)
    except Exception:
        return None


def paginate_params(page: int = 1, limit: int = 20):
    """Calculate skip and limit for pagination."""
    skip = (max(1, page) - 1) * limit
    return skip, min(limit, 100)
