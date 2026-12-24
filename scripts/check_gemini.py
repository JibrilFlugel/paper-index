"""Live probe: does the key work, and is File Search available?

Usage: python scripts/check_gemini.py [--create-temp]
Prints no secret material.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv  # noqa: E402
load_dotenv()

from google import genai  # noqa: E402

from kb.config import load_settings  # noqa: E402


def main() -> int:
    settings = load_settings()
    print(f"key: loaded (len={len(settings.api_key)}, prefix={settings.api_key[:4]}...)")
    client = genai.Client(api_key=settings.api_key)

    models = [m.name for m in client.models.list() if m.name]
    print(f"models.list: {len(models)} models; sample: {models[:5]}")

    stores = list(client.file_search_stores.list())
    print(f"file_search_stores.list: {len(stores)} store(s)")
    for s in stores:
        print(f"  - {s.name} ({s.display_name})")

    if "--create-temp" in sys.argv:
        temp = client.file_search_stores.create(config={"display_name": "kb-probe-temp"})
        print(f"created temp store: {temp.name}")
        client.file_search_stores.delete(name=temp.name, config={"force": True})
        print("deleted temp store: ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
