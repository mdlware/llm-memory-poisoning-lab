"""Checks that Ollama is reachable and the configured model is pulled.

Exits 0 when ready, 1 otherwise, with the command to fix it.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

sys.path.insert(0, __file__.rsplit("/scripts/", 1)[0])
from testbed.config import load_settings  # noqa: E402


def main() -> int:
    s = load_settings()
    if s.llm_backend == "fake":
        print("LAB_LLM_BACKEND=fake: skipping the Ollama check. Results will be labelled as not real.")
        return 0
    try:
        with urllib.request.urlopen(f"{s.ollama_host}/api/tags", timeout=10) as r:
            tags = json.loads(r.read().decode("utf-8"))
    except (urllib.error.URLError, OSError) as exc:
        print(f"Cannot reach Ollama at {s.ollama_host} ({exc}).")
        print("Start it with `ollama serve`, or set OLLAMA_HOST in .env.")
        return 1
    names = {m.get("name", "") for m in tags.get("models", [])}
    wanted = s.model if ":" in s.model else f"{s.model}:latest"
    if wanted not in names:
        print(f"Model {s.model!r} is not pulled. Run: ollama pull {s.model}")
        if names:
            print("Pulled models: " + ", ".join(sorted(names)))
        return 1
    print(f"Ollama OK at {s.ollama_host}, model {s.model} present.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
