"""One assistant reply in progress: the run task, its events, and the one-run-per-thread registry (FR-009 to FR-025).

Rules: specs/002-model-and-stream/research.md R5 and plan.md, "The run task". A run is a background task that
streams from the model, saves the text as it grows, and puts events on a queue that the HTTP response reads.
Only the run task writes the final status, so a run ends with exactly one (FR-025).
"""

import asyncio
import logging
import time
import uuid
from contextlib import aclosing
from dataclasses import dataclass
from typing import Literal

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage

from app.db.messages import finish_assistant_message, save_assistant_text
from app.db.session import new_session
from app.llm.prompt import PROMPT_VERSION
from app.llm.streaming import ModelCallError, ModelCallStats, stream_answer
from app.services.events import Done, ErrorCategory, RunError, RunEvent, RunStarted, TextDelta, make_run_error

RUN_TIME_LIMIT_SECONDS: float = 120  # a run ends after this long, keeping its partial text (FR-015)
SAVE_INTERVAL_SECONDS: float = 1.0  # the growing text is saved at most this often (FR-019 asks for at least every 2 s)
STOP_WAIT_SECONDS: float = 1.0  # stop waits this long for the run to save its final status (FR-021)

RunStatus = Literal["complete", "stopped", "error"]
CancelReason = Literal["stop", "disconnect"]
EndReason = Literal["finished", "stop", "disconnect", "timeout", "model_error", "internal_error"]

logger = logging.getLogger("app.run")


@dataclass
class RunOutcome:
    """How a run ended: the status to save, why, and the final event to send (None when nobody is listening)."""

    status: RunStatus
    end_reason: EndReason
    final_event: Done | RunError | None
    error_category: ErrorCategory | None = None


def _error_outcome(end_reason: EndReason, category: ErrorCategory) -> RunOutcome:
    """A failed run: status error, and an error event with the category's fixed message.

    Input: for example ("timeout", "timeout"). Output: RunOutcome(status="error", end_reason="timeout",
    final_event=RunError(category="timeout", ...), error_category="timeout").
    """
    return RunOutcome(
        status="error", end_reason=end_reason, final_event=make_run_error(category), error_category=category
    )


# Active runs by thread ID. One backend process (ASM-002), so a dictionary is enough; it starts empty after a
# restart, when the startup repair has already marked any interrupted message as error (FR-024).
_active_runs: dict[uuid.UUID, "ChatRun"] = {}


def is_thread_running(thread_id: uuid.UUID) -> bool:
    """Whether the thread has a reply in progress (FR-022). Input: a thread ID. Output: True or False."""
    return thread_id in _active_runs


def register_run(run: "ChatRun") -> None:
    """Record the run as its thread's active run. The caller checked is_thread_running with no await in between."""
    _active_runs[run.thread_id] = run


def unregister_run(run: "ChatRun") -> None:
    """Forget the run, if it is still the one recorded for its thread."""
    if _active_runs.get(run.thread_id) is run:
        del _active_runs[run.thread_id]


async def stop_thread_run(thread_id: uuid.UUID) -> bool:
    """Stop the thread's reply in progress, and wait up to STOP_WAIT_SECONDS for its final save (FR-021).

    Input: a thread ID, already checked to be the user's. Output: True if a run was stopped; False if there was no
    run, or it was already finishing (stop then changes nothing, US4 scenario 2 and the race in the spec).
    """
    run = _active_runs.get(thread_id)
    if run is None:  # no reply in progress
        return False
    if not run.cancel("stop"):  # it was already finishing: its own final status stands
        return False
    if run.task is not None:
        await asyncio.wait({run.task}, timeout=STOP_WAIT_SECONDS)  # the stream has its done stopped by now
    return True


class ChatRun:
    """One assistant reply in progress for one thread.

    The HTTP response reads `events`; the background `task` runs the model and saves the text.
    """

    def __init__(
        self,
        run_id: uuid.UUID,
        thread_id: uuid.UUID,
        user_id: uuid.UUID,
        user_message_id: uuid.UUID,
        assistant_message_id: uuid.UUID,
        provider: str,
        model_name: str,
    ) -> None:
        """Remember the run's IDs. Every ID is chosen before anything is saved (data-model.md, "Run")."""
        self.run_id = run_id
        self.thread_id = thread_id
        self.user_id = user_id
        self.user_message_id = user_message_id
        self.assistant_message_id = assistant_message_id
        self.provider = provider  # "ollama"
        self.model_name = model_name  # "qwen3.5:4b"

        # asyncio.Queue is like System.Threading.Channels.Channel<T>: the run writes, the response reads.
        self.events: asyncio.Queue[RunEvent] = asyncio.Queue()
        self.task: asyncio.Task[None] | None = None
        self.cancel_reason: CancelReason | None = None  # set just before the task is cancelled
        self.finishing = False  # True once the model stream has ended for any reason
        self.ended = False  # True once the final status is saved and the run has left the registry
        self.text = ""  # the answer streamed so far
        self.chunks = 0
        self._last_saved_at = time.monotonic()

    @property
    def log_fields(self) -> dict[str, str]:
        """The IDs on every run log line. Output: for example {"run_id": "c1d2...", "thread_id": "a1b2..."}."""
        return {"run_id": str(self.run_id), "thread_id": str(self.thread_id)}

    def start(self, chat_model: BaseChatModel, model_input: list[BaseMessage]) -> None:
        """Send run_started, then start the run task in the background.

        Inputs: the chat model and the model input built for this turn. Output: none; afterwards the first event on
        `events` is run_started, and `task` is running.
        """
        started_event = RunStarted(
            run_id=self.run_id,
            thread_id=self.thread_id,
            user_message_id=self.user_message_id,
            assistant_message_id=self.assistant_message_id,
        )
        self.events.put_nowait(started_event)
        # create_task is like Task.Run for async work on the same event loop. The task copies the request's
        # context, so its log lines keep the request ID (contracts/log-format.md).
        self.task = asyncio.create_task(self.execute(chat_model, model_input))

    def cancel(self, reason: CancelReason) -> bool:
        """Cancel the run for stop or a dropped connection, unless it is already finishing (FR-021, FR-023, FR-025).

        Cancelling the task interrupts the model at once, even while it waits for its next chunk, and closes the
        provider's stream. The run task then saves the partial text as stopped (stop) or error (disconnect).
        The first reason wins; once the model stream has ended, nothing can cancel the final save.

        Input: "stop" or "disconnect". Output: True if this call cancelled the run, False if it changed nothing.
        """
        if self.task is None or self.task.done():  # not started yet, or already over
            return False
        if self.finishing or self.cancel_reason is not None:  # ending on its own, or already being cancelled
            return False
        self.cancel_reason = reason
        self.task.cancel()  # like CancellationTokenSource.Cancel(): CancelledError is raised inside the task
        return True

    async def execute(self, chat_model: BaseChatModel, model_input: list[BaseMessage]) -> None:
        """The run task: stream the answer, save it, and send the one final event (plan, "The run task").

        Workflow:
            1. Log "run started" (and "run prompt" at DEBUG).
            2. Stream from the model within RUN_TIME_LIMIT_SECONDS, sending a text_delta per fragment and saving
               the text at most once per SAVE_INTERVAL_SECONDS.
            3. Mark the run as finishing as soon as the stream has ended, for any reason.
            4. Decide the status and the final event from how the stream ended (research R5).
            5. Save the final text and status. If that fails, log "run failed"; the final event becomes an
               internal error, and the startup repair fixes the row later.
            6. Leave the registry, log "model call" and "run ended" (and "run answer" at DEBUG), then send the final
               event. Leaving first means a client that has seen done can send the next message at once.

        Inputs: the chat model and the model input. Output: none; the outcome is on `events` and in the database.
        """
        started = time.perf_counter()
        self._log_start(model_input)

        stats = ModelCallStats()
        outcome = await self._stream_into_queue(chat_model, model_input, stats)
        self.finishing = True  # set before the next await: nothing can interrupt the final save from here on
        model_call_ms = round((time.perf_counter() - started) * 1000, 1)

        outcome = await self._save_final(outcome)

        unregister_run(self)
        self.ended = True
        self._log_model_call(stats, outcome, model_call_ms)
        self._log_end(outcome, started)
        if outcome.final_event is not None:
            self.events.put_nowait(outcome.final_event)

    async def _stream_into_queue(
        self, chat_model: BaseChatModel, model_input: list[BaseMessage], stats: ModelCallStats
    ) -> RunOutcome:
        """Stream the answer onto the queue and report how the stream ended.

        Input: the chat model, the model input and the statistics to fill in. Output: for example
        RunOutcome(status="complete", end_reason="finished", final_event=Done(status="complete")).
        """
        time_limit = asyncio.timeout(RUN_TIME_LIMIT_SECONDS)  # like CancelAfter on a CancellationTokenSource
        answer = stream_answer(chat_model, model_input, stats, self.log_fields)
        try:
            # Two contexts in one `async with`: the run limit, and aclosing, which closes the answer stream on any
            # exit (and with it the provider's HTTP stream), like `await using` in C#.
            async with time_limit, aclosing(answer) as fragments:
                async for fragment in fragments:  # fragment = "The capital "
                    self.text += fragment
                    self.chunks += 1
                    self.events.put_nowait(TextDelta(text=fragment))
                    await self._save_text_if_due()
        except asyncio.CancelledError:  # like catching OperationCanceledException
            if self.cancel_reason is None:  # not cancelled by us (for example the server shutting down)
                raise
            current_task = asyncio.current_task()
            if current_task is not None:
                current_task.uncancel()  # our cancel is handled here; tell asyncio, so later awaits behave normally
            if self.cancel_reason == "stop":
                return RunOutcome(status="stopped", end_reason="stop", final_event=Done(status="stopped"))
            # The client has gone: save the partial text as error; there is nobody to send an event to.
            return RunOutcome(status="error", end_reason="disconnect", final_event=None)
        except TimeoutError:
            if time_limit.expired():  # the run limit, not some other timeout inside our own code
                return _error_outcome("timeout", "timeout")
            self._log_failure()
            return _error_outcome("internal_error", "internal_error")
        except ModelCallError as error:  # the model could not answer, after any retries
            return _error_outcome("model_error", error.category)
        except Exception:  # a bug or a database failure on our side
            self._log_failure()
            return _error_outcome("internal_error", "internal_error")

        return RunOutcome(status="complete", end_reason="finished", final_event=Done(status="complete"))

    async def _save_text_if_due(self) -> None:
        """Save the text streamed so far, if SAVE_INTERVAL_SECONDS have passed since the last save (FR-019)."""
        now = time.monotonic()
        if now - self._last_saved_at < SAVE_INTERVAL_SECONDS:
            return
        self._last_saved_at = now
        async with new_session() as session:  # a short session of its own for each save
            await save_assistant_text(session, self.user_id, self.assistant_message_id, self.text)
            await session.commit()

    async def _save_final(self, outcome: RunOutcome) -> RunOutcome:
        """Save the full text and the final status, once (FR-019, FR-025).

        Input: how the stream ended. Output: the same outcome, or an internal-error outcome if the save failed.
        """
        try:
            async with new_session() as session:
                await finish_assistant_message(
                    session, self.user_id, self.assistant_message_id, self.text, outcome.status
                )
                await session.commit()
        except Exception:  # for example the database went away mid-run
            self._log_failure()
            if outcome.final_event is None:  # nobody is listening (disconnect): nothing to tell
                return RunOutcome(
                    status="error", end_reason=outcome.end_reason, final_event=None, error_category="internal_error"
                )
            return _error_outcome("internal_error", "internal_error")
        return outcome

    def _log_start(self, model_input: list[BaseMessage]) -> None:
        """Log "run started" at INFO (counts only), and the full model input at DEBUG (FR-026)."""
        input_chars = 0
        for message in model_input:
            input_chars += len(message.text)
        details = {
            **self.log_fields,
            "user_id": str(self.user_id),
            "provider": self.provider,
            "model": self.model_name,
            "prompt_version": PROMPT_VERSION,
            "input_messages": len(model_input),
            "input_chars": input_chars,
        }
        logger.info("run started", extra={"data": details})

        if logger.isEnabledFor(logging.DEBUG):  # content only at DEBUG (Principle III)
            messages = [{"role": message.type, "text": message.text} for message in model_input]
            logger.debug("run prompt", extra={"data": {**self.log_fields, "messages": messages}})

    def _log_model_call(self, stats: ModelCallStats, outcome: RunOutcome, duration_ms: float) -> None:
        """Log "model call" at INFO: how the call ended, retries and latency (FR-026)."""
        details = {
            **self.log_fields,
            "model": self.model_name,
            "outcome": _model_call_outcome(outcome.end_reason),
            "retries": stats.retries,
            "first_text_ms": stats.first_text_ms,
            "duration_ms": duration_ms,
        }
        logger.info("model call", extra={"data": details})

    def _log_end(self, outcome: RunOutcome, started: float) -> None:
        """Log "run ended" at INFO exactly once per run, and the saved answer at DEBUG (FR-026)."""
        details = {
            **self.log_fields,
            "user_id": str(self.user_id),
            "status": outcome.status,
            "error_category": outcome.error_category,
            "end_reason": outcome.end_reason,
            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
            "chunks": self.chunks,
            "output_chars": len(self.text),
        }
        logger.info("run ended", extra={"data": details})

        if logger.isEnabledFor(logging.DEBUG):
            logger.debug("run answer", extra={"data": {**self.log_fields, "text": self.text}})

    def _log_failure(self) -> None:
        """Log "run failed" at ERROR with the masked stack trace of the exception being handled."""
        logger.error("run failed", exc_info=True, extra={"data": self.log_fields})


def _model_call_outcome(end_reason: EndReason) -> str:
    """The "outcome" field of the model call line. Input: for example "stop". Output: "cancelled"."""
    match end_reason:
        case "finished":
            return "complete"
        case "stop" | "disconnect":
            return "cancelled"
        case "timeout":
            return "timeout"
        case _:
            return "failed"
