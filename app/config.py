"""Configuración leída del entorno."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    app_token: str
    owner_name: str
    db_path: str
    model: str


def get_settings() -> Settings:
    return Settings(
        app_token=os.environ.get("APP_TOKEN", ""),
        owner_name=os.environ.get("OWNER_NAME", ""),
        db_path=os.environ.get("DB_PATH", "data/r-placement.db"),
        model=os.environ.get("CLAUDE_MODEL", "claude-opus-5-5"),
    )
