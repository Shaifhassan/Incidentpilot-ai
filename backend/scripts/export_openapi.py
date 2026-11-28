"""Write the standalone OpenAPI document to docs/openapi.json (for TypeScript client generation).

Usage: uv run python scripts/export_openapi.py [--out docs/openapi.json]
Then in the frontend: npx openapi-typescript docs/openapi.json -o src/api/schema.d.ts
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(ROOT / "docs" / "openapi.json"))
    args = parser.parse_args()
    settings = Settings(_env_file=None, app_env="development", database_url="sqlite+aiosqlite:///:memory:",
                        embedding_backend="hash", log_level="WARNING", enable_api_docs=True)
    spec = create_app(settings).openapi()
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(spec, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    print(f"wrote {out} ({len(spec['paths'])} paths, {len(spec['components']['schemas'])} schemas)")


if __name__ == "__main__":
    main()
