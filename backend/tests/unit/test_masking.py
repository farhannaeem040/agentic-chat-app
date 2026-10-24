"""Masking of secrets in structured data and free text (FR-016). Contract: contracts/log-format.md."""

import pytest

from app.core.masking import mask_data, mask_query, register_secrets, scrub_text

MASK = "***"


@pytest.mark.parametrize(
    "key",
    [
        "password",
        "PASSWD",
        "client_secret",
        "access_token",
        "api_key",
        "X-ApiKey",
        "Authorization",
        "Cookie",
        "Set-Cookie",
        "session",
        "invite_url",
        "Credential",
    ],
)
def test_sensitive_keys_are_masked_in_any_letter_case(key: str) -> None:
    """Values under sensitive keys become "***" in any case. Input: for example {"X-ApiKey": "value-1"}."""
    assert mask_data({key: "value-1"}) == {key: MASK}


def test_nested_dicts_and_lists_are_masked() -> None:
    """Masking reaches into nested dicts and lists. Input: {"user": {"Password": "pw"}, "items": [{"api_key": "k"}]}."""
    data = {"user": {"name": "ana", "Password": "pw"}, "items": [{"api_key": "k", "page": 2}]}

    assert mask_data(data) == {"user": {"name": "ana", "Password": MASK}, "items": [{"api_key": MASK, "page": 2}]}


def test_non_sensitive_values_are_unchanged() -> None:
    """Ordinary data passes through unchanged. Input: {"method": "GET", "status": 200, "tags": ["a", "b"]}."""
    data = {"method": "GET", "status": 200, "tags": ["a", "b"]}

    assert mask_data(data) == data


def test_token_counts_and_tab_session_id_stay_readable() -> None:
    """Token counts and the tab session ID are not masked. Input: {"input_tokens": 120}, {"session_id": "tab-1"}."""
    assert mask_data({"input_tokens": 120, "output_tokens": 45}) == {"input_tokens": 120, "output_tokens": 45}
    assert mask_data({"session_id": "tab-1", "sessionId": "tab-2"}) == {"session_id": "tab-1", "sessionId": "tab-2"}


def test_exemptions_are_narrow() -> None:
    """Near misses of the exemptions are still masked. Input: {"refresh_token": "abc"}, {"tokens": "abc"}."""
    assert mask_data({"refresh_token": "abc"}) == {"refresh_token": MASK}
    assert mask_data({"tokens": "abc"}) == {"tokens": MASK}
    assert mask_data({"session": "abc"}) == {"session": MASK}


def test_query_string_is_parsed_and_masked() -> None:
    """A query string becomes masked pairs. Input: "?token=abc&page=2"."""
    assert mask_query("?token=abc&page=2") == {"token": MASK, "page": "2"}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("header Bearer abc.def end", f"header Bearer {MASK} end"),
        ("login with password=hunter2 failed", f"login with password={MASK} failed"),
        ("url postgresql://u:pw@host/db", f"url postgresql://u:{MASK}@host/db"),
        ("nothing secret here", "nothing secret here"),
    ],
)
def test_free_text_is_scrubbed(text: str, expected: str) -> None:
    """Secrets inside free text are masked. Input: for example "login with password=hunter2 failed"."""
    assert scrub_text(text) == expected


def test_registered_secret_values_are_scrubbed() -> None:
    """Registered secret values are masked anywhere, short ones are ignored. Input: ["s3cret-value", "abc"]."""
    register_secrets(["s3cret-value", "abc"])

    assert scrub_text("the s3cret-value leaked") == f"the {MASK} leaked"
    # Values shorter than 4 characters are not registered: they would mask ordinary words.
    assert scrub_text("abc stays") == "abc stays"
