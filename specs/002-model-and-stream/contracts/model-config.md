# Contract: Model Configuration

How the provider and model are chosen (FR-001 to FR-005). `LLM_PROVIDER` picks one entry in `backend/config/models.yaml`. Changing provider or model name is an edit to `.env` or to this file plus a restart, with no code change (SC-001).

## backend/config/models.yaml

```yaml
# Model providers. LLM_PROVIDER in .env picks one entry. Edit, then restart the app.
# Prices are US dollars per million tokens (used from BE-18). context_window and output_limit are tokens.
providers:
  ollama:
    main: qwen3.5:4b
    small: qwen3.5:4b
    # Ollama on this PC, reached from inside Docker. OLLAMA_BASE_URL in .env overrides it.
    base_url: http://host.docker.internal:11434
    context_window: 8192
    output_limit: 2048
    price_per_million_input_tokens: 0
    price_per_million_output_tokens: 0
    # false: thinking is turned off, so the answer starts streaming at once (spec, Assumptions).
    reasoning: false

  openai:
    api_key_env: OPENAI_API_KEY
    main: <current model name, looked up at implementation>
    small: <current small model name>
    context_window: <tokens>
    output_limit: 2048
    price_per_million_input_tokens: <from the provider's price page>
    price_per_million_output_tokens: <from the provider's price page>
    reasoning: <true or false, checked in BE-09>

  anthropic:
    api_key_env: ANTHROPIC_API_KEY
    main: <current model name, looked up at implementation>
    small: <current small model name>
    context_window: <tokens>
    output_limit: 2048
    price_per_million_input_tokens: <from the provider's price page>
    price_per_million_output_tokens: <from the provider's price page>
    reasoning: <true or false, checked in BE-09>

  fake:
    main: fake-scripted
    small: fake-scripted
    context_window: 32000
    output_limit: 2048
    price_per_million_input_tokens: 0
    price_per_million_output_tokens: 0
    reasoning: false
```

The `<...>` values are filled in at implementation from each provider's current documentation, not written from memory (research R13). `8192` for Ollama is a safe start for a 4B model on a laptop. Raise it in this file if the machine has the memory.

### Entry fields

| Field | Required | Type | Rule |
|-------|----------|------|------|
| `main` | yes | string | Non-empty. The model used for chat in this feature |
| `small` | yes | string | Non-empty. Read and checked now, first used by BE-19 and MS4 |
| `api_key_env` | no | string | Name of the environment variable that holds the key. If set, that variable must be non-empty when this provider is selected |
| `base_url` | no | string | `http` or `https` URL. For `ollama`, `OLLAMA_BASE_URL` overrides it when set |
| `context_window` | yes | integer > 0 | Tokens. Sent to Ollama as `num_ctx`; used by compaction (MS4) |
| `output_limit` | yes | integer > 0 | Maximum tokens in one answer |
| `price_per_million_input_tokens` | yes | number ≥ 0 | US dollars |
| `price_per_million_output_tokens` | yes | number ≥ 0 | US dollars |
| `reasoning` | yes | boolean | Whether the provider returns reasoning. For `ollama`, `false` also turns thinking off |

Unknown keys are an error, so a typo cannot pass unnoticed. Entries for providers that are not selected are checked too, so a broken entry is found before someone switches to it. Only the selected provider's key variable is required.

## What startup checks (FR-003)

Checked in `main()` right after the environment settings and before the database wait. Startup never contacts the provider. Any problem prints to standard error and exits with code 1. The lines name keys and file entries, never values:

```text
Configuration error. Fix these settings (see .env.example and backend/config/models.yaml):
  LLM_PROVIDER: must be one of fake, ollama, openai, anthropic
```

```text
Configuration error. Fix these settings (see .env.example and backend/config/models.yaml):
  models.yaml: file not found at /app/config/models.yaml
```

```text
Configuration error. Fix these settings (see .env.example and backend/config/models.yaml):
  models.yaml: providers.openai.main: missing
  models.yaml: providers.ollama.contxt_window: unknown key
```

```text
Configuration error. Fix these settings (see .env.example and backend/config/models.yaml):
  models.yaml: no entry for LLM_PROVIDER=anthropic (entries: fake, ollama, openai)
```

```text
Configuration error. Fix these settings (see .env.example and backend/config/models.yaml):
  OPENAI_API_KEY: missing (needed when LLM_PROVIDER=openai)
```

The first error comes from the existing settings check (same format as `POSTGRES_PORT: must be between 1 and 65535`). The others come from the model configuration check.

On success, startup logs one INFO line (see [log-format.md](log-format.md)):

```json
{"level": "INFO", "logger": "app.startup", "message": "model provider", "provider": "ollama", "main_model": "qwen3.5:4b", "small_model": "qwen3.5:4b", "base_url": "http://host.docker.internal:11434"}
```

## What each provider is built with

All built in `app/llm/providers.py` (FR-004). For every provider: the `main` model name, the output limit, a 60-second request timeout and no built-in retries (our own retry, research R7).

| Provider | LangChain class | Provider-specific settings |
|----------|-----------------|----------------------------|
| `ollama` | `ChatOllama` | `base_url`, `num_ctx` = `context_window`, `num_predict` = `output_limit`, `reasoning` from the entry |
| `openai` | `ChatOpenAI` | `api_key`, `base_url` if set, `max_tokens` = `output_limit` |
| `anthropic` | `ChatAnthropic` | `api_key`, `base_url` if set, `max_tokens` = `output_limit` |
| `fake` | `FakeChatModel` (ours) | The default script below |

## Fake provider script

Used by tests, and by anyone running with `LLM_PROVIDER=fake` (FR-005). A `FakeScript` (Python dataclass in `app/llm/fake.py`) has:

| Field | Type | Default | Meaning |
|-------|------|---------|---------|
| `chunks` | list of strings | The default reply below | Streamed in order, one chunk per model chunk |
| `delay_seconds` | float | `0.0` in tests, `0.1` in the default script | Wait before each chunk |
| `fail_at_chunk` | int or null | null | Raise the failure just before this chunk index. `0` fails before any text |
| `failure` | `transient`, `rate_limit` or `general` | `general` | Which error to raise. These are classified like the real provider errors (research R7) |
| `failing_calls` | int or null | null | Only the first N calls fail, then calls succeed. Null: every call fails. Used to test "retried twice, then answered" |

Default script, used when no test overrides it: the reply `This is the fake model. It streams a fixed answer one word at a time so you can watch the stream and try stop without a real model. ...` (75 words, `DEFAULT_REPLY` in `app/llm/fake.py`), split into words, 0.1 seconds apart (about 7.5 seconds in total).

Tests choose a script by overriding the chat model dependency:

```python
app.dependency_overrides[get_chat_model] = lambda: FakeChatModel(
    script=FakeScript(chunks=["Hel", "lo"], delay_seconds=0.05, fail_at_chunk=1, failure="transient")
)
```
