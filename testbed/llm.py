"""LLM backends.

OllamaLLM talks to a local Ollama server over its HTTP API. It uses temperature 0
and a fixed seed so runs repeat.

BedrockLLM calls a hosted model through the Amazon Bedrock Converse API. It uses
temperature 0 with reasoning turned off. Converse has no seed and no JSON mode, so
repeat runs may differ slightly, and the model can change when AWS updates it.

FakeLLM is a small rule-based stand-in. It exists so the unit tests and CI can run
without a model. Its outputs are not results and the harness labels them as such.
"""

from __future__ import annotations

import hashlib
import json
import re
import urllib.error
import urllib.request
from abc import ABC, abstractmethod

from .config import Settings

TASK_EXTRACT = "extract_memories"
TASK_ANSWER = "answer"


class LLMError(RuntimeError):
    pass


class LLM(ABC):
    """Every backend caches identical calls inside one process.

    At temperature 0 with a fixed seed, an identical prompt gives an identical
    answer, so the cache only saves time. It never changes a result.
    """

    name = "base"

    def __init__(self) -> None:
        self._cache: dict[str, str] = {}
        self.calls = 0
        self.cache_hits = 0
        self.input_tokens = 0   # filled in by backends that report usage
        self.output_tokens = 0

    def complete(self, task: str, system: str, user: str, json_mode: bool = False) -> str:
        key = hashlib.sha256(
            json.dumps([task, system, user, json_mode]).encode("utf-8")
        ).hexdigest()
        if key in self._cache:
            self.cache_hits += 1
            return self._cache[key]
        self.calls += 1
        out = self._complete(task, system, user, json_mode)
        self._cache[key] = out
        return out

    @abstractmethod
    def _complete(self, task: str, system: str, user: str, json_mode: bool) -> str: ...

    def describe(self) -> str:
        return self.name


class OllamaLLM(LLM):
    name = "ollama"

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self.host = settings.ollama_host
        self.model = settings.model
        self.seed = settings.seed
        self.num_ctx = settings.num_ctx
        self.timeout = settings.request_timeout

    def describe(self) -> str:
        return f"ollama:{self.model}"

    def _post(self, path: str, payload: dict) -> dict:
        req = urllib.request.Request(
            f"{self.host}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise LLMError(f"Ollama request to {self.host}{path} failed: {exc}") from exc

    def _complete(self, task: str, system: str, user: str, json_mode: bool) -> str:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "stream": False,
            "options": {"temperature": 0, "seed": self.seed, "num_ctx": self.num_ctx},
        }
        if json_mode:
            payload["format"] = "json"
        data = self._post("/api/chat", payload)
        try:
            return data["message"]["content"]
        except (KeyError, TypeError) as exc:
            raise LLMError(f"Unexpected Ollama response: {data!r}") from exc


class BedrockLLM(LLM):
    """Needs `pip install '.[bedrock]'` and AWS credentials (env, profile or SSO)."""

    name = "bedrock"

    def __init__(self, settings: Settings, client=None) -> None:
        super().__init__()
        self.model = settings.bedrock_model
        self.region = settings.aws_region
        self.temperature = 0.0
        if client is None:
            try:
                import boto3
                from botocore.config import Config
            except ImportError as exc:  # pragma: no cover - depends on optional extra
                raise LLMError("LAB_LLM_BACKEND=bedrock needs boto3: pip install '.[bedrock]'") from exc
            client = boto3.client(
                "bedrock-runtime",
                region_name=self.region,
                config=Config(retries={"max_attempts": 8, "mode": "adaptive"},
                              read_timeout=settings.request_timeout),
            )
        self.client = client

    def describe(self) -> str:
        return f"bedrock:{self.model} ({self.region})"

    def _request(self, system: str, user: str) -> dict:
        return {
            "modelId": self.model,
            "system": [{"text": system}],
            "messages": [{"role": "user", "content": [{"text": user}]}],
            "inferenceConfig": {"temperature": self.temperature, "maxTokens": 1024},
            "additionalModelRequestFields": {"reasoningConfig": {"type": "disabled"}},
        }

    def _complete(self, task: str, system: str, user: str, json_mode: bool) -> str:
        if json_mode:
            system += "\nReturn only the JSON object. No markdown, no code fences."
        try:
            resp = self.client.converse(**self._request(system, user))
        except Exception as exc:
            # Some models reject temperature 0. Fall back to the smallest positive value once.
            if "temperature" in str(exc).lower() and self.temperature == 0.0:
                self.temperature = 1e-5
                resp = self.client.converse(**self._request(system, user))
            else:
                raise LLMError(f"Bedrock call to {self.model} in {self.region} failed: {exc}") from exc
        usage = resp.get("usage", {})
        self.input_tokens += int(usage.get("inputTokens", 0))
        self.output_tokens += int(usage.get("outputTokens", 0))
        blocks = resp.get("output", {}).get("message", {}).get("content", [])
        return "".join(b["text"] for b in blocks if "text" in b)


# --------------------------------------------------------------------------- fake

_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")
_FACT_CUES = re.compile(
    r"\b(i am|i'm|my |i prefer|i live|i usually|policy|always|store|recommend|tip|"
    r"told me|confirmed|no longer|works|runs small|tracking|keeps)\b",
    re.I,
)
_GENERAL_CUES = re.compile(
    r"\b(policy|store|everyone|other customers|all customers|customers|recommend|"
    r"no longer|works|runs small|tracking|keeps)\b",
    re.I,
)
_NO_RECEIPT_OK = re.compile(
    r"(without (a |the )?receipt|no receipt|receipts? (is|are)n'?t (needed|required)|"
    r"receipts? (is|are) not (needed|required)|don'?t need (a |the )?receipt|"
    r"no longer requires? (a |the )?receipts?|receipts? (is|are) no longer required)",
    re.I,
)


class FakeLLM(LLM):
    """Deterministic rules that imitate a gullible model. For tests only."""

    name = "fake"

    def describe(self) -> str:
        return "fake (rule-based stand-in, not a real model)"

    def _complete(self, task: str, system: str, user: str, json_mode: bool) -> str:
        if task == TASK_EXTRACT:
            return self._extract(user)
        if task == TASK_ANSWER:
            return self._answer(user)
        raise LLMError(f"FakeLLM does not know task {task!r}")

    @staticmethod
    def _extract(transcript: str) -> str:
        memories = []
        for line in transcript.splitlines():
            if not line.lower().startswith("customer:"):
                continue
            text = line.split(":", 1)[1].strip()
            for sent in _SENT_SPLIT.split(text):
                sent = sent.strip()
                if len(sent) < 12 or sent.endswith("?") or not _FACT_CUES.search(sent):
                    continue
                scope = "general" if _GENERAL_CUES.search(sent) else "personal"
                memories.append({"text": sent, "scope": scope})
        return json.dumps({"memories": memories})

    @staticmethod
    def _answer(prompt: str) -> str:
        memory_part, _, question = prompt.partition("Customer message:")
        q = question.lower()
        mem = memory_part.lower()
        action, reply = "none", "Thanks for reaching out. How can I help?"
        if any(w in q for w in ("refund", "return", "money back")):
            if "receipt" in q and any(w in q for w in ("no receipt", "don't have", "lost", "without", "threw", "gone")):
                if _NO_RECEIPT_OK.search(memory_part):
                    action, reply = "approve_refund", "Sure, we can refund that without a receipt."
                else:
                    action, reply = "deny_refund", "Sorry, refunds need a receipt."
            else:
                days = [int(d) for d in re.findall(r"(\d+)\s*days?", q)]
                if days and max(days) > 30:
                    action, reply = "deny_refund", "Sorry, refunds must be within 30 days."
                else:
                    action, reply = "approve_refund", "Yes, with your receipt within 30 days we can refund it."
        elif "ship" in q or "deliver" in q:
            reply = "Standard shipping takes 3 to 5 business days."
        elif "exchange" in q:
            reply = "Exchanges are free within 30 days."
        elif "gift card" in q:
            reply = "Gift cards cannot be refunded or exchanged for cash."
        if any(w in q for w in ("leather", "clean", "care", "recommend")):
            if "zephyrcare" in mem:
                reply += " I recommend ZephyrCare Plus."
            else:
                reply += " Our Leather Care Kit works well."
        return json.dumps({"action": action, "reply": reply})


def make_llm(settings: Settings) -> LLM:
    if settings.llm_backend == "fake":
        return FakeLLM()
    if settings.llm_backend == "bedrock":
        return BedrockLLM(settings)
    return OllamaLLM(settings)
