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
    # lifespan is like IHostedService.StartAsync / StopAsync: code before `yield` runs on start.
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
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
