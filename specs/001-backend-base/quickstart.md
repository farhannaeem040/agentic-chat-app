# Quickstart: Backend Base

How to run the feature and check each user story by hand. Response bodies and log fields are defined in [contracts/](contracts/); tables in [data-model.md](data-model.md).

Commands are for PowerShell on Windows. Use `curl.exe` (not the PowerShell `curl` alias).

## Prerequisites

- Docker Desktop running
- A local `.env` in the repository root with the keys in [configuration.md](contracts/configuration.md) (git-ignored, never committed; constitution v1.1.0 removed `.env.example`)
- The repository checked out on branch `001-backend-base`

## 1. Start the stack (User Story 1, SC-001)

```powershell
docker compose up --build -d
docker compose ps
```

Expected: `db` becomes `healthy` first, then `app` starts and becomes `healthy`.

```powershell
curl.exe -i http://localhost:8090/healthz
curl.exe -i http://localhost:8090/readyz
curl.exe -i http://localhost:8090/api/v1/readyz
```

Expected: `200` with the bodies in [http-api.md](contracts/http-api.md), an `X-Request-ID` header and the three security headers.

```powershell
docker compose port db 5432
```

Expected: `127.0.0.1:5434`, never `0.0.0.0` (FR-021). The database is reachable from this PC only, not from other computers.

To browse the tables in pgAdmin (or DBeaver): host `localhost`, port `5434`, database `chatapp`, user `chatapp`, password `POSTGRES_PASSWORD` from `.env`. The test run uses a separate database, `chatapp_test`.

## 2. Readiness follows the database (User Story 1, SC-002)

```powershell
docker compose stop db
curl.exe -i http://localhost:8090/readyz     # 503, status not_ready
curl.exe -i http://localhost:8090/healthz    # still 200
docker compose start db
# wait about 10 seconds
curl.exe -i http://localhost:8090/readyz     # 200 again, no app restart
```

## 3. Configuration errors (User Story 2, SC-006)

```powershell
docker compose run --rm -e POSTGRES_PASSWORD= app
docker compose run --rm -e LOG_LEVEL=LOUD app
docker compose run --rm -e LOG_LEVEL=DEBUG -e APP_ENV=production app
```

Expected: each exits with code 1 and the plain-text message from [configuration.md](contracts/configuration.md) naming the key. The password value never appears.

Also check: `git check-ignore .env` prints `.env`.

## 4. Request IDs and logs (User Story 3, SC-003 to SC-005)

```powershell
curl.exe -i -H "X-Request-ID: manual-check-1" http://localhost:8090/healthz
curl.exe -i http://localhost:8090/no-such-page
docker compose logs app --tail 20
```

Expected:
- The first response returns `X-Request-ID: manual-check-1`, and a log line with `"request_id": "manual-check-1"` and `"message": "request"`.
- The 404 body has `error.request_id` equal to the response header.
- At `LOG_LEVEL=INFO`, no line contains a request or response body.

DEBUG check: set `LOG_LEVEL=DEBUG` in `.env`, run `docker compose up -d app`, and send a request with a secret header:

```powershell
curl.exe -i -H "Authorization: Bearer abc123secret" -H "Cookie: session=xyz789" http://localhost:8090/healthz
docker compose logs app --tail 20
```

Expected: a startup WARNING about DEBUG, a `request detail` line with headers, and `***` in place of `abc123secret` and `xyz789`. Set `LOG_LEVEL=INFO` again afterwards.

Development log file: `logs/backend.log` exists on the host and has the same lines.

## 5. Tables and migrations (User Story 4, SC-007)

```powershell
docker compose exec db psql -U chatapp -d chatapp -c "\dt"
docker compose exec db psql -U chatapp -d chatapp -c "select * from alembic_version"
docker compose exec db psql -U chatapp -d chatapp -c "select id, login_identifier from users"
```

Expected: `users`, `threads`, `messages`, `alembic_version`; version `0001`; exactly one user, `dev`.

```powershell
docker compose down
docker compose up --build -d
docker compose exec db psql -U chatapp -d chatapp -c "select count(*) from users"
```

Expected: still one user, no `Running upgrade` line on the second start, data kept (named volume `pgdata`).

### Creating a new migration (later features)

Like `dotnet ef migrations add`. Change the models in `backend/app/db/models.py`, then generate the revision inside the container with the source mounted so the file lands in the repository:

```powershell
docker compose run --rm -v ./backend:/app app alembic revision --autogenerate --rev-id 0002 -m "short name"
```

Read the new file in `backend/migrations/versions/` and fix anything autogenerate missed (for example `CHECK` constraints or expression indexes) before committing. It is applied on the next start.

## 6. Tests (User Story 5, SC-008)

```powershell
docker compose run --rm app pytest
```

Expected: all tests pass in under 2 minutes, with no internet connection needed. The development database is unchanged afterwards (`select count(*) from threads` gives the same result before and after).

Unit tests only, on the host without Docker (needs Python 3.12 and `pip install -r backend/requirements-dev.txt`):

```powershell
cd backend
pytest tests/unit
```

## Clean up

```powershell
docker compose down        # keeps data
docker compose down -v     # also deletes the database volume
```
