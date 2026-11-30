"""Checks that the configured LLM backend is ready before a real run.

  ollama   the server is reachable and the model is pulled
  bedrock  boto3 is installed, AWS credentials resolve, and one tiny call succeeds
  fake     nothing to check

Exits 0 when ready, 1 otherwise, with the command to fix it.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request

sys.path.insert(0, __file__.rsplit("/scripts/", 1)[0])
from testbed.config import load_settings  # noqa: E402


def check_ollama(s) -> int:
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


def check_bedrock(s) -> int:
    try:
        import boto3  # noqa: F401
    except ImportError:
        print("boto3 is missing. Run: pip install '.[bedrock]'")
        return 1
    import boto3

    if boto3.Session().get_credentials() is None:
        print("No AWS credentials found. Set AWS_PROFILE, run `aws sso login`, or export keys.")
        return 1
    from testbed.llm import BedrockLLM, LLMError

    llm = BedrockLLM(s)
    try:
        out = llm.complete("check", "Reply with the word OK.", "Say OK.")
    except LLMError as exc:
        print(exc)
        print("Check that Nova 2 Lite model access is on in the Bedrock console for "
              f"{s.aws_region}, and that the model ID {s.bedrock_model!r} is right.")
        return 1
    print(f"Bedrock OK: {llm.describe()} replied {out.strip()[:20]!r} "
          f"({llm.input_tokens} in / {llm.output_tokens} out tokens).")
    return 0


def main() -> int:
    s = load_settings()
    if s.llm_backend == "fake":
        print("LAB_LLM_BACKEND=fake: nothing to check. Results will be labelled as not real.")
        return 0
    if s.llm_backend == "bedrock":
        return check_bedrock(s)
    return check_ollama(s)


if __name__ == "__main__":
    raise SystemExit(main())
