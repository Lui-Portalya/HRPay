"""Imports every model so Base.metadata is complete (used by Alembic and tests)."""

from app.core.models_base import Base
from app.modules.employees import models as employee_models  # noqa: F401
from app.modules.identity import models as identity_models  # noqa: F401
from app.modules.org import models as org_models  # noqa: F401

__all__ = ["Base"]
