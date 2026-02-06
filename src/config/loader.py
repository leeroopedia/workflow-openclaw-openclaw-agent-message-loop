"""
Configuration loader for the OpenClaw gateway.

Reads the gateway configuration from JSON or YAML files and provides
sensible defaults for all sections relevant to the agent message loop.

Mirrors: src/config/ in the OpenClaw source.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from src.common.logging import get_logger

logger = get_logger("config.loader")

DEFAULT_CONFIG_PATH = os.path.expanduser("~/.openclaw/openclaw.json")


def load_config(path: str = DEFAULT_CONFIG_PATH) -> dict[str, Any]:
    """Load gateway configuration from a JSON file.

    Falls back to defaults if the file does not exist.

    Args:
        path: Path to the configuration JSON file.

    Returns:
        A configuration dict with all sections populated (using defaults
        where not specified).
    """
    config: dict[str, Any] = {}

    config_path = Path(path)
    if config_path.exists() and config_path.is_file():
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                config = json.load(f)
            logger.info("Loaded config from %s", path)
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Failed to load config from %s: %s (using defaults)", path, exc)
    else:
        logger.info("Config file not found at %s, using defaults", path)

    return _apply_defaults(config)


def _apply_defaults(config: dict[str, Any]) -> dict[str, Any]:
    """Apply default values for missing configuration sections."""
    config.setdefault("agents", {})
    config["agents"].setdefault("defaults", {})
    config["agents"]["defaults"].setdefault("model", {
        "provider": "anthropic",
        "id": "claude-sonnet-4-20250514",
    })
    config["agents"].setdefault("list", [])
    config["agents"].setdefault("defaultId", "main")

    config.setdefault("bindings", [])

    config.setdefault("session", {})
    config["session"].setdefault("dmScope", "main")
    config["session"].setdefault("maxHistoryTurns", 100)

    config.setdefault("channels", {})

    config.setdefault("sandbox", {})
    config["sandbox"].setdefault("mode", "off")

    return config
