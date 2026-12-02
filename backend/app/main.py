from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import Engine

from app.core.config import Settings, get_settings
from app.core.database import engine, initialize_database
from app.features.auth.routes import router as auth_router
from app.features.profiles.routes import router as profiles_router
from app.features.community.routes import community_router, jobs_router
from app.features.messages.routes import router as messages_router
from app.features.verification.routes import admin_router, router as verification_router


def create_app(
    settings: Settings | None = None,
    database_engine: Engine | None = None,
) -> FastAPI:
    application_settings = settings or get_settings()
    application_engine = database_engine or engine

    @asynccontextmanager
    async def lifespan(_application: FastAPI) -> AsyncIterator[None]:
        initialize_database(application_engine)
        yield

    application = FastAPI(
        title=application_settings.app_name,
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=application_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-CSRF-Token"],
    )
    application.include_router(auth_router)
    application.include_router(profiles_router)
    application.include_router(community_router)
    application.include_router(jobs_router)
    application.include_router(messages_router)
    application.include_router(verification_router)
    application.include_router(admin_router)

    @application.get("/api/health", tags=["health"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return application


app = create_app()
