"""API-key storage in Windows Credential Manager (via ``keyring``).

Lookup order: environment variable (e.g. ``OPENAI_API_KEY``) then Credential
Manager entry ``Wingover/<profile>``. Keys are never written to config files
or logs.
"""

from __future__ import annotations

import contextlib
import logging
import os

from wingover.core.config import API_KEY_ENV, ProviderProfile

log = logging.getLogger(__name__)
SERVICE = "Wingover"


def get_api_key(profile: ProviderProfile) -> str | None:
    env = API_KEY_ENV.get(profile.kind)
    if env and os.environ.get(env):
        return os.environ[env]
    custom_env = f"WINGOVER_{profile.name.upper()}_API_KEY"
    if os.environ.get(custom_env):
        return os.environ[custom_env]
    try:
        import keyring

        return keyring.get_password(SERVICE, profile.name)
    except Exception as exc:  # keyring backend unavailable
        log.debug("keyring unavailable: %s", exc)
        return None


def set_api_key(profile_name: str, key: str) -> None:
    import keyring

    keyring.set_password(SERVICE, profile_name, key.strip())


def delete_api_key(profile_name: str) -> None:
    import keyring

    with contextlib.suppress(keyring.errors.PasswordDeleteError):
        keyring.delete_password(SERVICE, profile_name)


def has_api_key(profile: ProviderProfile) -> bool:
    return bool(get_api_key(profile))
