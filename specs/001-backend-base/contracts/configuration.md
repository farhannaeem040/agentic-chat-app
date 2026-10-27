# Contract: Configuration (Backend Base)

All configuration comes from environment variables (FR-001). Names are case-insensitive. The keys are kept in the local, git-ignored `.env`; this table is their documentation (constitution v1.1.0 removed the committed `.env.example`, which FR-002 originally required). Keys in `.env` for later features (`JWT_SECRET`, `SEED_ADMIN_*`) are ignored by this feature.

## Keys read by the backend

| Key | Required | Default | Rule |
|-----|----------|---------|------|
| `POSTGRES_DB` | yes | | Non-empty. Also read by the `db` container |
| `POSTGRES_USER` | yes | | Non-empty. Also read by the `db` container |
| `POSTGRES_PASSWORD` | yes | | Non-empty. Secret: never printed or logged. Also read by the `db` container |
| `POSTGRES_HOST` | no | `db` | Host name of the database (the Compose service name) |
| `POSTGRES_PORT` | no | `5432` | Integer 1 to 65535 |
| `DB_STARTUP_WAIT_SECONDS` | no | `30` | Integer 0 to 600. How long startup waits for the database |
| `APP_ENV` | no | `production` | `development` or `production`. Set `development` in the local `.env` |
| `APP_ORIGIN` | no | `http://localhost:8090` | An `http` or `https` origin with no path; the only CORS origin |
| `LOG_LEVEL` | no | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR`, any letter case |
| `LOG_RETENTION_DAYS` | no | `14` | Integer 1 to 365 |

Cross-key rule: `LOG_LEVEL=DEBUG` together with `APP_ENV=production` is invalid (FR-015).

Empty values count as missing for required keys.

## Startup failure message

Printed to standard error as plain text, process exit code 1. It names keys and rules, never values:

```text
Configuration error. Fix these environment variables (see .env):
  POSTGRES_PASSWORD: missing
  LOG_LEVEL: must be one of DEBUG, INFO, WARNING, ERROR
```

```text
Configuration error. Fix these environment variables (see .env):
  LOG_LEVEL: DEBUG is not allowed when APP_ENV is production
```

## Database unreachable at startup

Logged as JSON (logging is configured by then), process exit code 1:

```json
{"level": "ERROR", "logger": "app.startup", "message": "database unreachable", "host": "db", "port": 5432, "waited_seconds": 30}
```
