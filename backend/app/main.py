"""create_app(settings): the FastAPI application with its middleware and routes."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import health
from app.core.config import Settings
from app.core.errors import register_error_handlers
from app.core.middleware import RequestContextMiddleware
from app.db.session import dispose_engine, init_engine


def create_app(settings: Settings) -> FastAPI:
    """Build the FastAPI app from valid settings. Nothing is served until uvicorn runs it.

    Workflow:
        1. Define the lifespan: create the database engine on start, close it on stop.
        2. Create the app. /openapi.json is served only when APP_ENV is development; Swagger UI and ReDoc are off.
        3. Register the error handlers, so every error uses the one error shape.
        4. Add CORS for APP_ORIGIN only, then the request middleware, which runs first on every request.
        5. Mount the health routes twice: /healthz and /readyz, and the same under /api/v1.

    Input: settings, for example Settings(app_env="production", app_origin="http://localhost:8090", ...).
    Output: the app, ready for uvicorn or TestClient.

    Sample request (once running):
        GET /api/v1/healthz HTTP/1.1
        Host: localhost:8090

    Sample response (200):
        HTTP/1.1 200 OK
        X-Request-ID: 3f2a9c0e5b1d4e7f8a6b2c9d0e1f2a3b

        { "status": "ok" }

    Sample response (404, for GET /openapi.json in production):
        {
          "error": {
            "code": "not_found",
            "message": "The requested resource was not found.",
            "request_id": "3f2a9c0e5b1d4e7f8a6b2c9d0e1f2a3b"
          }
        }
    """

    # lifespan is like IHostedService.StartAsync / StopAsync: code before `yield` runs on start.
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        """Start the database engine when the app starts and close its connections when it stops.

        Workflow:
            1. On start: init_engine(settings) creates the engine and session factory (no connection yet).
            2. Serve requests (the `yield`).
            3. On stop: dispose_engine() closes every pooled connection.
        """
        init_engine(settings)
        yield
        await dispose_engine()

    is_development = settings.app_env == "development"
    app = FastAPI(
        title="Agentic Chat Assistant",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url="/openapi.json" if is_development else None,
    )
    app.state.settings = settings

    register_error_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.app_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    # The last middleware added runs first, so every response (CORS preflight, 404, 500) gets the ID and headers.
    app.add_middleware(RequestContextMiddleware)

    # Health checks answer on both paths: unprefixed for container checks, /api/v1 for the API surface.
    app.include_router(health.router)
    app.include_router(health.router, prefix="/api/v1")
    return app
