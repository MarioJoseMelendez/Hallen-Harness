"""Persistent user-defined model providers for the Hallen TUI."""

from __future__ import annotations

import base64
import ctypes
import json
import re
import sys
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from urllib.parse import urlparse

from f003mm.utilities.paths import CONFIG_ROOT

PROVIDER_DIR = CONFIG_ROOT
PROVIDER_FILE = PROVIDER_DIR / "providers.json"
SECRET_FILE = CONFIG_ROOT / "secrets.dpapi.json"
DEFAULT_PROVIDER_ID = "environment"

BUILTIN_PROVIDER_SPECS = {
    "nvidia": ("NVIDIA", "openai-chat", "nvidia/nemotron-3.5-super-vl-120b-a12b", "https://integrate.api.nvidia.com/v1"),
    "openai": ("OpenAI", "openai-chat", "gpt-4o-mini", "https://api.openai.com/v1"),
    "anthropic": ("Anthropic", "anthropic", "claude-3-5-sonnet-latest", ""),
    "groq": ("Groq", "openai-chat", "llama-3.3-70b-versatile", "https://api.groq.com/openai/v1"),
    "grok": ("Grok", "openai-chat", "grok-3-mini", "https://api.x.ai/v1"),
    "openrouter": ("OpenRouter", "openai-chat", "openai/gpt-4o-mini", "https://openrouter.ai/api/v1"),
    "google": ("Google", "google", "gemini-3.5-flash", ""),
}


def provider_options() -> list[tuple[str, str]]:
    """All provider choices shown by the TUI, with no environment pseudo-provider."""
    raw_options = [(spec[0], provider_id) for provider_id, spec in BUILTIN_PROVIDER_SPECS.items()]
    known_ids = {provider_id for _, provider_id in raw_options}
    raw_options.extend((provider.name, provider.id) for provider in load_providers() if provider.id not in known_ids)
    counts: dict[str, int] = {}
    options: list[tuple[str, str]] = []
    for name, provider_id in raw_options:
        key = name.casefold()
        counts[key] = counts.get(key, 0) + 1
        label = name if counts[key] == 1 else f"{name} ({counts[key]})"
        options.append((label, provider_id))
    return options


@dataclass(frozen=True)
class ProviderConfig:
    id: str
    name: str
    model: str
    base_url: str
    api_key: str = ""
    protocol: str = "openai-chat"


def _normalise_id(value: str) -> str:
    value = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    if not value:
        raise ValueError("provider name cannot be empty")
    return value


def _validate(provider: ProviderConfig, *, generate_id: bool = False) -> ProviderConfig:
    if provider.protocol not in {"openai-chat", "google", "anthropic"}:
        raise ValueError("unsupported provider type")
    if not provider.model.strip():
        raise ValueError("model cannot be empty")
    if provider.protocol == "openai-chat":
        parsed = urlparse(provider.base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("OpenAI-compatible providers require an http(s) base URL")
    provider_id = provider.id.strip()
    if not provider_id and generate_id:
        provider_id = f"custom-{uuid.uuid4().hex}"
    return ProviderConfig(
        id=_normalise_id(provider_id or provider.name),
        name=provider.name.strip() or provider.id,
        model=provider.model.strip(),
        base_url=provider.base_url.rstrip("/"),
        api_key=provider.api_key,
        protocol=provider.protocol,
    )


def _ensure_provider_file() -> None:
    """Create the local provider registry with built-in records when absent."""
    try:
        rows = json.loads(PROVIDER_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        rows = []
    if not isinstance(rows, list):
        rows = []
    known_ids = {
        str(row.get("id"))
        for row in rows
        if isinstance(row, dict) and row.get("id")
    }
    changed = False
    for provider_id, (name, protocol, model, base_url) in BUILTIN_PROVIDER_SPECS.items():
        if provider_id not in known_ids:
            rows.append(asdict(ProviderConfig(provider_id, name, model, base_url, "", protocol)))
            changed = True
    if changed or not PROVIDER_FILE.exists():
        PROVIDER_FILE.parent.mkdir(parents=True, exist_ok=True)
        PROVIDER_FILE.write_text(
            json.dumps(rows, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )


def load_providers() -> list[ProviderConfig]:
    _ensure_provider_file()
    try:
        rows = json.loads(PROVIDER_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(rows, list):
        return []
    providers: list[ProviderConfig] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        try:
            fields = {key: row[key] for key in ("id", "name", "model", "base_url", "protocol") if key in row}
            provider = _validate(ProviderConfig(**fields))
            providers.append(ProviderConfig(**{**asdict(provider), "api_key": _read_secret(provider.id)}))
        except (TypeError, ValueError):
            continue
    return providers


def save_provider(provider: ProviderConfig) -> ProviderConfig:
    # A user-created provider receives an opaque ID. Names and URLs are display
    # data and are intentionally allowed to repeat.
    provider = _validate(provider, generate_id=not bool(provider.id.strip()))
    providers = load_providers()
    stored = ProviderConfig(**{**asdict(provider), "api_key": ""})
    _write_secret(provider.id, provider.api_key)
    for index, item in enumerate(providers):
        if item.id == provider.id:
            # Editing a provider must not move it behind newer duplicates.
            providers[index] = stored
            break
    else:
        providers.append(stored)
    PROVIDER_DIR.mkdir(parents=True, exist_ok=True)
    PROVIDER_FILE.write_text(
        json.dumps([asdict(item) for item in providers], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return stored


def delete_provider(provider_id: str) -> bool:
    if provider_id in BUILTIN_PROVIDER_SPECS:
        return False
    providers = load_providers()
    remaining = [item for item in providers if item.id != provider_id]
    if len(remaining) == len(providers):
        return False
    PROVIDER_FILE.write_text(
        json.dumps([asdict(item) for item in remaining], indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    _delete_secret(provider_id)
    return True


def _keyring():
    try:
        import keyring
    except ImportError as exc:
        raise RuntimeError("keyring is required to store provider API keys") from exc
    return keyring


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_uint32), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]


def _dpapi(value: bytes, *, protect: bool) -> bytes:
    if sys.platform != "win32":
        raise RuntimeError("Windows DPAPI is not available on this platform")
    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    source = (ctypes.c_ubyte * len(value)).from_buffer_copy(value)
    input_blob = _DataBlob(len(value), source)
    output_blob = _DataBlob()
    operation = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    description = "Hallen API key" if protect else None
    if not operation(ctypes.byref(input_blob), description, None, None, None, 0, ctypes.byref(output_blob)):
        raise ctypes.WinError()
    try:
        return ctypes.string_at(output_blob.pbData, output_blob.cbData)
    finally:
        kernel32.LocalFree(output_blob.pbData)


def _fallback_secrets() -> dict[str, str]:
    try:
        rows = json.loads(SECRET_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return rows if isinstance(rows, dict) else {}


def _fallback_write(provider_id: str, value: str) -> None:
    encrypted = base64.b64encode(_dpapi(value.encode("utf-8"), protect=True)).decode("ascii")
    secrets = _fallback_secrets()
    secrets[provider_id] = encrypted
    SECRET_FILE.parent.mkdir(parents=True, exist_ok=True)
    SECRET_FILE.write_text(json.dumps(secrets, indent=2), encoding="utf-8")


def _fallback_read(provider_id: str) -> str:
    encoded = _fallback_secrets().get(provider_id)
    if not encoded:
        return ""
    try:
        return _dpapi(base64.b64decode(encoded), protect=False).decode("utf-8")
    except (ValueError, OSError, RuntimeError):
        return ""


def _fallback_delete(provider_id: str) -> None:
    secrets = _fallback_secrets()
    if provider_id not in secrets:
        return
    secrets.pop(provider_id, None)
    SECRET_FILE.parent.mkdir(parents=True, exist_ok=True)
    SECRET_FILE.write_text(json.dumps(secrets, indent=2), encoding="utf-8")


def _write_secret(provider_id: str, value: str) -> None:
    if value:
        try:
            _keyring().set_password("Hallen", provider_id, value)
        except Exception as exc:
            if sys.platform != "win32":
                raise RuntimeError(f"could not save API key in the OS credential store: {exc}") from exc
            _fallback_write(provider_id, value)


def save_provider_api_key(provider_id: str, value: str) -> None:
    """Store an optional key for a built-in or saved provider."""
    value = value.strip()
    if value:
        provider_ids = set(BUILTIN_PROVIDER_SPECS)
        provider_ids.update(provider.id for provider in load_providers())
        for other_id in provider_ids - {provider_id}:
            if _read_secret(other_id) == value:
                raise ValueError("this API key is already assigned to another provider")
        _write_secret(provider_id, value)
    else:
        _delete_secret(provider_id)


def _read_secret(provider_id: str) -> str:
    try:
        value = _keyring().get_password("Hallen", provider_id) or ""
        if value:
            return value
    except Exception:
        pass
    return _fallback_read(provider_id)


def _delete_secret(provider_id: str) -> None:
    try:
        _keyring().delete_password("Hallen", provider_id)
    except Exception:
        pass
    try:
        _fallback_delete(provider_id)
    except (OSError, RuntimeError):
        pass


def save_secure_value(name: str, value: str) -> None:
    """Store a non-provider secret in the same OS credential store."""
    credential_id = f"setting:{name}"
    if value.strip():
        _write_secret(credential_id, value.strip())
    else:
        _delete_secret(credential_id)


def read_secure_value(name: str) -> str:
    """Read a non-provider secret without exposing its storage backend."""
    return _read_secret(f"setting:{name}")


def provider_by_id(provider_id: str | None) -> ProviderConfig | None:
    if not provider_id or provider_id == DEFAULT_PROVIDER_ID:
        return None
    provider = next((item for item in load_providers() if item.id == provider_id), None)
    if provider is not None:
        return provider
    if provider_id in BUILTIN_PROVIDER_SPECS:
        name, protocol, model, base_url = BUILTIN_PROVIDER_SPECS[provider_id]
        return ProviderConfig(provider_id, name, model, base_url, _read_secret(provider_id), protocol)
    return None

