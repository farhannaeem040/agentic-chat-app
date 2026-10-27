"""The model input for one turn (FR-016). Rules: specs/002-model-and-stream/data-model.md, "Model input"."""

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage

from app.llm.prompt import PROMPT_VERSION, PROMPTS_DIR, EarlierMessage, build_model_input, load_system_prompt

SYSTEM = "You are a test assistant."


def kinds_and_texts(messages: list[BaseMessage]) -> list[tuple[str, str]]:
    """Each message as (type, text), for example ("human", "Hi")."""
    result: list[tuple[str, str]] = []
    for message in messages:
        result.append((message.type, message.text))
    return result


def test_system_prompt_comes_first_and_new_text_last() -> None:
    """With no history the input is the system prompt, then the new text exactly as sent. Input: "  Hi  "."""
    messages = build_model_input(SYSTEM, [], "  Hi  ")

    assert isinstance(messages[0], SystemMessage)
    assert isinstance(messages[-1], HumanMessage)
    assert kinds_and_texts(messages) == [("system", SYSTEM), ("human", "  Hi  ")]


def test_earlier_turns_come_in_order() -> None:
    """Complete turns are passed as human and AI messages in order. Input: two complete turns, then "Third?"."""
    earlier = [
        EarlierMessage(role="user", text="First?", status="complete"),
        EarlierMessage(role="assistant", text="One.", status="complete"),
        EarlierMessage(role="user", text="Second?", status="complete"),
        EarlierMessage(role="assistant", text="Two.", status="complete"),
    ]

    messages = build_model_input(SYSTEM, earlier, "Third?")

    assert isinstance(messages[2], AIMessage)
    assert kinds_and_texts(messages) == [
        ("system", SYSTEM),
        ("human", "First?"),
        ("ai", "One."),
        ("human", "Second?"),
        ("ai", "Two."),
        ("human", "Third?"),
    ]


def test_a_failed_turn_is_left_out_completely() -> None:
    """A turn whose reply ended in error drops out as a pair (clarified 2026-10-26).

    Input: a failed turn "Lost?" / "Par" (error) between two good turns.
    """
    earlier = [
        EarlierMessage(role="user", text="First?", status="complete"),
        EarlierMessage(role="assistant", text="One.", status="complete"),
        EarlierMessage(role="user", text="Lost?", status="complete"),
        EarlierMessage(role="assistant", text="Par", status="error"),
    ]

    messages = build_model_input(SYSTEM, earlier, "Lost?")

    assert kinds_and_texts(messages) == [("system", SYSTEM), ("human", "First?"), ("ai", "One."), ("human", "Lost?")]


def test_a_stopped_reply_is_kept_with_its_partial_text() -> None:
    """A stopped reply is sent with the text streamed before the stop. Input: "Tell me" / "Once upon" (stopped)."""
    earlier = [
        EarlierMessage(role="user", text="Tell me", status="complete"),
        EarlierMessage(role="assistant", text="Once upon", status="stopped"),
    ]

    messages = build_model_input(SYSTEM, earlier, "Go on")

    assert kinds_and_texts(messages)[1:] == [("human", "Tell me"), ("ai", "Once upon"), ("human", "Go on")]


def test_an_empty_reply_is_left_out_but_its_question_stays() -> None:
    """An assistant message with no text is skipped; its user message is kept. Input: "Hi" / "" (stopped)."""
    earlier = [
        EarlierMessage(role="user", text="Hi", status="complete"),
        EarlierMessage(role="assistant", text="", status="stopped"),
    ]

    messages = build_model_input(SYSTEM, earlier, "Hello?")

    assert kinds_and_texts(messages)[1:] == [("human", "Hi"), ("human", "Hello?")]


def test_prompt_version_names_the_file() -> None:
    """The version label recorded on each assistant message is the prompt file's name (FR-019)."""
    assert PROMPT_VERSION == "system-v1"
    expected = (PROMPTS_DIR / f"{PROMPT_VERSION}.md").read_text(encoding="utf-8").strip()
    assert load_system_prompt() == expected
    assert load_system_prompt() != ""
