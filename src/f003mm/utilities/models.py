"""Build Pydantic AI models with one SDK timeout policy."""

from __future__ import annotations

import os

import httpx2

from f003mm.utilities.settings import environment_enabled

SDK_TIMEOUT_SECONDS = 120
TASKS_TIMEOUT_SECONDS = 300
TASKS_TIMEOUT_SECONDS = 300
SPECIALIST_TIMEOUT_SECONDS = 600


def model_settings(model_name: str, thinking: str | None = None) -> dict:
    """Return only the provider flags a model needs."""
    settings = {}
    thinking = thinking or os.environ.get("HALLEN_THINKING")
    if model_name.startswith("openai-chat:nvidia/"):
        settings["extra_body"] = {"chat_template_kwargs": {"enable_thinking": thinking != "none"}}
        if thinking in {"low", "medium", "high"}:
            settings["extra_body"]["chat_template_kwargs"]["thinking_level"] = thinking
    if model_name.startswith("openai-chat:openai/gpt-oss-"):
        settings["thinking"] = thinking != "none"
        if thinking in {"low", "medium", "high"}:
            settings["reasoning_effort"] = thinking
    return settings


def model_from_name(name: str, *, base_url: str | None = None, api_key: str | None = None):
    """Return the Pydantic AI model with the SDK timeout applied."""
    provider, model_name = name.split(":", 1)
    http_client = httpx2.AsyncClient(timeout=SDK_TIMEOUT_SECONDS)
    if provider == "openai-chat":
        from openai import AsyncOpenAI
        from pydantic_ai.models.openai import OpenAIChatModel
        from pydantic_ai.providers.openai import OpenAIProvider

        client = AsyncOpenAI(
            # Let the agent be constructed so a session can open without a key.
            # The request will return the provider's auth error when the user sends.
            api_key=api_key or (os.environ.get("OPENAI_API_KEY") if environment_enabled() else None) or "missing-api-key",
            base_url=base_url or (os.environ.get("OPENAI_BASE_URL") if environment_enabled() else None),
            timeout=SDK_TIMEOUT_SECONDS,
            max_retries=0,
            http_client=http_client,
        )
        return OpenAIChatModel(model_name, provider=OpenAIProvider(openai_client=client))
    if provider == "openai-responses":
        from openai import AsyncOpenAI
        from pydantic_ai.models.openai import OpenAIResponsesModel
        from pydantic_ai.providers.openai import OpenAIProvider

        client = AsyncOpenAI(
            api_key=api_key or (os.environ.get("OPENAI_API_KEY") if environment_enabled() else None) or "missing-api-key",
            base_url=base_url or (os.environ.get("OPENAI_BASE_URL") if environment_enabled() else None),
            timeout=SDK_TIMEOUT_SECONDS,
            max_retries=0,
            http_client=http_client,
        )
        return OpenAIResponsesModel(model_name, provider=OpenAIProvider(openai_client=client))
    if provider == "anthropic":
        from anthropic import AsyncAnthropic
        from pydantic_ai.models.anthropic import AnthropicModel
        from pydantic_ai.providers.anthropic import AnthropicProvider

        client = AsyncAnthropic(
            api_key=api_key or (os.environ.get("ANTHROPIC_API_KEY") if environment_enabled() else None) or "missing-api-key",
            timeout=SDK_TIMEOUT_SECONDS,
            max_retries=0,
            http_client=http_client,
        )
        return AnthropicModel(model_name, provider=AnthropicProvider(anthropic_client=client))
    if provider == "google":
        from google.genai.types import HttpRetryOptions
        from pydantic_ai.models.google import GoogleModel
        from pydantic_ai.providers.google import GoogleProvider

        return GoogleModel(
            model_name,
            provider=GoogleProvider(
                api_key=api_key or (os.environ.get("GOOGLE_API_KEY") if environment_enabled() else None) or "missing-api-key",
                http_client=http_client,
                retry_options=HttpRetryOptions(attempts=1),
            ),
        )
    raise ValueError(f"timeout model factory does not support {provider!r}")


def model_from_environment(variable: str = "HALLEN_MODEL", name_override: str | None = None):
    """Return the configured Hallen model with the SDK timeout applied."""
    name = name_override or os.environ.get(variable, "") or os.environ.get("HALLEN_MODEL", "google:gemini-3.5-flash")
    api_key = os.environ.get(f"{variable}_API_KEY")
    if not api_key:
        fallback_variable = (
            "HALLEN_SPECIALIST_MODEL_API_KEY"
            if variable == "HALLEN_MODEL"
            else "HALLEN_MODEL_API_KEY"
        )
        api_key = os.environ.get(fallback_variable)
    base_url = os.environ.get(f"{variable}_BASE_URL")
    if not base_url:
        fallback_base_variable = (
            "HALLEN_SPECIALIST_MODEL_BASE_URL"
            if variable == "HALLEN_MODEL"
            else "HALLEN_MODEL_BASE_URL"
        )
        base_url = os.environ.get(fallback_base_variable)
    return model_from_name(
        name,
        base_url=base_url,
        api_key=api_key,
    )


def model_from_provider(provider, name_override: str | None = None):
    """Build an OpenAI-compatible model from a saved ProviderConfig."""
    api_key = (
        provider.api_key
        or (os.environ.get("HALLEN_MODEL_API_KEY") if environment_enabled() else None)
        or (os.environ.get("HALLEN_SPECIALIST_MODEL_API_KEY") if environment_enabled() else None)
        or None
    )
    base_url = (
        provider.base_url
        or (os.environ.get("HALLEN_MODEL_BASE_URL") if environment_enabled() else None)
        or (os.environ.get("HALLEN_SPECIALIST_MODEL_BASE_URL") if environment_enabled() else None)
        or None
    )
    return model_from_name(
        f"{provider.protocol}:{name_override or provider.model}",
        base_url=base_url,
        api_key=api_key,
    )
