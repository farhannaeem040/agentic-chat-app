"""Run log lines: what is logged at INFO and what only at DEBUG (FR-026, SC-008, Principle III).

Contract: specs/002-model-and-stream/contracts/log-format.md, "Run lines".
"""

import logging
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.llm.config import MODELS_FILE, load_model_config
from app.llm.fake import FakeScript
from app.llm.prompt import load_system_prompt
from app.main import create_app
from tests.conftest import LogLines, make_settings
from tests.helpers.chat import message_body, parse_events, send, use_script

QUESTION = "zebra-unique-question-41"
CHUNKS = ["quokka-", "unique-", "answer-77"]


@pytest.fixture
def chat_client(test_database: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(test_database)) as client:
        use_script(client.app, FakeScript(chunks=CHUNKS))
        yield client


def run_lines(lines: list[dict[str, object]]) -> list[dict[str, object]]:
    return [line for line in lines if line["logger"] == "app.run"]


def test_info_lines_have_ids_counts_and_durations(chat_client: TestClient, log_lines: LogLines) -> None:
    """A completed run logs run started, model call and run ended with the request's ID (FR-026).

    Input: one message with X-Request-ID: log-check-1.
    """
    events = parse_events(send(chat_client, message_body(QUESTION), headers={"X-Request-ID": "log-check-1"}).text)
    run_id = events[0][1]["run_id"]

    lines = {line["message"]: line for line in run_lines(log_lines())}

    started = lines["run started"]
    assert started["level"] == "INFO"
    assert started["run_id"] == run_id
    assert started["request_id"] == "log-check-1"
    assert started["provider"] == "fake"
    assert started["model"] == "fake-scripted"
    assert started["prompt_version"] == "system-v1"
    assert started["input_messages"] == 2
    assert started["input_chars"] == len(load_system_prompt()) + len(QUESTION)
    assert started["user_id"] == "00000000-0000-0000-0000-000000000001"

    model_call = lines["model call"]
    assert model_call["outcome"] == "complete"
    assert model_call["retries"] == 0
    assert isinstance(model_call["first_text_ms"], float)
    assert isinstance(model_call["duration_ms"], float)

    ended = lines["run ended"]
    assert ended["status"] == "complete"
    assert ended["error_category"] is None
    assert ended["end_reason"] == "finished"
    assert ended["chunks"] == 3
    assert ended["output_chars"] == len("".join(CHUNKS))
    assert ended["thread_id"] == events[0][1]["thread_id"]
    assert ended["request_id"] == "log-check-1"


def test_info_lines_never_hold_content(chat_client: TestClient, log_lines: LogLines) -> None:
    """At INFO no line holds the message text, the prompt or the answer (SC-008). Input: distinctive texts."""
    send(chat_client, message_body(QUESTION))

    every_line = " ".join(str(line) for line in log_lines())
    assert QUESTION not in every_line
    assert load_system_prompt()[:40] not in every_line
    for chunk in CHUNKS:
        assert chunk not in every_line


def test_debug_lines_hold_the_prompt_and_the_answer(chat_client: TestClient, log_lines: LogLines) -> None:
    """At DEBUG the run prompt and the run answer are logged in full (FR-026). Input: the root level set to DEBUG."""
    logging.getLogger().setLevel(logging.DEBUG)

    send(chat_client, message_body(QUESTION))

    lines = {line["message"]: line for line in run_lines(log_lines())}
    prompt_line = lines["run prompt"]
    assert prompt_line["level"] == "DEBUG"
    assert prompt_line["messages"][-1] == {"role": "human", "text": QUESTION}
    assert lines["run answer"]["text"] == "".join(CHUNKS)


def test_a_provider_key_is_masked_in_every_line(monkeypatch: pytest.MonkeyPatch, log_lines: LogLines) -> None:
    """A key read through models.yaml is masked wherever it appears, at every level (Principle III).

    Input: OPENAI_API_KEY=sk-test-secret-123 loaded for LLM_PROVIDER=openai, then a DEBUG line containing it.
    """
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-secret-123")
    load_model_config(make_settings(llm_provider="openai"), MODELS_FILE)
    logging.getLogger().setLevel(logging.DEBUG)

    logging.getLogger("app.run").debug(
        "calling with sk-test-secret-123", extra={"data": {"note": "sk-test-secret-123"}}
    )

    line = log_lines()[-1]
    assert "sk-test-secret-123" not in str(line)
    assert "***" in line["message"]
