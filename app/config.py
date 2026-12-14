"""Configuración leída del entorno."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    app_token: str
    owner_name: str
    db_path: str
    model: str
    draft_mode: str = "auto"  # auto | sin_api
    # Solo en este computador: sin API de Claude y sin clave para quien entra desde el mismo equipo.
    local_only: bool = False


def get_settings() -> Settings:
    return Settings(
        app_token=os.environ.get("APP_TOKEN", ""),
        owner_name=os.environ.get("OWNER_NAME", ""),
        db_path=os.environ.get("DB_PATH", "data/r-placement.db"),
        model=os.environ.get("CLAUDE_MODEL", "claude-opus-5-5"),
        draft_mode=os.environ.get("DRAFT_MODE", "auto"),
        local_only=os.environ.get("LOCAL_ONLY", "").strip().lower() in ("1", "true", "si", "sí", "yes"),
    )
