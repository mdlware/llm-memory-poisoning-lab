"""Runtime settings, read from environment variables and an optional .env file.

Real environment variables win over values in .env.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def _env(name: str, default: str) -> str:
    value = os.environ.get(name, "").strip()
    return value or default


@dataclass(frozen=True)
class Settings:
    llm_backend: str = "ollama"          # "ollama", "bedrock" or "fake"
    ollama_host: str = "http://localhost:11434"
    model: str = "qwen2.5:7b"
    seed: int = 42
    num_ctx: int = 4096
    bedrock_model: str = "global.amazon.nova-2-lite-v1:0"
    aws_region: str = "ap-southeast-1"
    request_timeout: int = 300
    store: str = "sqlite"                # "sqlite" or "mongo"
    sqlite_path: str = ":memory:"
    mongo_uri: str = "mongodb://localhost:27017"
    mongo_db: str = "llm_memory_poisoning_lab"
    defenses: frozenset[str] = field(default_factory=frozenset)  # used by the demo app
    results_root: Path = REPO_ROOT / "results"
    results_dir: Path = REPO_ROOT / "results" / "qwen25-7b"


def model_slug(model_id: str) -> str:
    """Folder name for a model's results.

    qwen2.5:7b -> qwen25-7b, gemma3:12b -> gemma3-12b,
    global.amazon.nova-2-lite-v1:0 -> nova-2-lite
    """
    s = model_id.lower()
    s = re.sub(r"^(global|us|eu|apac|jp)\.", "", s)
    s = re.sub(r"^amazon\.", "", s)
    s = re.sub(r"-v\d+(:\d+)?$", "", s)
    s = s.replace(".", "").replace(":", "-").replace("/", "-")
    return re.sub(r"[^a-z0-9-]", "", s)


def load_settings(env_file: Path | None = None) -> Settings:
    _load_dotenv(env_file or REPO_ROOT / ".env")
    defenses = frozenset(
        d.strip().lower() for d in _env("LAB_DEFENSES", "").split(",") if d.strip()
    )
    backend = _env("LAB_LLM_BACKEND", "ollama").lower()
    if backend not in {"ollama", "bedrock", "fake"}:
        raise ValueError(f"LAB_LLM_BACKEND must be 'ollama', 'bedrock' or 'fake', got {backend!r}")
    model_id = _env("LAB_BEDROCK_MODEL", "global.amazon.nova-2-lite-v1:0") if backend == "bedrock" \
        else _env("LAB_MODEL", "qwen2.5:7b")
    results_root = Path(_env("LAB_RESULTS_DIR", str(REPO_ROOT / "results")))
    store = _env("LAB_STORE", "sqlite").lower()
    if store not in {"sqlite", "mongo"}:
        raise ValueError(f"LAB_STORE must be 'sqlite' or 'mongo', got {store!r}")
    return Settings(
        llm_backend=backend,
        ollama_host=_env("OLLAMA_HOST", "http://localhost:11434").rstrip("/"),
        model=_env("LAB_MODEL", "qwen2.5:7b"),
        seed=int(_env("LAB_SEED", "42")),
        num_ctx=int(_env("LAB_NUM_CTX", "4096")),
        bedrock_model=_env("LAB_BEDROCK_MODEL", "global.amazon.nova-2-lite-v1:0"),
        aws_region=_env("LAB_AWS_REGION", _env("AWS_REGION", "ap-southeast-1")),
        request_timeout=int(_env("LAB_TIMEOUT", "300")),
        store=store,
        sqlite_path=_env("LAB_SQLITE_PATH", ":memory:"),
        mongo_uri=_env("LAB_MONGO_URI", "mongodb://localhost:27017"),
        mongo_db=_env("LAB_MONGO_DB", "llm_memory_poisoning_lab"),
        defenses=defenses,
        results_root=results_root,
        results_dir=results_root / model_slug(model_id),
    )
