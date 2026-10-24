"""Masking of secrets before anything is logged (FR-016). Rules: contracts/log-format.md, Masking."""

import re
from urllib.parse import parse_qsl

MASK = "***"
SENSITIVE_NAMES = [
    "password", "passwd", "secret", "token", "api_key", "apikey",
    "authorization", "cookie", "session", "invite", "credential",
]  # fmt: skip
SENSITIVE_KEY = re.compile("|".join(SENSITIVE_NAMES), re.IGNORECASE)
READABLE_SESSION_KEYS = {"session_id", "sessionid"}  # the per-tab browser session ID, not a secret

# Free-text patterns. Group 1 is kept; the value after it is replaced.
BEARER_VALUE = re.compile(r"(\bbearer\s+)[^\s\"',;]+", re.IGNORECASE)
NAME_EQUALS_VALUE = re.compile(rf"((?:{'|'.join(SENSITIVE_NAMES)})\w*\s*=\s*)[^\s&\"',;]+", re.IGNORECASE)
URL_PASSWORD = re.compile(r"(\b[a-z][a-z0-9+.-]*://[^:/\s@]+:)[^@\s/]+(@)", re.IGNORECASE)

MIN_SECRET_LENGTH = 4  # shorter values would mask ordinary words
_secret_values: list[str] = []


def register_secrets(values: list[str]) -> None:
    """Remember the plain values of configured secrets, so they are masked wherever they appear."""
    _secret_values[:] = [value for value in values if len(value) >= MIN_SECRET_LENGTH]


def is_sensitive_key(key: str, value: object) -> bool:
    lowered = key.lower()
    if lowered in READABLE_SESSION_KEYS:
        return False
    is_number = isinstance(value, int | float) and not isinstance(value, bool)
    if lowered.endswith("tokens") and is_number:
        return False  # token counts such as input_tokens
    return SENSITIVE_KEY.search(key) is not None


def mask_data(value: object) -> object:
    """Walk dicts and lists: mask values under sensitive keys and scrub every string."""
    if isinstance(value, dict):
        return {key: MASK if is_sensitive_key(str(key), item) else mask_data(item) for key, item in value.items()}
    if isinstance(value, list):
        return [mask_data(item) for item in value]
    if isinstance(value, str):
        return scrub_text(value)
    return value


def mask_query(query: str) -> dict[str, str]:
    """Parse a query string into pairs and mask sensitive ones."""
    pairs = parse_qsl(query.removeprefix("?"), keep_blank_values=True)
    return {key: MASK if is_sensitive_key(key, value) else value for key, value in pairs}


def scrub_text(text: str) -> str:
    text = BEARER_VALUE.sub(rf"\1{MASK}", text)
    text = NAME_EQUALS_VALUE.sub(rf"\1{MASK}", text)
    text = URL_PASSWORD.sub(rf"\1{MASK}\2", text)
    for secret in _secret_values:
        text = text.replace(secret, MASK)
    return text
