"""Writes the API schema to frontend/openapi.json (input for the generated TS client)."""

import json
import sys
from pathlib import Path

from app.core.config import Settings
from app.main import create_app

out = Path(sys.argv[1] if len(sys.argv) > 1 else "../frontend/openapi.json")
app = create_app(Settings(env="test", database_url="sqlite:///:memory:"))
out.write_text(json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n")
print(f"wrote {out}")
