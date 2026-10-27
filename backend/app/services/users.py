"""Who is asking (FR-017). Until login exists, every request acts as the development user."""

import uuid

from app.db.models import DEV_USER_ID


def current_user_id() -> uuid.UUID:
    """The ID of the user making the request.

    Until login arrives in BE-12, every request acts as the built-in development user from feature 001.
    BE-12 replaces this function with one that reads the session; routes already take the user ID from it
    (FastAPI Depends), so nothing else changes.
    Output: UUID("00000000-0000-0000-0000-000000000001").
    """
    return DEV_USER_ID
