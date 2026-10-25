# Contract: Log Format (Backend Base)

One JSON object per line on standard output (FR-009). When `APP_ENV=development`, the same lines also go to `logs/backend.log`, rotated at 10 MB per file, 5 files in total (`backend.log` plus 4 rotated files); files older than `LOG_RETENTION_DAYS` are deleted at startup (FR-010).

## Fields on every line

| Field | Example | Notes |
|-------|---------|-------|
| `ts` | `2026-10-24T09:15:02.481Z` | UTC, ISO 8601, milliseconds |
| `level` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `logger` | `app.request` | Python logger name; `security` for security events (FR-018) |
| `message` | `request` | Short, fixed event text. Never user content at INFO and above |
| `env` | `development` | `APP_ENV` |
| `version` | `0.1.0` | `APP_VERSION` |
| `request_id` | `3f2a9c0e...` | `null` outside a request (for example during startup) |

## Optional fields

| Field | When |
|-------|------|
| `user_id`, `thread_id`, `run_id` | Added by later features when they apply (NFR-OBS-001) |
| `exception` | On a logged exception: type, message and stack trace, masked |
| any key from `extra={"data": {...}}` | Merged into the top level of the line, masked |

## Request line (FR-013), level INFO, every request including health checks

```json
{"ts": "2026-10-24T09:15:02.481Z", "level": "INFO", "logger": "app.request", "message": "request",
 "env": "development", "version": "0.1.0", "request_id": "3f2a9c0e5b1d4e7f8a6b2c9d0e1f2a3b",
 "method": "GET", "route": "/api/v1/readyz", "status": 200, "duration_ms": 3.2,
 "request_bytes": 0, "response_bytes": 52}
```

`route` is the matched route template when available, otherwise the path. It never includes the query string.

## Request detail line (FR-014), level DEBUG only

`message` is `request detail`. Adds `query` (parsed pairs), `request_headers`, `response_headers`, `request_body` and `response_body`, all masked. Bodies are parsed as JSON when possible, otherwise text, and cut at 64 KB with `"truncated": true`.

## Other lines in this feature

| Logger | Level | `message` | When |
|--------|-------|-----------|------|
| `app.startup` | WARNING | `DEBUG logging is on: request and response content is logged. Development only.` | Startup with `LOG_LEVEL=DEBUG` (FR-015) |
| `app.startup` | INFO | `waiting for database` | Each retry while the database is not reachable |
| `app.startup` | ERROR | `database unreachable` with `host`, `port`, `waited_seconds` | Startup wait exceeded; process exits |
| `alembic.runtime.migration` | INFO | Alembic's own text, for example `Running upgrade  -> 0001, initial` | Each applied revision |
| `app.db.migrate` | INFO | `migrations complete` with `revision` | After upgrade to head, also when nothing was applied |
| `app.db.migrate` | ERROR | `migration failed` with `exception` | A revision failed; process exits |
| `sqlalchemy.*` | WARNING and above | SQLAlchemy's own text | Pool or connection problems. SQL statement logging stays off |
| `app.request` | ERROR | `unhandled error` with `exception` | Unhandled exception in a request (FR-017) |

Configuration errors happen before logging is set up, so they are printed as plain text to standard error (see [configuration.md](configuration.md)).

## Masking (FR-016), at every level

Replacement text is `***`.

1. **By key name**, in any nested dict or list, in headers and in query parameters: any key containing `password`, `passwd`, `secret`, `token`, `api_key`, `apikey`, `authorization`, `cookie`, `session`, `invite` or `credential`, case-insensitive. This covers `Authorization`, `Cookie` and `Set-Cookie` headers.
   **Not masked** (they hold no secret and later features must log them, NFR-OBS-003 d, NFR-OBS-005, NFR-OBS-016): a key ending in `tokens` whose value is a number (token counts such as `input_tokens`, `output_tokens`), and a key named `session_id` or `sessionId` (the per-tab browser session ID). Nothing else is exempt.
2. **In free text** (message, string values, exception text): `Bearer <value>`, `<sensitive-name>=<value>` pairs, the password part of `scheme://user:password@host` URLs, and the literal value of every configured secret setting (4 characters or longer).
3. **Invite URLs in free text** are not matched yet, because their format does not exist. BE-13, which creates invite links, adds the pattern and its test. Until then, rule 1 masks invite values under keys named `invite` and `token` query values.
