"""Configuración y resolución de variables de entorno para portafolio CLI."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import dotenv_values

CONFIG_DIR = Path.home() / ".config" / "portafolio"
USER_CONFIG_FILE = CONFIG_DIR / "config.env"
REPO_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


def _read_env_sources() -> dict[str, str]:
    """Lee variables combinando repo/.env < config global < cwd/.env < os.environ."""
    merged: dict[str, str] = {}
    for candidate in (REPO_ENV_FILE, USER_CONFIG_FILE, Path.cwd() / ".env"):
        if candidate.is_file():
            values = dotenv_values(candidate)
            for key, val in values.items():
                if val is not None:
                    merged[key] = val

    for key in ("MONGODB_URI", "MONGODB_DB", "PORTAFOLIO_EDITOR", "VISUAL", "EDITOR"):
        if key in os.environ and os.environ[key]:
            merged[key] = os.environ[key]

    return merged


def get_setting(key: str, default: str | None = None) -> str | None:
    """Obtiene una variable de configuración respetando precedencia."""
    return _read_env_sources().get(key, default)


def get_mongo_uri() -> str:
    uri = get_setting("MONGODB_URI")
    if not uri:
        raise RuntimeError(
            "No se encontró MONGODB_URI. Configúrala con `portafolio config` o en ~/.config/portafolio/config.env."
        )
    return uri


def get_mongo_db() -> str:
    return get_setting("MONGODB_DB", "mi_portafolio") or "mi_portafolio"


def get_configured_editor() -> str | None:
    return (
        get_setting("PORTAFOLIO_EDITOR")
        or get_setting("VISUAL")
        or get_setting("EDITOR")
    )


def save_user_settings(updates: dict[str, str]) -> Path:
    """Guarda preferencias del usuario en ~/.config/portafolio/config.env con permisos 0600."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    existing: dict[str, str] = {}
    if USER_CONFIG_FILE.is_file():
        for k, v in dotenv_values(USER_CONFIG_FILE).items():
            if v is not None:
                existing[k] = v

    existing.update({k: v for k, v in updates.items() if v is not None})

    lines = []
    for k, v in existing.items():
        escaped = v.replace("\\", "\\\\").replace('"', '\\"')
        lines.append(f'{k}="{escaped}"')

    USER_CONFIG_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.chmod(USER_CONFIG_FILE, 0o600)
    return USER_CONFIG_FILE
