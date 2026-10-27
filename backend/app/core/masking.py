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
    """Remember the plain values of configured secrets, so they are masked wherever they appear.

    Input: for example ["example-pw", "abc"]. Output: none; afterwards scrub_text masks "example-pw".
    "abc" is skipped because it is shorter than MIN_SECRET_LENGTH.
    """
    # [:] replaces the list's contents in place, so the module-level list changes without a `global` statement.
    _secret_values[:] = [value for value in values if len(value) >= MIN_SECRET_LENGTH]  # ["example-pw"]


def add_secret(value: str) -> None:
    """Remember one more secret value, keeping those already registered (002: API keys read from models.yaml).

    Input: for example "sk-proj-abc123". Output: none; afterwards scrub_text masks it as well as the earlier ones.
    A value shorter than MIN_SECRET_LENGTH, or one already known, is skipped.
    """
    if len(value) < MIN_SECRET_LENGTH:  # too short: masking it would hide ordinary words
        return
    if value in _secret_values:  # registered before, for example by an earlier load_model_config()
        return
    _secret_values.append(value)  # _secret_values = ["example-pw", "sk-proj-abc123"]


def is_sensitive_key(key: str, value: object) -> bool:
    """True when a value under this key must be masked.

    Inputs: a key and its value, for example ("access_token", "abc"). Output: True for "access_token",
    False for ("input_tokens", 120) and ("session_id", "tab-1"), which stay readable.
    """
    lowered = key.lower()  # "Session_ID" -> "session_id"
    if lowered in READABLE_SESSION_KEYS:  # "session_id" is the browser tab ID, not a secret
        return False
    is_number = isinstance(value, int | float) and not isinstance(value, bool)  # True for 120, False for True
    if lowered.endswith("tokens") and is_number:  # "input_tokens": 120
        return False  # token counts such as input_tokens
    return SENSITIVE_KEY.search(key) is not None  # True for "X-ApiKey", "Set-Cookie", "invite_url"


def mask_data(value: object) -> object:
    """Walk dicts and lists: mask values under sensitive keys and scrub every string.

    Input: for example {"user": {"name": "ana", "password": "pw"}, "page": 2}.
    Output: {"user": {"name": "ana", "password": "***"}, "page": 2}, the same shape with secrets masked.
    """
    if isinstance(value, dict):  # {"password": "pw", "page": 2}
        # {"password": "***", "page": 2}: sensitive keys get MASK, the rest are walked again
        return {key: MASK if is_sensitive_key(str(key), item) else mask_data(item) for key, item in value.items()}
    if isinstance(value, list):  # [{"api_key": "k"}, "text"]
        return [mask_data(item) for item in value]  # [{"api_key": "***"}, "text"]
    if isinstance(value, str):  # "Bearer abc.def"
        return scrub_text(value)  # "Bearer ***"
    return value  # numbers, booleans and None are unchanged


def mask_query(query: str) -> dict[str, str]:
    """Parse a query string into pairs and mask sensitive ones.

    Input: for example "?token=abc&page=2". Output: {"token": "***", "page": "2"}.
    """
    pairs = parse_qsl(query.removeprefix("?"), keep_blank_values=True)  # [("token", "abc"), ("page", "2")]
    return {key: MASK if is_sensitive_key(key, value) else value for key, value in pairs}  # {"token": "***", ...}


def scrub_text(text: str) -> str:
    """Mask secrets inside free text: bearer tokens, name=value pairs, URL passwords and registered secrets.

    Input: for example "login with password=hunter2 via postgresql://u:pw@host/db".
    Output: "login with password=*** via postgresql://u:***@host/db".
    """
    text = BEARER_VALUE.sub(rf"\1{MASK}", text)  # "Bearer abc.def" -> "Bearer ***"
    text = NAME_EQUALS_VALUE.sub(rf"\1{MASK}", text)  # "password=hunter2" -> "password=***"
    text = URL_PASSWORD.sub(rf"\1{MASK}\2", text)  # "postgresql://u:pw@host" -> "postgresql://u:***@host"
    for secret in _secret_values:  # secret = "example-pw"
        text = text.replace(secret, MASK)  # "the example-pw leaked" -> "the *** leaked"
    return text
