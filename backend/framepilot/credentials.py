"""OpenAI API key lookup. The key is never returned to the browser."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import keyring
from dotenv import dotenv_values
from keyring.errors import KeyringError

SERVICE = "Framepilot"
USERNAME = "openai_api_key"
WINDOWS_BACKEND_MARKERS = ("WinVault", "Windows", "win32")


@dataclass(frozen=True)
class KeyStatus:
    configured: bool
    source: str | None
    environment_still_applies: bool = False


class CredentialError(RuntimeError):
    pass


def _backend_name() -> str:
    backend = keyring.get_keyring()
    return f"{backend.__class__.__module__}.{backend.__class__.__name__}"


def _require_windows_vault() -> None:
    name = _backend_name()
    if not any(marker.lower() in name.lower() for marker in WINDOWS_BACKEND_MARKERS):
        raise CredentialError(
            "Windows Credential Manager is unavailable. Framepilot will not fall back to plaintext storage."
        )


def _env_file_value() -> str | None:
    env_path = Path.cwd() / ".env"
    if not env_path.is_file():
        # Also check the repository root if the process cwd is elsewhere.
        repo = Path(__file__).resolve().parents[2] / ".env"
        env_path = repo if repo.is_file() else env_path
    if not env_path.is_file():
        return None
    values = dotenv_values(env_path)
    value = values.get("OPENAI_API_KEY")
    if value and str(value).strip():
        return str(value).strip()
    return None


def saved_key() -> str | None:
    try:
        _require_windows_vault()
        value = keyring.get_password(SERVICE, USERNAME)
    except CredentialError:
        raise
    except KeyringError as exc:
        raise CredentialError("Could not read the saved credential.") from exc
    if value and value.strip():
        return value.strip()
    return None


def process_env_key() -> str | None:
    value = os.environ.get("OPENAI_API_KEY")
    if value and value.strip():
        return value.strip()
    return None


def resolve_key() -> tuple[str | None, str | None]:
    try:
        saved = saved_key()
    except CredentialError:
        saved = None
    if saved:
        return saved, "credential_manager"
    env = process_env_key()
    if env:
        return env, "environment"
    file_value = _env_file_value()
    if file_value:
        return file_value, "env_file"
    return None, None


def status() -> KeyStatus:
    _key, source = resolve_key()
    env_applies = bool(process_env_key() or _env_file_value())
    return KeyStatus(configured=source is not None, source=source, environment_still_applies=env_applies)


def store_key(value: str) -> KeyStatus:
    cleaned = value.strip()
    if not cleaned:
        raise CredentialError("The API key is empty.")
    _require_windows_vault()
    try:
        keyring.set_password(SERVICE, USERNAME, cleaned)
    except KeyringError as exc:
        raise CredentialError("Could not save the API key to Windows Credential Manager.") from exc
    return status()


def remove_key() -> KeyStatus:
    _require_windows_vault()
    try:
        existing = keyring.get_password(SERVICE, USERNAME)
        if existing is not None:
            keyring.delete_password(SERVICE, USERNAME)
    except KeyringError as exc:
        raise CredentialError("Could not remove the saved API key.") from exc
    result = status()
    return KeyStatus(
        configured=result.configured,
        source=result.source,
        environment_still_applies=bool(process_env_key() or _env_file_value()),
    )
