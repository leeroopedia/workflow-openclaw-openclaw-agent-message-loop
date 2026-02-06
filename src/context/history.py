"""
Session history loader.

Manages loading, pruning, and persisting conversation history for agent
sessions. History is stored as JSONL files on disk, one per session.

Mirrors: src/session/ in the OpenClaw source.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from src.common.logging import get_logger
from src.common.types import SessionState

logger = get_logger("context.history")

# Default base directory for session storage
DEFAULT_SESSIONS_DIR = os.path.expanduser("~/.openclaw/agents")


def load_session_history(
    session_key: str,
    agent_id: str,
    config: dict[str, Any],
    sessions_dir: str = DEFAULT_SESSIONS_DIR,
) -> SessionState:
    """Load the session history from disk.

    If no history file exists, returns a new empty session.

    Args:
        session_key: Deterministic session key from routing.
        agent_id: The agent handling this session.
        config: Gateway configuration dict.
        sessions_dir: Base directory for session JSONL files.

    Returns:
        A ``SessionState`` with loaded history (or empty if new).
    """
    session_file = _session_file_path(sessions_dir, agent_id, session_key)

    if session_file.exists():
        history = _load_jsonl(session_file)
        logger.info(
            "Loaded session history: key=%s turns=%d", session_key, len(history)
        )
        return SessionState(
            session_key=session_key,
            agent_id=agent_id,
            history=history,
            is_new=False,
            turn_count=len(history),
        )

    logger.info("New session: key=%s", session_key)
    return SessionState(
        session_key=session_key,
        agent_id=agent_id,
        history=[],
        is_new=True,
        turn_count=0,
    )


def save_session_turn(
    session_key: str,
    agent_id: str,
    user_message: dict[str, Any],
    assistant_message: dict[str, Any],
    sessions_dir: str = DEFAULT_SESSIONS_DIR,
) -> None:
    """Append a conversation turn to the session history file.

    Args:
        session_key: Session identifier.
        agent_id: Agent identifier.
        user_message: The user message dict.
        assistant_message: The assistant reply dict.
        sessions_dir: Base directory for session storage.
    """
    session_file = _session_file_path(sessions_dir, agent_id, session_key)
    session_file.parent.mkdir(parents=True, exist_ok=True)

    with open(session_file, "a", encoding="utf-8") as f:
        f.write(json.dumps(user_message, ensure_ascii=False) + "\n")
        f.write(json.dumps(assistant_message, ensure_ascii=False) + "\n")

    logger.debug("Saved turn to session: %s", session_key)


def _session_file_path(sessions_dir: str, agent_id: str, session_key: str) -> Path:
    """Compute the file path for a session's history."""
    safe_key = session_key.replace("/", "_").replace(":", "_")
    return Path(sessions_dir) / agent_id / "sessions" / f"{safe_key}.jsonl"


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    """Load a JSONL file into a list of dicts."""
    entries: list[dict[str, Any]] = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    entries.append(json.loads(line))
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Error loading session file %s: %s", path, exc)
    return entries
