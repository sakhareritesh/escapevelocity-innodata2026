"""Configuration management for EscapeVelocity CLI."""

from __future__ import annotations

import json
import os
from pathlib import Path

CONFIG_DIR = Path.home() / ".config" / "escapevelocity"
CONFIG_FILE = CONFIG_DIR / "config.json"


def _ensure_dir() -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)


def load_config() -> dict:
    if not CONFIG_FILE.exists():
        return {}
    try:
        return json.loads(CONFIG_FILE.read_text())
    except (json.JSONDecodeError, OSError):
        return {}


def save_config(config: dict) -> None:
    _ensure_dir()
    CONFIG_FILE.write_text(json.dumps(config, indent=2))


def get_dashboard_url() -> str | None:
    return load_config().get("dashboard_url")


def get_api_token() -> str | None:
    return load_config().get("api_token")


def set_credentials(dashboard_url: str, api_token: str) -> None:
    config = load_config()
    config["dashboard_url"] = dashboard_url.rstrip("/")
    config["api_token"] = api_token
    save_config(config)


def clear_credentials() -> None:
    config = load_config()
    config.pop("dashboard_url", None)
    config.pop("api_token", None)
    save_config(config)


def is_connected() -> bool:
    config = load_config()
    return bool(config.get("dashboard_url") and config.get("api_token"))
