"""Bounded LLM adapters (Gemini, Claude). API responses are proposals, never tool authority."""

import json
import logging
import os
import time
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Any, Protocol

import anthropic
import httpx

from platform_backend.tools.contracts import tool_description

log = logging.getLogger("platform_backend.agents.provider")


class ProviderErrorKind(StrEnum):
    TIMEOUT = "TIMEOUT"
    RATE_LIMIT = "RATE_LIMIT"
    AUTHENTICATION = "AUTHENTICATION"
    INVALID_RESPONSE = "INVALID_RESPONSE"
    MALFORMED_TOOL_CALL = "MALFORMED_TOOL_CALL"
    UNAVAILABLE = "UNAVAILABLE"
    CONTEXT_LENGTH = "CONTEXT_LENGTH"
    REFUSAL = "REFUSAL"
    UNKNOWN = "UNKNOWN"


class ProviderFailure(Exception):
    def __init__(self, kind: ProviderErrorKind, *, retry_count: int = 0) -> None:
        super().__init__(kind.value)
        self.kind = kind
        self.retry_count = retry_count


SUPPORTED_PROVIDERS: dict[str, str] = {"gemini": "gemini-", "claude": "claude-"}
DEFAULT_MODELS: dict[str, str] = {"gemini": "gemini-3.8-flash", "claude": "claude-opus-5-5"}
EFFORT_LEVELS = frozenset({"low", "medium", "high", "xhigh", "max"})


@dataclass(frozen=True)
class DevModelConfig:
    provider: str = "gemini"
    model: str = "gemini-3.8-flash"
    temperature: float = 0.2
    top_p: float = 0.95
    max_output_tokens: int = 1024
    timeout_seconds: float = 20.0
    max_retries: int = 1
    effort: str = "medium"
    retry_delay_seconds: float = 0.0
    fallback_models: tuple[str, ...] = ()

    @classmethod
    def from_environment(cls) -> "DevModelConfig":
        provider = os.getenv("DEV_LLM_PROVIDER", "gemini")
        model = os.getenv("DEV_LLM_MODEL", DEFAULT_MODELS.get(provider, ""))
        prefix = SUPPORTED_PROVIDERS.get(provider, "")
        raw_fallbacks = os.getenv("DEV_LLM_FALLBACK_MODELS", "")
        fallbacks = tuple(
            item.strip()
            for item in raw_fallbacks.split(",")
            if item.strip()
            and item.strip() != model
            and (not prefix or item.strip().startswith(prefix))
        )
        return cls(
            provider=provider,
            model=model,
            temperature=float(os.getenv("DEV_LLM_TEMPERATURE", "0.2")),
            top_p=float(os.getenv("DEV_LLM_TOP_P", "0.95")),
            max_output_tokens=int(os.getenv("DEV_LLM_MAX_OUTPUT_TOKENS", "1024")),
            timeout_seconds=float(os.getenv("DEV_LLM_TIMEOUT_SECONDS", "20")),
            max_retries=int(os.getenv("DEV_LLM_MAX_RETRIES", "1")),
            effort=os.getenv("DEV_LLM_EFFORT", "medium"),
            retry_delay_seconds=float(os.getenv("DEV_LLM_RETRY_DELAY_SECONDS", "0")),
            fallback_models=fallbacks,
        )

    def __post_init__(self) -> None:
        if (
            self.provider not in SUPPORTED_PROVIDERS
            or not self.model.startswith(SUPPORTED_PROVIDERS[self.provider])
            or self.effort not in EFFORT_LEVELS
            or not 0 <= self.temperature <= 2
            or not 0 < self.top_p <= 1
            or not 1 <= self.max_output_tokens <= 8192
            or not 1 <= self.timeout_seconds <= 120
            or not 0 <= self.max_retries <= 3
            or not 0 <= self.retry_delay_seconds <= 10
        ):
            raise ValueError("Invalid DEVELOPMENT model configuration")


@dataclass(frozen=True)
class ModelUsage:
    input_tokens: int = 0
    output_tokens: int = 0
    cached_tokens: int = 0
    requests: int = 0
    # Tokens written to a provider prompt cache (billed at a premium); 0 where unsupported.
    cache_write_tokens: int = 0


@dataclass(frozen=True)
class ModelMetadata:
    provider: str
    model: str
    model_version: str | None
    request_id: str | None
    latency_ms: float
    usage: ModelUsage
    tool_calls: int
    finish_reason: str | None
    retry_count: int


@dataclass(frozen=True)
class ModelReply:
    proposal: dict[str, Any]
    metadata: ModelMetadata


class LLMProvider(Protocol):
    def invoke_structured(
        self, *, system_prompt: str, payload: dict[str, Any], schema: dict[str, Any]
    ) -> ModelReply: ...

    def invoke_with_tools(
        self,
        *,
        system_prompt: str,
        payload: dict[str, Any],
        tools: dict[str, dict[str, Any]],
        schema: dict[str, Any],
    ) -> ModelReply: ...

    def model_info(self) -> dict[str, Any]: ...

    def usage_info(self) -> ModelUsage: ...


def provider_from_environment(config: DevModelConfig | None = None) -> LLMProvider:
    """One adapter per configured provider; keys come only from the environment."""
    settings = config or DevModelConfig.from_environment()
    if settings.provider == "claude":
        return ClaudeProvider(settings)
    return GeminiProvider(settings)


class GeminiProvider:
    """Uses Google's generateContent REST API through pinned httpx, no auto tool execution."""

    def __init__(
        self,
        config: DevModelConfig,
        *,
        api_key: str | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self.config = config
        self._api_key = api_key if api_key is not None else os.getenv("GEMINI_API_KEY", "")
        self._client = client or httpx.Client(timeout=config.timeout_seconds)
        self._usage = ModelUsage()

    def model_info(self) -> dict[str, Any]:
        return {
            "provider": self.config.provider,
            "model": self.config.model,
            "temperature": self.config.temperature,
            "top_p": self.config.top_p,
            "max_output_tokens": self.config.max_output_tokens,
        }

    def usage_info(self) -> ModelUsage:
        return self._usage

    def invoke_structured(
        self, *, system_prompt: str, payload: dict[str, Any], schema: dict[str, Any]
    ) -> ModelReply:
        return self._invoke(system_prompt, payload, schema, {})

    def invoke_with_tools(
        self,
        *,
        system_prompt: str,
        payload: dict[str, Any],
        tools: dict[str, dict[str, Any]],
        schema: dict[str, Any],
    ) -> ModelReply:
        return self._invoke(system_prompt, payload, schema, tools)

    def _invoke(
        self,
        system_prompt: str,
        payload: dict[str, Any],
        schema: dict[str, Any],
        tools: dict[str, dict[str, Any]],
    ) -> ModelReply:
        if not self._api_key:
            raise ProviderFailure(ProviderErrorKind.AUTHENTICATION)
        body: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": json.dumps(payload, default=str)}]}],
            "generationConfig": {
                "temperature": self.config.temperature,
                "topP": self.config.top_p,
                "maxOutputTokens": self.config.max_output_tokens,
                "responseMimeType": "application/json",
                "responseJsonSchema": schema,
            },
        }
        if tools:
            body["tools"] = [
                {
                    "functionDeclarations": [
                        {
                            "name": name,
                            "description": tool_description(name),
                            "parametersJsonSchema": tool_schema,
                        }
                        for name, tool_schema in tools.items()
                    ]
                }
            ]
        started = time.monotonic()
        candidates = (self.config.model, *self.config.fallback_models)
        last_failure: ProviderFailure | None = None
        for idx, model_name in enumerate(candidates):
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model_name}:generateContent"
            )
            has_next_model = idx + 1 < len(candidates)
            for attempt in range(self.config.max_retries + 1):
                try:
                    response = self._client.post(
                        url,
                        headers={"x-goog-api-key": self._api_key},
                        json=body,
                        timeout=self.config.timeout_seconds,
                    )
                except httpx.TimeoutException as exc:
                    last_failure = ProviderFailure(ProviderErrorKind.TIMEOUT, retry_count=attempt)
                    if attempt < self.config.max_retries:
                        if self.config.retry_delay_seconds > 0:
                            time.sleep(self.config.retry_delay_seconds * (attempt + 1))
                        continue
                    if has_next_model:
                        log.warning(
                            "Gemini model %s timed out; trying fallback %s",
                            model_name,
                            candidates[idx + 1],
                        )
                        break
                    raise last_failure from exc
                except httpx.TransportError as exc:
                    last_failure = ProviderFailure(
                        ProviderErrorKind.UNAVAILABLE, retry_count=attempt
                    )
                    if attempt < self.config.max_retries:
                        if self.config.retry_delay_seconds > 0:
                            time.sleep(self.config.retry_delay_seconds * (attempt + 1))
                        continue
                    if has_next_model:
                        log.warning(
                            "Gemini model %s transport error; trying fallback %s",
                            model_name,
                            candidates[idx + 1],
                        )
                        break
                    raise last_failure from exc
                if response.status_code >= 400:
                    log.warning(
                        "Gemini API error (model=%s, attempt=%s): HTTP %s %s",
                        model_name,
                        attempt,
                        response.status_code,
                        response.text[:400],
                    )
                if response.status_code == 401 or response.status_code == 403:
                    raise ProviderFailure(ProviderErrorKind.AUTHENTICATION, retry_count=attempt)
                if response.status_code == 429:
                    last_failure = ProviderFailure(
                        ProviderErrorKind.RATE_LIMIT, retry_count=attempt
                    )
                    if attempt < self.config.max_retries:
                        if self.config.retry_delay_seconds > 0:
                            time.sleep(self.config.retry_delay_seconds * (attempt + 1))
                        continue
                    if has_next_model:
                        log.warning(
                            "Gemini model %s rate-limited; trying fallback %s",
                            model_name,
                            candidates[idx + 1],
                        )
                        break
                    raise last_failure
                if response.status_code in {500, 502, 503, 504}:
                    last_failure = ProviderFailure(
                        ProviderErrorKind.UNAVAILABLE, retry_count=attempt
                    )
                    if attempt < self.config.max_retries:
                        if self.config.retry_delay_seconds > 0:
                            time.sleep(self.config.retry_delay_seconds * (attempt + 1))
                        continue
                    if has_next_model:
                        log.warning(
                            "Gemini model %s unavailable (%s); trying fallback %s",
                            model_name,
                            response.status_code,
                            candidates[idx + 1],
                        )
                        break
                    raise last_failure
                if response.status_code == 400:
                    try:
                        message = str(response.json().get("error", {}).get("message", "")).lower()
                    except (ValueError, AttributeError):
                        message = ""
                    kind = (
                        ProviderErrorKind.CONTEXT_LENGTH
                        if "context" in message and ("limit" in message or "length" in message)
                        else ProviderErrorKind.INVALID_RESPONSE
                    )
                    raise ProviderFailure(kind, retry_count=attempt)
                if response.status_code >= 400:
                    raise ProviderFailure(ProviderErrorKind.UNKNOWN, retry_count=attempt)
                return self._parse(response, started, attempt)
        if last_failure is not None:
            raise last_failure
        raise AssertionError("bounded retry loop did not terminate")

    def _parse(self, response: httpx.Response, started: float, attempt: int) -> ModelReply:
        try:
            raw = response.json()
            candidates = raw["candidates"]
            if len(candidates) != 1:
                raise ValueError("Expected one candidate")
            candidate = candidates[0]
            finish = candidate.get("finishReason")
            if finish in {"SAFETY", "RECITATION", "PROHIBITED_CONTENT"}:
                raise ProviderFailure(ProviderErrorKind.REFUSAL, retry_count=attempt)
            parts = candidate["content"]["parts"]
            calls = [part["functionCall"] for part in parts if "functionCall" in part]
            if len(calls) > 1:
                raise ProviderFailure(ProviderErrorKind.MALFORMED_TOOL_CALL)
            if calls:
                call = calls[0]
                if not isinstance(call.get("name"), str) or not isinstance(call.get("args"), dict):
                    raise ProviderFailure(ProviderErrorKind.MALFORMED_TOOL_CALL)
                proposal: dict[str, Any] = {
                    "decision": "CALL_TOOL",
                    "confidence": "UNKNOWN",
                    "reason_code": "MODEL_TOOL_PROPOSAL",
                    "tool_name": call["name"],
                    "tool_arguments": call["args"],
                    "evidence_refs": [],
                }
            else:
                texts = [part["text"] for part in parts if "text" in part]
                if len(texts) != 1:
                    raise ValueError("Expected one structured text part")
                proposal = json.loads(texts[0])
                if not isinstance(proposal, dict):
                    raise ValueError("Decision must be an object")
            usage_raw = raw.get("usageMetadata", {})
            usage = ModelUsage(
                input_tokens=int(usage_raw.get("promptTokenCount", 0)),
                output_tokens=int(usage_raw.get("candidatesTokenCount", 0)),
                cached_tokens=int(usage_raw.get("cachedContentTokenCount", 0)),
                requests=1,
            )
            self._usage = ModelUsage(
                self._usage.input_tokens + usage.input_tokens,
                self._usage.output_tokens + usage.output_tokens,
                self._usage.cached_tokens + usage.cached_tokens,
                self._usage.requests + 1,
            )
            return ModelReply(
                proposal,
                ModelMetadata(
                    self.config.provider,
                    self.config.model,
                    raw.get("modelVersion"),
                    raw.get("responseId"),
                    (time.monotonic() - started) * 1000,
                    usage,
                    len(calls),
                    finish,
                    attempt,
                ),
            )
        except (KeyError, ValueError, TypeError, json.JSONDecodeError) as exc:
            raise ProviderFailure(ProviderErrorKind.INVALID_RESPONSE, retry_count=attempt) from exc


# Claude structured outputs reject open-ended objects, and tool proposals arrive as native
# tool_use blocks, so the transport schema carries only the non-tool decision fields.
CLAUDE_DECISION_SCHEMA_FIELDS = (
    "decision",
    "confidence",
    "reason_code",
    "response",
    "clarification",
    "target_agent",
    "evidence_refs",
)


def claude_decision_schema(schema: dict[str, Any]) -> dict[str, Any]:
    properties = {
        name: _nullable(definition)
        for name, definition in schema.get("properties", {}).items()
        if name in CLAUDE_DECISION_SCHEMA_FIELDS
    }
    required = [name for name in schema.get("required", []) if name in properties]
    optional = [name for name in properties if name not in required]
    return {
        "type": "object",
        "properties": properties,
        "required": required + optional,
        "additionalProperties": False,
    }


def claude_strict_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Non-decision schemas (e.g. the router's) go out as given, closed at the top level."""
    closed = dict(schema)
    closed.setdefault("additionalProperties", False)
    return closed


def _is_decision_schema(schema: dict[str, Any]) -> bool:
    return "decision" in schema.get("properties", {})


# Models that accept server-side refusal fallbacks (`fallbacks: "default"`).
CLAUDE_FALLBACK_PREFIXES = ("claude-opus-5", "claude-sonnet-5-5", "claude-fable-5")


def _nullable(definition: dict[str, Any]) -> dict[str, Any]:
    if "enum" in definition or definition.get("type") == "array":
        return {"anyOf": [definition, {"type": "null"}]}
    return definition


class ClaudeProvider:
    """Uses the official Anthropic SDK; one request per decision, no auto tool execution.

    Server-side refusal fallbacks are enabled (where the model has them) so a safety decline on
    the primary model is re-run on Anthropic's default fallback model inside the same request.
    """

    FALLBACK_BETA = "server-side-fallback-2026-07-01"

    @staticmethod
    def supports_fallbacks(model: str) -> bool:
        """Only CLAUDE_FALLBACK_PREFIXES models have a server-side refusal fallback. On others
        (Haiku) a declined request stays declined, so the parameter is left out and the refusal
        is handled like any other (ProviderErrorKind.REFUSAL)."""
        return model.startswith(CLAUDE_FALLBACK_PREFIXES)

    def __init__(
        self,
        config: DevModelConfig,
        *,
        api_key: str | None = None,
        client: anthropic.Anthropic | None = None,
    ) -> None:
        if config.provider != "claude":
            raise ValueError("ClaudeProvider requires a claude model configuration")
        self.config = config
        key = api_key if api_key is not None else os.getenv("ANTHROPIC_API_KEY", "")
        self._configured = bool(key) or client is not None
        self._client = client or anthropic.Anthropic(
            api_key=key or "unconfigured",
            timeout=config.timeout_seconds,
            max_retries=config.max_retries,
        )
        self._usage = ModelUsage()

    def model_info(self) -> dict[str, Any]:
        return {
            "provider": self.config.provider,
            "model": self.config.model,
            "effort": self.config.effort,
            "max_output_tokens": self.config.max_output_tokens,
        }

    def usage_info(self) -> ModelUsage:
        return self._usage

    def invoke_structured(
        self, *, system_prompt: str, payload: dict[str, Any], schema: dict[str, Any]
    ) -> ModelReply:
        return self._invoke(system_prompt, payload, schema, {})

    def invoke_with_tools(
        self,
        *,
        system_prompt: str,
        payload: dict[str, Any],
        tools: dict[str, dict[str, Any]],
        schema: dict[str, Any],
    ) -> ModelReply:
        return self._invoke(system_prompt, payload, schema, tools)

    def _invoke(
        self,
        system_prompt: str,
        payload: dict[str, Any],
        schema: dict[str, Any],
        tools: dict[str, dict[str, Any]],
    ) -> ModelReply:
        if not self._configured:
            raise ProviderFailure(ProviderErrorKind.AUTHENTICATION)
        started = time.monotonic()
        tool_params = [
            {
                "name": name,
                "description": tool_description(name),
                "input_schema": tool_schema,
            }
            for name, tool_schema in tools.items()
        ]
        transport_schema = (
            claude_decision_schema(schema)
            if tools or _is_decision_schema(schema)
            else claude_strict_schema(schema)
        )
        request: dict[str, Any] = {
            "model": self.config.model,
            "max_tokens": self.config.max_output_tokens,
            # The stable prefix (tools, then this system block) is cached; the per-call
            # payload follows the breakpoint, so only the context is billed at full price.
            "system": [
                {"type": "text", "text": system_prompt, "cache_control": {"type": "ephemeral"}}
            ],
            "messages": [{"role": "user", "content": json.dumps(payload, default=str)}],
            "tools": tool_params,
            "output_config": {
                "effort": self.config.effort,
                "format": {"type": "json_schema", "schema": transport_schema},
            },
        }
        if tool_params:
            # One tool per step: the runtime executes a single proposal at a time, and a
            # reply with two tool_use blocks used to fail the whole run (pilot T01, T04).
            request["tool_choice"] = {"type": "auto", "disable_parallel_tool_use": True}
        if self.supports_fallbacks(self.config.model):
            request["betas"] = [self.FALLBACK_BETA]
            request["fallbacks"] = "default"
        reply = self._send(request, started)
        if (
            tool_params
            and reply.proposal.get("decision") == "CALL_TOOL"
            and not (
                reply.proposal.get("tool_name")
                and isinstance(reply.proposal.get("tool_arguments"), dict)
            )
        ):
            # The model chose CALL_TOOL but wrote it in the JSON text instead of a tool_use
            # block (pilot: the main cause of INVALID_STRUCTURED_DECISION). Ask once more with
            # a tool call required, so the intended call arrives in the native form.
            forced = dict(request, tool_choice={"type": "any", "disable_parallel_tool_use": True})
            retry = self._send(forced, started)
            usage = reply.metadata.usage
            extra = retry.metadata.usage
            return ModelReply(
                retry.proposal,
                replace(
                    retry.metadata,
                    usage=ModelUsage(
                        usage.input_tokens + extra.input_tokens,
                        usage.output_tokens + extra.output_tokens,
                        usage.cached_tokens + extra.cached_tokens,
                        usage.requests + extra.requests,
                        usage.cache_write_tokens + extra.cache_write_tokens,
                    ),
                ),
            )
        return reply

    def _send(self, request: dict[str, Any], started: float) -> ModelReply:
        try:
            response = self._client.beta.messages.create(**request)
        except anthropic.APITimeoutError as exc:
            raise ProviderFailure(ProviderErrorKind.TIMEOUT) from exc
        except anthropic.RateLimitError as exc:
            raise ProviderFailure(ProviderErrorKind.RATE_LIMIT) from exc
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
            raise ProviderFailure(ProviderErrorKind.AUTHENTICATION) from exc
        except anthropic.BadRequestError as exc:
            message = str(exc.message).lower()
            kind = (
                ProviderErrorKind.CONTEXT_LENGTH
                if "prompt is too long" in message or "context" in message
                else ProviderErrorKind.INVALID_RESPONSE
            )
            raise ProviderFailure(kind) from exc
        except anthropic.APIStatusError as exc:
            kind = (
                ProviderErrorKind.UNAVAILABLE
                if exc.status_code >= 500
                else ProviderErrorKind.UNKNOWN
            )
            raise ProviderFailure(kind) from exc
        except anthropic.APIConnectionError as exc:
            raise ProviderFailure(ProviderErrorKind.UNAVAILABLE) from exc
        return self._parse(response, started)

    def _parse(self, response: Any, started: float) -> ModelReply:
        if response.stop_reason == "refusal":
            raise ProviderFailure(ProviderErrorKind.REFUSAL)
        if response.stop_reason == "max_tokens":
            raise ProviderFailure(ProviderErrorKind.INVALID_RESPONSE)
        try:
            calls = [block for block in response.content if block.type == "tool_use"]
            if len(calls) > 1:
                raise ProviderFailure(ProviderErrorKind.MALFORMED_TOOL_CALL)
            if calls:
                call = calls[0]
                if not isinstance(call.name, str) or not isinstance(call.input, dict):
                    raise ProviderFailure(ProviderErrorKind.MALFORMED_TOOL_CALL)
                proposal: dict[str, Any] = {
                    "decision": "CALL_TOOL",
                    "confidence": "UNKNOWN",
                    "reason_code": "MODEL_TOOL_PROPOSAL",
                    "tool_name": call.name,
                    "tool_arguments": call.input,
                    "evidence_refs": [],
                }
            else:
                texts = [block.text for block in response.content if block.type == "text"]
                if len(texts) != 1:
                    raise ValueError("Expected one structured text block")
                raw = json.loads(texts[0])
                if not isinstance(raw, dict):
                    raise ValueError("Decision must be an object")
                proposal = {key: value for key, value in raw.items() if value is not None}
            usage = ModelUsage(
                input_tokens=int(response.usage.input_tokens),
                output_tokens=int(response.usage.output_tokens),
                cached_tokens=int(response.usage.cache_read_input_tokens or 0),
                requests=1,
                cache_write_tokens=int(
                    getattr(response.usage, "cache_creation_input_tokens", 0) or 0
                ),
            )
            self._usage = ModelUsage(
                self._usage.input_tokens + usage.input_tokens,
                self._usage.output_tokens + usage.output_tokens,
                self._usage.cached_tokens + usage.cached_tokens,
                self._usage.requests + 1,
                self._usage.cache_write_tokens + usage.cache_write_tokens,
            )
            return ModelReply(
                proposal,
                ModelMetadata(
                    self.config.provider,
                    self.config.model,
                    str(response.model),
                    getattr(response, "_request_id", None),
                    (time.monotonic() - started) * 1000,
                    usage,
                    len(calls),
                    response.stop_reason,
                    0,
                ),
            )
        except (KeyError, ValueError, TypeError, AttributeError, json.JSONDecodeError) as exc:
            raise ProviderFailure(ProviderErrorKind.INVALID_RESPONSE) from exc
