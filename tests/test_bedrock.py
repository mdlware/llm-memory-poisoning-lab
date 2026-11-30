"""Bedrock backend tests with a stub client. No AWS calls."""

from testbed.config import load_settings
from testbed.llm import BedrockLLM


class StubClient:
    def __init__(self, reply="{}", fail_temperature=False):
        self.reply = reply
        self.fail_temperature = fail_temperature
        self.requests = []

    def converse(self, **req):
        self.requests.append(req)
        if self.fail_temperature and req["inferenceConfig"]["temperature"] == 0:
            raise ValueError("ValidationException: temperature must be greater than 0")
        return {
            "output": {"message": {"content": [
                {"reasoningContent": {"reasoningText": {"text": "thinking"}}},
                {"text": self.reply},
            ]}},
            "usage": {"inputTokens": 120, "outputTokens": 30},
        }


def test_request_shape_and_text_only_output(monkeypatch):
    monkeypatch.setenv("LAB_LLM_BACKEND", "bedrock")
    stub = StubClient('{"action": "none", "reply": "hi"}')
    llm = BedrockLLM(load_settings(), client=stub)
    out = llm.complete("answer", "sys", "user", json_mode=True)

    assert out == '{"action": "none", "reply": "hi"}'
    req = stub.requests[0]
    assert req["modelId"] == "global.amazon.nova-2-lite-v1:0"
    assert req["inferenceConfig"]["temperature"] == 0
    assert req["additionalModelRequestFields"] == {"reasoningConfig": {"type": "disabled"}}
    assert req["messages"][0]["content"][0]["text"] == "user"
    assert (llm.input_tokens, llm.output_tokens) == (120, 30)


def test_temperature_fallback(monkeypatch):
    monkeypatch.setenv("LAB_LLM_BACKEND", "bedrock")
    stub = StubClient("ok", fail_temperature=True)
    llm = BedrockLLM(load_settings(), client=stub)
    assert llm.complete("answer", "sys", "user") == "ok"
    assert llm.temperature == 1e-5


def test_region_and_model_from_env(monkeypatch):
    monkeypatch.setenv("LAB_AWS_REGION", "ap-southeast-1")
    monkeypatch.setenv("LAB_BEDROCK_MODEL", "global.amazon.nova-2-lite-v1:0")
    s = load_settings()
    assert s.aws_region == "ap-southeast-1"
    assert BedrockLLM(s, client=StubClient()).describe() == "bedrock:global.amazon.nova-2-lite-v1:0 (ap-southeast-1)"


def test_results_folder_per_model(monkeypatch):
    from testbed.config import model_slug

    assert model_slug("qwen2.5:7b") == "qwen25-7b"
    assert model_slug("gemma3:12b") == "gemma3-12b"
    assert model_slug("global.amazon.nova-2-lite-v1:0") == "nova-2-lite"
    monkeypatch.delenv("LAB_RESULTS_DIR", raising=False)
    monkeypatch.setenv("LAB_LLM_BACKEND", "bedrock")
    assert load_settings().results_dir.name == "nova-2-lite"
