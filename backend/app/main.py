from fastapi import FastAPI

from app.core import crypto
from app.core.config import Settings, get_settings
from app.core.db import make_engine, make_sessionmaker
from app.core.errors import install_error_handlers
from app.core.storage import LocalStorage
from app.core.throttle import LoginThrottle
from app.models import Base  # noqa: F401  (registers all models)
from app.modules.employees.router import docs_router, org_router
from app.modules.employees.router import router as employees_router
from app.modules.identity.router import (
    audit_router,
    auth_router,
    company_router,
    invitations_router,
    users_router,
)
from app.modules.org.router import routers as org_catalog_routers
from app.modules.platform.router import router as platform_router


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(
        title="HRPay API",
        version="0.1.0",
        docs_url="/api/docs" if settings.env != "production" else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if settings.env != "production" else None,
    )
    engine = make_engine(settings.database_url)
    app.state.settings = settings
    app.state.engine = engine
    app.state.sessionmaker = make_sessionmaker(engine)
    app.state.storage = LocalStorage(settings.storage_dir)
    app.state.throttle = LoginThrottle(settings.login_max_attempts, settings.login_window_seconds)
    install_error_handlers(app)
    crypto.configure(settings)

    @app.get("/api/health", tags=["system"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    for r in (
        auth_router,
        company_router,
        users_router,
        invitations_router,
        audit_router,
        employees_router,
        docs_router,
        org_router,
        platform_router,
        *org_catalog_routers,
    ):
        app.include_router(r)
    return app


app = create_app()
