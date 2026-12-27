"""Write the API's OpenAPI schema to frontend/openapi.json (no running server needed)."""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
# The schema does not depend on secrets; placeholders let this run without a .env.
for name in ("POSTGRES_PASSWORD", "S3_ACCESS_KEY", "S3_SECRET_KEY", "JWT_SECRET"):
    os.environ.setdefault(name, "unused")

from app.main import create_app  # noqa: E402

out = ROOT / "frontend" / "openapi.json"
out.write_text(json.dumps(create_app().openapi(), indent=2) + "\n", encoding="utf-8")
print(f"Wrote {out.relative_to(ROOT)}")
