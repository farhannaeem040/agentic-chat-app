"""Starting and stopping a chat reply: the business rules of POST /chat/stream and POST /threads/{id}/stop.

Rules: specs/002-model-and-stream/plan.md, "The Main Flow, Step by Step" (FR-016 to FR-022). Each step below
carries the plan's step number, so the docstrings, the plan and the code can be checked against each other.
"""

import uuid
from typing import NoReturn

from langchain_core.language_models import BaseChatModel

from app.db.messages import DuplicateClientMessageError, add_turn, find_user_message, list_thread_messages
from app.db.models import Message
from app.db.session import new_session
from app.db.threads import add_thread, get_thread, touch_thread
from app.llm.config import ModelConfig
from app.llm.prompt import PROMPT_VERSION, EarlierMessage, build_model_input, load_system_prompt
from app.services.runs import ChatRun, is_thread_running, register_run, stop_thread_run, unregister_run


class ThreadNotFound(Exception):
    """The thread does not exist, or belongs to another user. Both answer 404 (Principle IV)."""


class RunAlreadyActive(Exception):
    """The thread already has a reply in progress (FR-022). Answered as 409 run_active."""


class DuplicateMessage(Exception):
    """This client message ID was already sent and its run has ended (FR-020). Answered as 409 duplicate_message."""

    def __init__(self, thread_id: uuid.UUID, user_message_id: uuid.UUID) -> None:
        """Remember where the earlier message is, for the error's details. Inputs: its thread and message IDs."""
        super().__init__(str(user_message_id))
        self.thread_id = thread_id
        self.user_message_id = user_message_id


async def start_chat(
    user_id: uuid.UUID,
    text: str,
    client_message_id: uuid.UUID,
    thread_id: uuid.UUID | None,
    chat_model: BaseChatModel,
    model_config: ModelConfig,
) -> ChatRun:
    """Check the send, save the turn, and start the run (FR-016 to FR-018).

    Workflow (plan step 2):
        2.1 If a thread ID is given, the thread must exist and belong to the user, or ThreadNotFound.
        2.2 A client message ID this user sent before is refused: RunAlreadyActive while that message's run is
            still going, DuplicateMessage (with its thread and message IDs) once it has ended (FR-020).
        2.3 A thread with a reply in progress refuses a second send: RunAlreadyActive (FR-022).
        2.4 Choose the thread ID (the given one, or a new one) and both message IDs, create the run and register it.
        2.5 In one transaction: create the thread (or update the given one's last activity time), read its earlier
            messages, save the user message and an empty streaming assistant message. If the database refuses the
            client message ID (two identical sends at once), apply step 2.2 to the message that won. On any
            failure, unregister the run and re-raise.
        2.6 Build the model input from the earlier messages, then start the run (it sends run_started first).

    Inputs: for example (DEV_USER_ID, "What is the capital of France?", UUID("7b0c..."), None, chat_model,
    model_config). Output: the started ChatRun; the route streams its events.
    """
    # Step 2.1: the thread must be the user's.
    if thread_id is not None:
        await _require_thread(user_id, thread_id)

    # Step 2.2: a client message ID used before is refused.
    earlier_send = await _find_earlier_send(user_id, client_message_id)
    if earlier_send is not None:
        _refuse_repeat(earlier_send)

    # Steps 2.3 and 2.4 must have no `await` between them: asyncio runs one piece of code at a time, so with no
    # await nothing else can run between the check and the registration, and two sends cannot both pass.
    # Step 2.3: one reply per thread.
    if thread_id is not None and is_thread_running(thread_id):
        raise RunAlreadyActive(str(thread_id))

    # Step 2.4: every ID is chosen before anything is saved, so the run can be registered first.
    run = _new_run(user_id, thread_id, model_config)
    register_run(run)

    # Step 2.5: save the turn.
    is_new_thread = thread_id is None
    try:
        earlier_messages = await _save_turn(run, text, client_message_id, is_new_thread)
    except DuplicateClientMessageError:  # an identical send saved the same client message ID a moment earlier
        unregister_run(run)
        winner = await _find_earlier_send(user_id, client_message_id)
        if winner is None:  # cannot happen: the database just refused the ID because it exists
            raise
        _refuse_repeat(winner)
    except BaseException:  # BaseException also covers cancellation, for example when the client goes away here
        unregister_run(run)
        raise

    # Step 2.6: build the model input and start.
    model_input = build_model_input(load_system_prompt(), earlier_messages, text)
    run.start(chat_model, model_input)
    return run


async def stop_chat(user_id: uuid.UUID, thread_id: uuid.UUID) -> bool:
    """Stop the thread's reply in progress (FR-021). Safe to call at any time.

    Workflow (plan, "POST /api/v1/threads/{id}/stop"):
        1. The thread must exist and belong to the user, or ThreadNotFound (404).
        2. Cancel its active run, if any and not already finishing, and wait up to 1 second for the final save.

    Inputs: for example (DEV_USER_ID, UUID("a1b2...")). Output: True if a run was stopped, False if nothing changed.
    """
    await _require_thread(user_id, thread_id)
    return await stop_thread_run(thread_id)


async def _require_thread(user_id: uuid.UUID, thread_id: uuid.UUID) -> None:
    """Raise ThreadNotFound unless the thread exists and belongs to the user.

    Input: for example (DEV_USER_ID, UUID("a1b2...")). Output: none.
    """
    async with new_session() as session:
        thread = await get_thread(session, user_id, thread_id)
    if thread is None:
        raise ThreadNotFound(str(thread_id))


async def _find_earlier_send(user_id: uuid.UUID, client_message_id: uuid.UUID) -> Message | None:
    """The user's message with this client message ID, in any thread, or None (FR-020)."""
    async with new_session() as session:
        return await find_user_message(session, user_id, client_message_id)


# NoReturn: the function always raises, like a C# method marked [DoesNotReturn].
def _refuse_repeat(earlier_send: Message) -> NoReturn:
    """Refuse a send whose client message ID was used before (clarified 2026-10-26). Always raises.

    Input: the earlier user message. Raises RunAlreadyActive while its thread still has a reply in progress,
    otherwise DuplicateMessage with the earlier message's thread and message IDs.
    """
    if is_thread_running(earlier_send.thread_id):
        raise RunAlreadyActive(str(earlier_send.thread_id))
    raise DuplicateMessage(thread_id=earlier_send.thread_id, user_message_id=earlier_send.id)


def _new_run(user_id: uuid.UUID, thread_id: uuid.UUID | None, model_config: ModelConfig) -> ChatRun:
    """A run with every ID chosen up front. A new thread gets a new ID here, before it is saved."""
    if thread_id is None:
        thread_id = uuid.uuid4()  # the new thread's ID
    return ChatRun(
        run_id=uuid.uuid4(),
        thread_id=thread_id,
        user_id=user_id,
        user_message_id=uuid.uuid4(),
        assistant_message_id=uuid.uuid4(),
        provider=model_config.provider,
        model_name=model_config.entry.main,
    )


async def _save_turn(
    run: ChatRun, text: str, client_message_id: uuid.UUID, is_new_thread: bool
) -> list[EarlierMessage]:
    """Save the thread (new, or its last activity time) and both messages in one transaction; return the earlier ones.

    Inputs: the run (its IDs), the text, the client message ID, and whether the thread is new.
    Output: the thread's messages from before this turn, for example [EarlierMessage("user", "Hi", "complete"), ...].
    """
    async with new_session() as session:
        if is_new_thread:
            await add_thread(session, run.user_id, run.thread_id)
        else:
            thread = await get_thread(session, run.user_id, run.thread_id)
            if thread is None:  # deleted since step 2.1
                raise ThreadNotFound(str(run.thread_id))
            await touch_thread(session, thread)  # the thread's last activity moves with each send (FR-018)
        saved_messages = await list_thread_messages(session, run.user_id, run.thread_id)  # read before the new turn
        await add_turn(
            session,
            user_id=run.user_id,
            thread_id=run.thread_id,
            user_message_id=run.user_message_id,
            assistant_message_id=run.assistant_message_id,
            text=text,
            client_message_id=client_message_id,
            model=run.model_name,
            prompt_version=PROMPT_VERSION,
        )
        await session.commit()

    earlier_messages: list[EarlierMessage] = []
    for message in saved_messages:
        earlier_messages.append(EarlierMessage(role=message.role, text=message.text, status=message.status))
    return earlier_messages
