"""
Gemini client wrapper using google-genai SDK.
Defaults to Gemini Pro (gemini-2.5-pro) for high-grade analytical reasoning,
with native Pydantic structured output support and zero-cost test mockability.
"""

import logging
import os
import time
from typing import Any, Optional, Type, TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel

from src.config import get_gemini_api_key, get_gemini_model
from src.intelligence.prompts import SYSTEM_PROMPT

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

# Retry configuration for 429 RESOURCE_EXHAUSTED rate-limiting
# Fast failover: 2 retries with 1.0s backoff so rate-limited models fail over rapidly to stable backup
MAX_RETRIES_429 = 2
INITIAL_BACKOFF_SECONDS = 1.0
BACKOFF_MULTIPLIER = 1.5
DEFAULT_REQUEST_TIMEOUT_MS = 180_000  # 180s per-model timeout so stalled calls fail over inside Cloud Run's 600s limit
VALIDATION_TIMEOUT_MS = 60_000        # 60s timeout for lightweight /health/models probes

PREFERRED_MODELS: list[str] = [
    "gemini-4-argon",          # Primary frontier Gemini 4 deep-reasoning model (Vertex AI `global`)
    "gemini-4-neon",           # 1st failover: Carbon-derived frontier Gemini 4 model (Vertex AI `global`)
    "gemini-4-hydrogen",       # 2nd failover: High-speed Gemini 4 model (Vertex AI `global`)
    "gemini-3.1-pro-preview",  # 3rd failover: Pro reasoning backup (Vertex AI `global`)
    "gemini-3.8-flash",        # 4th failover: High-speed Gemini 3.8 GA backup (Vertex AI `global`)
    "gemini-2.5-pro",          # Legacy GA fallback
]

# Gemini 3.x preview models are only served from the Vertex AI `global` location
# (regional endpoints such as us-central1 return 404 NOT_FOUND for them).
DEFAULT_VERTEX_LOCATION = "global"

_NEGOTIATED_MODEL: Optional[str] = None
_MODEL_PROBE_CACHE: dict[str, Any] = {}


def resolve_temperature(model_id: str, requested: float) -> float:
    """Return the sampling temperature appropriate for a model.

    Google recommends keeping Gemini 3 and Gemini 4 models at the default temperature
    of 1.0; lower values can cause looping or degraded reasoning. Gemini 2.5 keeps the
    requested low temperature for deterministic analytical output.
    """
    if model_id.startswith(("gemini-3", "gemini-4")):
        return 1.0
    return requested


def resolve_timeout_ms() -> int:
    """Return per-request HTTP timeout in milliseconds for Gemini SDK calls."""
    raw = os.environ.get("GEMINI_TIMEOUT_MS")
    if raw:
        try:
            val = int(raw)
            if val > 0:
                return val
        except ValueError:
            pass
    return DEFAULT_REQUEST_TIMEOUT_MS


def resolve_thinking_config(model_id: str) -> Optional[types.ThinkingConfig]:
    """Return thinking configuration tailored for the model.

    Gemini 4 models do not support integer thinking_budget and raise 400 INVALID_ARGUMENT
    if thinking_budget is passed. Instead they use thinking_level when constrained:
    - GEMINI_THINKING_LEVEL env override applies if set to MINIMAL/LOW/MEDIUM/HIGH.
    - gemini-4-neon and gemini-4-carbon default to MEDIUM to prevent 504 DEADLINE_EXCEEDED
      on large league-wide prompts while preserving full reasoning quality.
    - gemini-4-argon and gemini-4-hydrogen manage thinking natively when None.
    For Gemini 3/2.5 models, if GEMINI_THINKING_BUDGET is explicitly set in the
    environment, that budget will be applied.
    """
    if model_id.startswith("gemini-4"):
        level_env = (os.environ.get("GEMINI_THINKING_LEVEL") or "").strip().upper()
        if level_env in ("MINIMAL", "LOW", "MEDIUM", "HIGH"):
            return types.ThinkingConfig(thinking_level=level_env)
        if model_id in ("gemini-4-neon", "gemini-4-carbon"):
            return types.ThinkingConfig(thinking_level="MEDIUM")
        return None
    budget_env = os.environ.get("GEMINI_THINKING_BUDGET")
    if budget_env:
        try:
            budget = int(budget_env)
            if budget > 0:
                return types.ThinkingConfig(thinking_budget=budget)
        except ValueError:
            pass
    return None


def clean_json_text(raw_text: str) -> str:
    """Clean markdown code block wrappers and whitespace from JSON response."""
    text = raw_text.strip()
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    return text.strip() or "{}"


def get_negotiated_model() -> Optional[str]:
    """Return the currently negotiated active model, if any."""
    return _NEGOTIATED_MODEL


def set_negotiated_model(model: Optional[str]) -> None:
    """Explicitly set the active negotiated model (useful for testing)."""
    global _NEGOTIATED_MODEL
    _NEGOTIATED_MODEL = model


def negotiate_active_model(
    force: bool = False,
    api_key: Optional[str] = None,
    mock_client: Optional[Any] = None,
    probe_all: bool = True,
) -> tuple[str, dict[str, Any]]:
    """Probe candidate models in preference order (gemini-4-argon -> gemini-2.5-pro).

    Args:
        force: Force re-probing even if a negotiated model is cached.
        api_key: Optional explicit API key.
        mock_client: Optional mock client for testing.
        probe_all: If True (default), probe all candidates for full `/health/models`
            diagnostics. If False (e.g., Cloud Run cold-start lifespan), stop
            immediately as soon as the highest-priority reachable model responds.

    Returns:
        (active_model, diagnostics_dict)
    """
    global _NEGOTIATED_MODEL, _MODEL_PROBE_CACHE
    if not force and _NEGOTIATED_MODEL is not None and _MODEL_PROBE_CACHE:
        if not probe_all or not _MODEL_PROBE_CACHE.get("fast_probe", False):
            return _NEGOTIATED_MODEL, _MODEL_PROBE_CACHE

    diagnostics: dict[str, Any] = {
        "preferred_target": PREFERRED_MODELS[0],
        "candidates": {},
        "fast_probe": not probe_all,
    }

    forced_model = os.environ.get("GEMINI_MODEL")
    candidate_list = list(PREFERRED_MODELS)
    if forced_model and forced_model not in ("auto", ""):
        candidate_list = [forced_model] + [m for m in PREFERRED_MODELS if m != forced_model]

    selected_model: Optional[str] = None

    for candidate in candidate_list:
        try:
            probe_client = GeminiIntelligenceClient(
                api_key=api_key, model=candidate, mock_client=mock_client
            )
            if probe_client.validate_model():
                diagnostics["candidates"][candidate] = {
                    "available": True,
                    "status": "200 OK",
                }
                if selected_model is None:
                    selected_model = candidate
                    if candidate == PREFERRED_MODELS[0]:
                        logger.info(
                            "🚀 Target model %s is available and selected as primary!", candidate
                        )
                    else:
                        logger.info(
                            "Selected model %s (target %s not yet available)",
                            candidate,
                            PREFERRED_MODELS[0],
                        )
                if not probe_all and selected_model is not None:
                    break
            else:
                diagnostics["candidates"][candidate] = {
                    "available": False,
                    "status": probe_client.last_validation_error or "validation_returned_empty",
                }
        except Exception as e:
            diagnostics["candidates"][candidate] = {
                "available": False,
                "status": str(e),
            }

    all_probes_failed = selected_model is None
    if selected_model is None:
        selected_model = PREFERRED_MODELS[-1]
        logger.warning(
            "No candidate model passed validation probe. Defaulting to %s.", selected_model
        )

    _NEGOTIATED_MODEL = selected_model
    diagnostics["active_model"] = selected_model
    diagnostics["auto_upgrade_active"] = selected_model != PREFERRED_MODELS[-1]
    # Do not lock a transient total-network-outage failure into the probe cache indefinitely
    _MODEL_PROBE_CACHE = {} if all_probes_failed else diagnostics

    return selected_model, diagnostics


class GeminiIntelligenceClient:
    """Client for generating fantasy football intelligence via Gemini Pro."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        mock_client: Optional[Any] = None,
    ) -> None:
        """Initialize the Gemini client.

        Args:
            api_key: Optional API key. If not provided, loaded from env via get_gemini_api_key().
            model: Optional model name. If not provided, loaded via get_gemini_model() (default: gemini-2.5-pro).
            mock_client: Optional mock client for testing without API keys.
        """
        if model is not None:
            self.model = model
        elif _NEGOTIATED_MODEL is not None:
            self.model = _NEGOTIATED_MODEL
        else:
            self.model = get_gemini_model()
        self._mock_client = mock_client

        if mock_client is not None:
            self._client = mock_client
        elif os.environ.get("USE_VERTEX_AI", "false").lower() == "true" or os.environ.get(
            "K_SERVICE"
        ):
            # On Cloud Run (K_SERVICE is set automatically), use Vertex AI with IAM credentials
            project = os.environ.get("GCP_PROJECT", "gen-lang-client-0581555372")
            location = os.environ.get("GEMINI_LOCATION", DEFAULT_VERTEX_LOCATION)
            logger.info(
                "Connecting to Gemini via Vertex AI in project %s (location: %s)", project, location
            )
            timeout_options = types.HttpOptions(timeout=resolve_timeout_ms())
            self._client = genai.Client(
                vertexai=True, project=project, location=location, http_options=timeout_options
            )
        else:
            resolved_key = api_key or get_gemini_api_key()
            timeout_options = types.HttpOptions(timeout=resolve_timeout_ms())
            self._client = genai.Client(api_key=resolved_key, http_options=timeout_options)
        self.last_validation_error: Optional[str] = None

    @staticmethod
    def _is_rate_limit_error(exc: Exception) -> bool:
        """Check if an exception is a 429 RESOURCE_EXHAUSTED rate-limit error."""
        err_str = str(exc).lower()
        return "429" in err_str or "resource_exhausted" in err_str or "resource exhausted" in err_str

    def _build_models_to_try(self) -> list[str]:
        """Build ordered list of models for in-flight failover."""
        models_to_try = [self.model]
        if self.model.startswith("gemini-4"):
            if self.model in PREFERRED_MODELS:
                idx = PREFERRED_MODELS.index(self.model)
                fallbacks: tuple[str, ...] = tuple(PREFERRED_MODELS[idx + 1 :])
            else:
                fallbacks = tuple(PREFERRED_MODELS)
        else:
            fallbacks = ("gemini-3.1-pro-preview", PREFERRED_MODELS[-1])
        for fallback in fallbacks:
            if fallback != self.model and fallback not in models_to_try:
                models_to_try.append(fallback)
        return models_to_try

    def generate_structured(
        self,
        prompt: str,
        response_schema: Type[T],
        system_instruction: str = SYSTEM_PROMPT,
        temperature: float = 0.2,
    ) -> T:
        """Generate structured output adhering to a Pydantic schema using Gemini Pro.

        Includes automatic exponential backoff retry for 429 RESOURCE_EXHAUSTED errors
        and in-flight failover to the backup model if the primary is unavailable.

        Args:
            prompt: Task-specific prompt and data payload.
            response_schema: The Pydantic model class to constrain the output.
            system_instruction: High-level analyst persona instructions.
            temperature: Sampling temperature (default 0.2 for deterministic analytical reasoning).

        Returns:
            An instance of response_schema populated with Gemini's structured response.
        """
        models_to_try = self._build_models_to_try()

        last_err: Optional[Exception] = None
        for idx, model_id in enumerate(models_to_try):
            config = types.GenerateContentConfig(
                system_instruction=system_instruction,
                response_mime_type="application/json",
                response_schema=response_schema,
                temperature=resolve_temperature(model_id, temperature),
                thinking_config=resolve_thinking_config(model_id),
            )
            backoff = INITIAL_BACKOFF_SECONDS
            for attempt in range(MAX_RETRIES_429 + 1):
                try:
                    response = self._client.models.generate_content(
                        model=model_id,
                        contents=prompt,
                        config=config,
                    )
                    raw_text = clean_json_text(response.text or "{}")
                    validated = response_schema.model_validate_json(raw_text)
                    if model_id != self.model:
                        logger.warning(
                            "In-flight failover succeeded using backup model %s (primary was %s)",
                            model_id,
                            self.model,
                        )
                        self.model = model_id
                    return validated
                except Exception as e:
                    last_err = e
                    if self._is_rate_limit_error(e) and attempt < MAX_RETRIES_429:
                        logger.warning(
                            "Rate-limited (429) on model %s, attempt %d/%d. Retrying in %.1fs...",
                            model_id,
                            attempt + 1,
                            MAX_RETRIES_429,
                            backoff,
                        )
                        time.sleep(backoff)
                        backoff *= BACKOFF_MULTIPLIER
                        continue
                    # Non-429 error or retries exhausted: try next model
                    if idx + 1 < len(models_to_try):
                        logger.warning(
                            "Primary model %s failed (%s). Attempting in-flight failover to %s...",
                            model_id,
                            e,
                            models_to_try[idx + 1],
                        )
                    else:
                        logger.error("Gemini API request failed (%s): %s", model_id, e)
                    break  # Move to next model

        if last_err:
            raise last_err
        raise RuntimeError("No models available to process request")

    def generate_text(
        self,
        prompt: str,
        system_instruction: str = SYSTEM_PROMPT,
        temperature: float = 0.3,
    ) -> str:
        """Generate unstructured text analysis.

        Includes automatic exponential backoff retry for 429 RESOURCE_EXHAUSTED errors.

        Args:
            prompt: The user prompt.
            system_instruction: System prompt.
            temperature: Sampling temperature.

        Returns:
            The raw text generated by the model.
        """
        models_to_try = self._build_models_to_try()

        last_err: Optional[Exception] = None
        for idx, model_id in enumerate(models_to_try):
            config = types.GenerateContentConfig(
                system_instruction=system_instruction,
                temperature=resolve_temperature(model_id, temperature),
                thinking_config=resolve_thinking_config(model_id),
            )
            backoff = INITIAL_BACKOFF_SECONDS
            for attempt in range(MAX_RETRIES_429 + 1):
                try:
                    response = self._client.models.generate_content(
                        model=model_id,
                        contents=prompt,
                        config=config,
                    )
                    if model_id != self.model:
                        logger.warning(
                            "In-flight failover succeeded using backup model %s for text (primary was %s)",
                            model_id,
                            self.model,
                        )
                        self.model = model_id
                    return response.text or ""
                except Exception as e:
                    last_err = e
                    if self._is_rate_limit_error(e) and attempt < MAX_RETRIES_429:
                        logger.warning(
                            "Rate-limited (429) on model %s for text, attempt %d/%d. Retrying in %.1fs...",
                            model_id,
                            attempt + 1,
                            MAX_RETRIES_429,
                            backoff,
                        )
                        time.sleep(backoff)
                        backoff *= BACKOFF_MULTIPLIER
                        continue
                    if idx + 1 < len(models_to_try):
                        logger.warning(
                            "Primary model %s failed (%s). Attempting in-flight failover to %s...",
                            model_id,
                            e,
                            models_to_try[idx + 1],
                        )
                    else:
                        logger.error("Gemini text generation failed (%s): %s", model_id, e)
                    break  # Move to next model

        if last_err:
            raise last_err
        return ""

    def validate_model(self) -> bool:
        """Probe the configured model with a minimal prompt to verify accessibility.

        Returns:
            True if the model is reachable and generates content, False otherwise.
        """
        try:
            probe_thinking = (
                types.ThinkingConfig(thinking_level="LOW")
                if self.model.startswith("gemini-4")
                else None
            )
            config = types.GenerateContentConfig(
                temperature=resolve_temperature(self.model, 0.1),
                max_output_tokens=500,
                thinking_config=probe_thinking,
                http_options=types.HttpOptions(timeout=VALIDATION_TIMEOUT_MS),
            )
            response = self._client.models.generate_content(
                model=self.model,
                contents="ping",
                config=config,
            )
            has_candidates = bool(getattr(response, "candidates", None))
            has_text = getattr(response, "text", None) is not None
            if response and (has_candidates or has_text):
                logger.info("Gemini model %s validated successfully", self.model)
                return True
            logger.warning("Gemini model %s returned empty response during validation", self.model)
            return False
        except Exception as e:
            self.last_validation_error = str(e)
            logger.error(f"Gemini model validation failed for {self.model}: {e}")
            return False
