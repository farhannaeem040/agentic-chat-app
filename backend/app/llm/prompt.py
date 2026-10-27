"""The system prompt and the model input for one turn (FR-016, FR-019).

Rules: specs/002-model-and-stream/data-model.md, "Model input", and research.md R10. The input is rebuilt from
our own tables on every turn (BR-006); no framework holds conversation memory.
"""

from dataclasses import dataclass
from functools import cache
from pathlib import Path

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage

PROMPT_VERSION = "system-v1"  # recorded on every assistant message; the file prompts/system-v1.md holds the text
PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"


# @dataclass(frozen=True) is like a C# record: read-only fields, compared by value.
@dataclass(frozen=True)
class EarlierMessage:
    """One saved message as the model input needs it: no IDs, no database objects."""

    role: str  # "user" or "assistant"
    text: str
    status: str  # "complete", "stopped" or "error" ("streaming" never reaches here: one run per thread)


# @cache keeps the result after the first call, like a lazily filled static field: the file is read once.
@cache
def load_system_prompt() -> str:
    """The text of the current system prompt. Output: for example "You are a helpful assistant in a chat app. ..."."""
    path = PROMPTS_DIR / f"{PROMPT_VERSION}.md"  # app/llm/prompts/system-v1.md
    return path.read_text(encoding="utf-8").strip()


def build_model_input(system_prompt: str, earlier_messages: list[EarlierMessage], new_text: str) -> list[BaseMessage]:
    """The messages sent to the model: system prompt, earlier turns, then the new message (FR-016).

    Workflow:
        1. Start with the system prompt.
        2. Walk the earlier messages in order, pairing each user message with the assistant message after it.
        3. Leave out a turn whose assistant message ended in error: both of its messages (clarified 2026-10-26),
           so a Retry, which sends the text again as a new message, never shows the model the question twice.
        4. Keep a stopped or complete answer with its text; leave out an answer with no text at all, but keep its
           user message (some providers refuse an empty assistant message).
        5. End with the new text, exactly as sent.

    Inputs: for example ("You are ...", [EarlierMessage("user", "Hi", "complete"),
    EarlierMessage("assistant", "Hello!", "complete")], "How are you?").
    Output: [SystemMessage("You are ..."), HumanMessage("Hi"), AIMessage("Hello!"), HumanMessage("How are you?")].
    """
    messages: list[BaseMessage] = [SystemMessage(system_prompt)]

    index = 0
    while index < len(earlier_messages):
        user_message = earlier_messages[index]
        answer = _answer_after(earlier_messages, index)
        if answer is None:  # a user message with no answer after it; should not happen, but keep the question
            messages.append(HumanMessage(user_message.text))
            index += 1
            continue

        if answer.status == "error":  # a failed turn drops out as a pair
            index += 2
            continue

        messages.append(HumanMessage(user_message.text))
        if answer.text != "":  # an empty answer tells the model nothing
            messages.append(AIMessage(answer.text))
        index += 2

    messages.append(HumanMessage(new_text))
    return messages


def _answer_after(earlier_messages: list[EarlierMessage], index: int) -> EarlierMessage | None:
    """The assistant message right after position index, or None if there is none.

    Input: the earlier messages and the index of a user message. Output: for example
    EarlierMessage("assistant", "Hello!", "complete").
    """
    next_index = index + 1
    if next_index >= len(earlier_messages):
        return None
    candidate = earlier_messages[next_index]
    if candidate.role != "assistant":
        return None
    return candidate
