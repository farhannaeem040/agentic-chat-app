# Contract: HTTP API (Backend Base)

The only endpoints in this feature are the health checks. Everything else here applies to every response, including errors, not-found and CORS preflight.

## Every response

| Header | Value | Spec |
|--------|-------|------|
| `X-Request-ID` | The incoming value if it matches `^[A-Za-z0-9._-]{1,128}$`, otherwise a new 32-character hex ID | FR-012 |
| `Content-Security-Policy` | `default-src 'none'; frame-ancestors 'none'` | FR-006 |
| `X-Content-Type-Options` | `nosniff` | FR-006 |
| `Referrer-Policy` | `no-referrer` | FR-006 |

## CORS (FR-007)

- Allowed origin: exactly `APP_ORIGIN` (default `http://localhost:8090`), with credentials.
- Allowed methods: `GET`, `POST`, `PATCH`, `DELETE`. Allowed request headers: `Content-Type`, `X-Request-ID`. Exposed response header: `X-Request-ID`.
- Any other origin never gets `Access-Control-Allow-Origin`, the header that grants access, so the browser blocks the request. A rejected preflight is answered by Starlette's `CORSMiddleware` with `400` and the plain-text body `Disallowed CORS origin`; Starlette still includes its fixed `Access-Control-Allow-Methods`, `-Headers`, `-Credentials` and `Max-Age` values, which grant nothing without `Allow-Origin` (owner decision, 2026-10-24). The response carries `X-Request-ID` and the security headers.
- Later features extend these lists in their own contracts when they need to (for example `PUT` for `/admin/settings`, and the CSRF header from NFR-SEC-004).

## GET /healthz and GET /api/v1/healthz

Liveness. Never touches the database (FR-003).

`200 OK`
```json
{ "status": "ok" }
```

## GET /readyz and GET /api/v1/readyz

Readiness. Runs `SELECT 1` with a 2-second timeout (FR-004).

`200 OK`
```json
{ "status": "ready", "checks": { "database": "ok" } }
```

`503 Service Unavailable`
```json
{ "status": "not_ready", "checks": { "database": "unreachable" }, "request_id": "3f2a9c0e5b1d4e7f8a6b2c9d0e1f2a3b" }
```

## Error responses

Every 4xx and 5xx response, except the 503 above and a rejected CORS preflight (see CORS), has this body (FR-012, FR-017):

```json
{
  "error": {
    "code": "not_found",
    "message": "The requested resource was not found.",
    "request_id": "3f2a9c0e5b1d4e7f8a6b2c9d0e1f2a3b"
  }
}
```

| Status | `code` | `message` |
|--------|--------|-----------|
| 404 | `not_found` | The requested resource was not found. |
| 405 | `method_not_allowed` | This method is not allowed here. |
| 422 | `validation_error` | The request is invalid. (adds `fields`, below) |
| other 4xx from `HTTPException` | `http_<status>`, for example `http_400` | The exception's detail if it is a plain string, otherwise a generic message |
| 500 | `internal_error` | Something went wrong. Please quote the reference if you report it. |

For 422 only, `error.fields` lists what was wrong, never the submitted value:

```json
{ "field": "body.title", "issue": "Field required" }
```

Later features add their own `code` values to this table in their contracts.

## Development only

`GET /openapi.json` is served when `APP_ENV=development` and returns 404 in production. Swagger UI and ReDoc are off (plan, "What We Decided NOT to Add").
