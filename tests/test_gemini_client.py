import pytest
from pydantic import BaseModel

from src.intelligence.gemini_client import (
    PREFERRED_MODELS,
    GeminiIntelligenceClient,
    clean_json_text,
    negotiate_active_model,
)


class DummySchema(BaseModel):
    verdict: str
    score: float


class MockModelResponse:
    def __init__(self, text: str):
        self.text = text


class MockModels:
    def __init__(self, response_text: str):
        self._response_text = response_text
        self.last_contents = None
        self.last_config = None

    def generate_content(self, model: str, contents: str, config=None):
        self.last_contents = contents
        self.last_config = config
        return MockModelResponse(self._response_text)


class MockGenaiClient:
    def __init__(self, response_text: str = '{"verdict": "START", "score": 22.5}'):
        self.models = MockModels(response_text)


def test_gemini_client_init_default_pro():
    mock_sdk = MockGenaiClient()
    client = GeminiIntelligenceClient(mock_client=mock_sdk)
    assert client.model in PREFERRED_MODELS


def test_gemini_client_custom_model():
    mock_sdk = MockGenaiClient()
    client = GeminiIntelligenceClient(model="custom-pro-model", mock_client=mock_sdk)
    assert client.model == "custom-pro-model"


def test_generate_structured_success():
    mock_sdk = MockGenaiClient('{"verdict": "WIN", "score": 99.0}')
    client = GeminiIntelligenceClient(mock_client=mock_sdk)

    result = client.generate_structured(
        prompt="Analyze matchup",
        response_schema=DummySchema,
    )
    assert isinstance(result, DummySchema)
    assert result.verdict == "WIN"
    assert result.score == 99.0
    assert mock_sdk.models.last_contents == "Analyze matchup"


def test_generate_text_success():
    mock_sdk = MockGenaiClient("Detailed scouting report text")
    client = GeminiIntelligenceClient(mock_client=mock_sdk)

    text = client.generate_text("Generate report")
    assert text == "Detailed scouting report text"


def test_generate_structured_error_handling():
    class ErrorModels:
        def generate_content(self, *args, **kwargs):
            raise RuntimeError("Rate limit exceeded")

    class ErrorClient:
        models = ErrorModels()

    client = GeminiIntelligenceClient(mock_client=ErrorClient())
    with pytest.raises(RuntimeError, match="Rate limit exceeded"):
        client.generate_structured("prompt", DummySchema)


def test_missing_api_key_raises_error(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(EnvironmentError, match="GEMINI_API_KEY not found"):
        GeminiIntelligenceClient()


def test_validate_model_success():
    mock_sdk = MockGenaiClient("pong")
    client = GeminiIntelligenceClient(mock_client=mock_sdk)
    assert client.validate_model() is True


def test_validate_model_failure():
    class FailingModels:
        def generate_content(self, *args, **kwargs):
            raise ConnectionError("Endpoint unreachable")

    class FailingClient:
        models = FailingModels()

    client = GeminiIntelligenceClient(mock_client=FailingClient())
    assert client.validate_model() is False


def test_clean_json_text():
    assert clean_json_text('{"verdict": "START"}') == '{"verdict": "START"}'
    assert (
        clean_json_text('```json\n{"verdict": "START"}\n```') == '{"verdict": "START"}'
    )
    assert clean_json_text('```\n{"verdict": "START"}\n```') == '{"verdict": "START"}'
    assert clean_json_text('  {"verdict": "START"}  \n') == '{"verdict": "START"}'


def test_negotiate_active_model_fallback_when_target_unavailable():
    class SelectiveModels:
        def generate_content(self, model, contents, config=None):
            if "gemini-3" in model or "gemini-4" in model:
                raise ConnectionError("404 Model Not Found in us-central1")
            return MockModelResponse("ok")

    class SelectiveClient:
        models = SelectiveModels()

    selected, diag = negotiate_active_model(force=True, mock_client=SelectiveClient())
    assert selected == "gemini-2.5-pro"
    assert diag["auto_upgrade_active"] is False
    assert diag["candidates"]["gemini-4-argon"]["available"] is False
    assert diag["candidates"]["gemini-3.1-pro-preview"]["available"] is False
    assert "404" in diag["candidates"]["gemini-3.1-pro-preview"]["status"]
    assert diag["candidates"]["gemini-2.5-pro"]["available"] is True


def test_negotiate_active_model_upgrades_when_target_available():
    class AllAvailableModels:
        def generate_content(self, model, contents, config=None):
            return MockModelResponse("ok")

    class AllAvailableClient:
        models = AllAvailableModels()

    selected, diag = negotiate_active_model(force=True, mock_client=AllAvailableClient())
    assert selected == "gemini-4-argon"
    assert diag["auto_upgrade_active"] is True
    assert diag["candidates"]["gemini-4-argon"]["available"] is True
    assert diag["candidates"]["gemini-4-hydrogen"]["available"] is True
    assert diag["candidates"]["gemini-4-neon"]["available"] is True
    assert diag["candidates"]["gemini-3.1-pro-preview"]["available"] is True
    assert diag["candidates"]["gemini-3.8-flash"]["available"] is True
    assert diag["candidates"]["gemini-2.5-pro"]["available"] is True


def test_negotiate_active_model_selects_neon_then_hydrogen_then_preview_when_argon_is_404():
    """Verify fallback priority: gemini-4-argon -> gemini-4-neon -> gemini-4-hydrogen -> gemini-3.1-pro-preview."""
    class NeonFallbackModels:
        def generate_content(self, model, contents, config=None):
            if model == "gemini-4-argon":
                raise ConnectionError("404 Publisher model not found")
            return MockModelResponse("ok")

    class NeonFallbackClient:
        models = NeonFallbackModels()

    selected, diag = negotiate_active_model(force=True, mock_client=NeonFallbackClient())
    assert selected == "gemini-4-neon"
    assert diag["auto_upgrade_active"] is True
    assert diag["candidates"]["gemini-4-argon"]["available"] is False
    assert diag["candidates"]["gemini-4-neon"]["available"] is True

    class HydrogenFallbackModels:
        def generate_content(self, model, contents, config=None):
            if model in ("gemini-4-argon", "gemini-4-neon"):
                raise ConnectionError("404 Publisher model not found")
            return MockModelResponse("ok")

    class HydrogenFallbackClient:
        models = HydrogenFallbackModels()

    selected, diag = negotiate_active_model(force=True, mock_client=HydrogenFallbackClient())
    assert selected == "gemini-4-hydrogen"
    assert diag["auto_upgrade_active"] is True
    assert diag["candidates"]["gemini-4-argon"]["available"] is False
    assert diag["candidates"]["gemini-4-neon"]["available"] is False
    assert diag["candidates"]["gemini-4-hydrogen"]["available"] is True

    class PreviewFallbackModels:
        def generate_content(self, model, contents, config=None):
            if model in ("gemini-4-argon", "gemini-4-hydrogen", "gemini-4-neon"):
                raise ConnectionError("404 Publisher model not found")
            return MockModelResponse("ok")

    class PreviewFallbackClient:
        models = PreviewFallbackModels()

    selected, diag = negotiate_active_model(force=True, mock_client=PreviewFallbackClient())
    assert selected == "gemini-3.1-pro-preview"
    assert diag["auto_upgrade_active"] is True
    assert diag["candidates"]["gemini-4-argon"]["available"] is False
    assert diag["candidates"]["gemini-4-neon"]["available"] is False
    assert diag["candidates"]["gemini-4-hydrogen"]["available"] is False
    assert diag["candidates"]["gemini-3.1-pro-preview"]["available"] is True



def test_in_flight_failover_structured():
    calls = []

    class FailoverModels:
        def generate_content(self, model, contents, config=None):
            calls.append(model)
            if model == "gemini-3.1-pro-preview":
                raise RuntimeError("503 Service Unavailable")
            return MockModelResponse('{"verdict": "FAILOVER_OK", "score": 88.0}')

    class FailoverClient:
        models = FailoverModels()

    client = GeminiIntelligenceClient(model="gemini-3.1-pro-preview", mock_client=FailoverClient())
    res = client.generate_structured("test prompt", DummySchema)
    assert res.verdict == "FAILOVER_OK"
    assert res.score == 88.0
    assert calls == ["gemini-3.1-pro-preview", "gemini-2.5-pro"]
    assert client.model == "gemini-2.5-pro"


def test_in_flight_failover_text():
    calls = []

    class FailoverModels:
        def generate_content(self, model, contents, config=None):
            calls.append(model)
            if model == "gemini-3.1-pro-preview":
                raise RuntimeError("Model not found or permission denied")
            return MockModelResponse("Failover text response")

    class FailoverClient:
        models = FailoverModels()

    client = GeminiIntelligenceClient(model="gemini-3.1-pro-preview", mock_client=FailoverClient())
    res = client.generate_text("test prompt")
    assert res == "Failover text response"
    assert calls == ["gemini-3.1-pro-preview", "gemini-2.5-pro"]
    assert client.model == "gemini-2.5-pro"


def test_429_retry_structured_succeeds_on_second_attempt(monkeypatch):
    """Test that generate_structured retries on 429 and succeeds when the API recovers."""
    import src.intelligence.gemini_client as gc

    # Speed up test by reducing backoff
    monkeypatch.setattr(gc, "INITIAL_BACKOFF_SECONDS", 0.01)
    monkeypatch.setattr(gc, "BACKOFF_MULTIPLIER", 1.0)

    call_count = [0]

    class RetryModels:
        def generate_content(self, model, contents, config=None):
            call_count[0] += 1
            if call_count[0] == 1:
                raise RuntimeError("429 RESOURCE_EXHAUSTED. Please try again later.")
            return MockModelResponse('{"verdict": "RETRY_OK", "score": 42.0}')

    class RetryClient:
        models = RetryModels()

    client = GeminiIntelligenceClient(model="gemini-2.5-pro", mock_client=RetryClient())
    res = client.generate_structured("test prompt", DummySchema)
    assert res.verdict == "RETRY_OK"
    assert call_count[0] == 2  # First attempt failed, second succeeded


def test_429_retry_text_succeeds_on_third_attempt(monkeypatch):
    """Test that generate_text retries on 429 multiple times and succeeds."""
    import src.intelligence.gemini_client as gc

    monkeypatch.setattr(gc, "INITIAL_BACKOFF_SECONDS", 0.01)
    monkeypatch.setattr(gc, "BACKOFF_MULTIPLIER", 1.0)

    call_count = [0]

    class RetryModels:
        def generate_content(self, model, contents, config=None):
            call_count[0] += 1
            if call_count[0] <= 2:
                raise RuntimeError("Resource exhausted. Please try again later.")
            return MockModelResponse("Success after retries")

    class RetryClient:
        models = RetryModels()

    client = GeminiIntelligenceClient(model="gemini-2.5-pro", mock_client=RetryClient())
    res = client.generate_text("test prompt")
    assert res == "Success after retries"
    assert call_count[0] == 3


def test_429_exhausted_retries_falls_to_backup_model(monkeypatch):
    """Test that after exhausting 429 retries on primary, it fails over to backup model."""
    import src.intelligence.gemini_client as gc

    monkeypatch.setattr(gc, "INITIAL_BACKOFF_SECONDS", 0.01)
    monkeypatch.setattr(gc, "BACKOFF_MULTIPLIER", 1.0)
    monkeypatch.setattr(gc, "MAX_RETRIES_429", 2)

    calls = []

    class RetryModels:
        def generate_content(self, model, contents, config=None):
            calls.append(model)
            if model == "gemini-3.1-pro-preview":
                raise RuntimeError("429 RESOURCE_EXHAUSTED")
            return MockModelResponse('{"verdict": "BACKUP_OK", "score": 99.0}')

    class RetryClient:
        models = RetryModels()

    client = GeminiIntelligenceClient(model="gemini-3.1-pro-preview", mock_client=RetryClient())
    res = client.generate_structured("test prompt", DummySchema)
    assert res.verdict == "BACKUP_OK"
    # Should have retried 3 times on primary (initial + 2 retries), then succeeded on backup
    primary_calls = [c for c in calls if c == "gemini-3.1-pro-preview"]
    assert len(primary_calls) == 3
    assert calls[-1] == "gemini-2.5-pro"
    assert client.model == "gemini-2.5-pro"


def test_is_rate_limit_error_detection():
    """Test the _is_rate_limit_error static helper correctly identifies 429 errors."""
    assert GeminiIntelligenceClient._is_rate_limit_error(RuntimeError("429 RESOURCE_EXHAUSTED"))
    assert GeminiIntelligenceClient._is_rate_limit_error(RuntimeError("Resource exhausted. Please try again."))
    assert GeminiIntelligenceClient._is_rate_limit_error(RuntimeError("Error code 429: rate limit"))
    assert not GeminiIntelligenceClient._is_rate_limit_error(RuntimeError("404 Model not found"))
    assert not GeminiIntelligenceClient._is_rate_limit_error(RuntimeError("500 Internal Server Error"))


def test_resolve_thinking_config_unconstrained_default(monkeypatch):
    """Test that resolve_thinking_config defaults to unconstrained thinking (None) for Gemini 3."""
    from src.intelligence.gemini_client import resolve_thinking_config
    monkeypatch.delenv("GEMINI_THINKING_BUDGET", raising=False)
    assert resolve_thinking_config("gemini-3.1-pro-preview") is None
    assert resolve_thinking_config("gemini-2.5-pro") is None


def test_resolve_thinking_config_env_override(monkeypatch):
    """Test thinking config: GEMINI_THINKING_BUDGET for Gemini 3, MEDIUM default for Neon/Carbon, None for Argon/Hydrogen unless GEMINI_THINKING_LEVEL is set."""
    from google.genai import types

    from src.intelligence.gemini_client import resolve_thinking_config

    monkeypatch.delenv("GEMINI_THINKING_LEVEL", raising=False)
    monkeypatch.setenv("GEMINI_THINKING_BUDGET", "4096")
    cfg = resolve_thinking_config("gemini-3.1-pro-preview")
    assert cfg is not None
    assert cfg.thinking_budget == 4096
    assert resolve_thinking_config("gemini-4-argon") is None
    assert resolve_thinking_config("gemini-4-hydrogen") is None
    neon_cfg = resolve_thinking_config("gemini-4-neon")
    assert neon_cfg is not None
    assert neon_cfg.thinking_level == types.ThinkingLevel.MEDIUM

    monkeypatch.setenv("GEMINI_THINKING_LEVEL", "LOW")
    argon_override = resolve_thinking_config("gemini-4-argon")
    assert argon_override is not None
    assert argon_override.thinking_level == types.ThinkingLevel.LOW


def test_in_flight_failover_argon_to_neon():
    """Verify in-flight failover from gemini-4-argon routes to gemini-4-neon first."""
    calls = []

    class ArgonFailoverModels:
        def generate_content(self, model, contents, config=None):
            calls.append(model)
            if model == "gemini-4-argon":
                raise RuntimeError("503 Service Unavailable")
            return MockModelResponse('{"verdict": "NEON_OK", "score": 91.5}')

    class ArgonFailoverClient:
        models = ArgonFailoverModels()

    client = GeminiIntelligenceClient(model="gemini-4-argon", mock_client=ArgonFailoverClient())
    res = client.generate_structured("test prompt", DummySchema)
    assert res.verdict == "NEON_OK"
    assert res.score == 91.5
    assert calls == ["gemini-4-argon", "gemini-4-neon"]
    assert client.model == "gemini-4-neon"


def test_build_models_to_try_full_chain_for_argon():
    """Verify the complete in-flight failover ladder for the primary model (gemini-4-argon)."""
    client = GeminiIntelligenceClient(model="gemini-4-argon", mock_client=object())
    assert client._build_models_to_try() == [
        "gemini-4-argon",
        "gemini-4-neon",
        "gemini-4-hydrogen",
        "gemini-3.1-pro-preview",
        "gemini-3.8-flash",
        "gemini-2.5-pro",
    ]


def test_in_flight_failover_neon_to_hydrogen():
    """Verify in-flight failover from gemini-4-neon routes to gemini-4-hydrogen next."""
    calls = []

    class NeonFailoverModels:
        def generate_content(self, model, contents, config=None):
            calls.append(model)
            if model == "gemini-4-neon":
                raise RuntimeError("503 Service Unavailable")
            return MockModelResponse('{"verdict": "HYDROGEN_OK", "score": 88.0}')

    class NeonFailoverClient:
        models = NeonFailoverModels()

    client = GeminiIntelligenceClient(model="gemini-4-neon", mock_client=NeonFailoverClient())
    res = client.generate_structured("test prompt", DummySchema)
    assert res.verdict == "HYDROGEN_OK"
    assert res.score == 88.0
    assert calls == ["gemini-4-neon", "gemini-4-hydrogen"]
    assert client.model == "gemini-4-hydrogen"


def test_resolve_timeout_ms_default_and_env_override(monkeypatch):
    """Test resolve_timeout_ms defaults to 180_000ms and honors GEMINI_TIMEOUT_MS override."""
    from src.intelligence.gemini_client import DEFAULT_REQUEST_TIMEOUT_MS, resolve_timeout_ms

    monkeypatch.delenv("GEMINI_TIMEOUT_MS", raising=False)
    assert DEFAULT_REQUEST_TIMEOUT_MS == 180_000
    assert resolve_timeout_ms() == 180_000

    monkeypatch.setenv("GEMINI_TIMEOUT_MS", "90000")
    assert resolve_timeout_ms() == 90_000


def test_validate_model_uses_low_thinking_for_gemini_4():
    """Verify validate_model sets temperature=1.0 and LOW thinking_level on Gemini 4 probes."""
    from google.genai import types

    mock_sdk = MockGenaiClient("pong")
    client_g4 = GeminiIntelligenceClient(model="gemini-4-hydrogen", mock_client=mock_sdk)
    assert client_g4.validate_model() is True
    assert mock_sdk.models.last_config.temperature == 1.0
    assert mock_sdk.models.last_config.thinking_config is not None
    assert mock_sdk.models.last_config.thinking_config.thinking_level == types.ThinkingLevel.LOW

    client_25 = GeminiIntelligenceClient(model="gemini-2.5-pro", mock_client=mock_sdk)
    assert client_25.validate_model() is True
    assert mock_sdk.models.last_config.temperature == 0.1
    assert mock_sdk.models.last_config.thinking_config is None


