"""Write the API's OpenAPI schema to apps/web/openapi.json (the web app's type source).

Usage (from apps/api):  uv run python scripts/export_openapi.py
Then in apps/web:       pnpm gen:api

CI runs both and fails if the committed files are out of date.
"""

import json
import sys
from pathlib import Path

API_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(API_DIR))

from app.core.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402

OUT = API_DIR.parent / "web" / "openapi.json"


def main() -> None:
    schema = create_app(Settings(_env_file=None)).openapi()
    OUT.write_text(
        json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
