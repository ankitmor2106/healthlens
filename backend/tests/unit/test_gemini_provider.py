"""Gemini provider behaviour with a fake SDK client (no network)."""

import json
from types import SimpleNamespace

import pytest
from google.genai import errors

from app.ai.providers.gemini_provider import GeminiProvider
from app.ai.schemas import INTERPRETATION_JSON_SCHEMA
from app.core.errors import PermanentProcessingError, TransientProcessingError


def _response(text: str, finish: str = "STOP"):
    return SimpleNamespace(text=text, candidates=[SimpleNamespace(finish_reason=finish)], model_version="gemini-test",
                           usage_metadata=SimpleNamespace(prompt_token_count=10, candidates_token_count=5))


class FakeModels:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.configs = []

    def generate_content(self, *, model, contents, config):
        self.configs.append(config)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def _provider(outcomes):
    models = FakeModels(outcomes)
    return GeminiProvider(client=SimpleNamespace(models=models)), models


def _client_error(code: int, message: str) -> errors.ClientError:
    return errors.ClientError(code, {"error": {"code": code, "message": message, "status": "INVALID_ARGUMENT"}})


def test_structured_json_request_and_result():
    p, models = _provider([_response(json.dumps({"overall_summary": "x"}))])
    out = p.generate_json(system="sys", user="{}", schema=INTERPRETATION_JSON_SCHEMA)
    assert json.loads(out.text)["overall_summary"] == "x"
    assert out.provider == "gemini" and out.model == "gemini-test" and out.usage["input_tokens"] == 10
    cfg = models.configs[0]
    assert cfg.response_mime_type == "application/json" and cfg.response_json_schema == INTERPRETATION_JSON_SCHEMA
    assert cfg.system_instruction == "sys"


def test_schema_rejection_falls_back_to_json_mode():
    p, models = _provider([_client_error(400, "Invalid JSON schema: additionalProperties"), _response("{}")])
    p.generate_json(system="sys", user="{}", schema=INTERPRETATION_JSON_SCHEMA)
    assert models.configs[1].response_json_schema is None
    assert "JSON Schema" in models.configs[1].system_instruction


@pytest.mark.parametrize(("outcome", "exc"), [
    (_client_error(429, "quota"), TransientProcessingError),
    (_client_error(404, "model not found"), PermanentProcessingError),
    (_client_error(403, "permission denied"), PermanentProcessingError),
    (errors.ServerError(503, {"error": {"code": 503, "message": "unavailable"}}), TransientProcessingError),
    (_response("", finish="SAFETY"), PermanentProcessingError),
    (_response("{", finish="MAX_TOKENS"), TransientProcessingError),
])
def test_errors_are_classified(outcome, exc):
    p, _ = _provider([outcome])
    with pytest.raises(exc):
        p.generate_json(system="s", user="{}", schema=INTERPRETATION_JSON_SCHEMA)


def test_config_requires_key_and_gemini_model(monkeypatch):
    from app.core.config import ConfigurationError, Settings

    with pytest.raises(ConfigurationError):
        Settings(ai_provider="gemini", ai_api_key=None)
    with pytest.raises(ConfigurationError):
        Settings(ai_provider="gemini", ai_api_key="k", ai_model="claude-opus-5-5")
    assert Settings(ai_provider="gemini", ai_api_key="k", ai_model="gemini-2.5-flash").ai_provider == "gemini"


def test_overloaded_model_falls_back(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "ai_fallback_models", "gemini-backup")
    p, models = _provider([errors.ServerError(503, {"error": {"code": 503, "message": "high demand"}}), _response("{}")])
    seen = []
    original = models.generate_content

    def spy(*, model, contents, config):
        seen.append(model)
        return original(model=model, contents=contents, config=config)

    models.generate_content = spy
    out = p.generate_json(system="s", user="{}", schema=INTERPRETATION_JSON_SCHEMA)
    assert seen == [p.model, "gemini-backup"] and out.text == "{}"
