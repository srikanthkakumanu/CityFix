"""Write the backend's OpenAPI schema to ui/openapi.json (the contract the UI types come from).

Usage: uv run python tools/export_openapi.py [--check]
--check exits 1 when the committed file is out of date, so CI can fail a stale contract.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cityfix.interface.api import AppConfig, Services, create_app  # noqa: E402

TARGET = ROOT / "ui" / "openapi.json"


def schema_text() -> str:
    # The schema does not depend on the services, so none are needed to describe the routes.
    app = create_app(Services(None, None, None, None), AppConfig())  # type: ignore[arg-type]
    return json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n"


def main(argv: list[str]) -> int:
    text = schema_text()
    if "--check" in argv:
        if not TARGET.exists() or TARGET.read_text() != text:
            print("ui/openapi.json is out of date: run `uv run python tools/export_openapi.py`")
            return 1
        return 0
    TARGET.write_text(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
