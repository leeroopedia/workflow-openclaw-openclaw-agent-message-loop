"""
System prompt builder for agent context.

Assembles the system prompt from workspace bootstrap files (AGENTS.md,
SOUL.md, USER.md, TOOLS.md, etc.) and runtime metadata (timezone, tools,
skills, sandbox info).

Mirrors: src/agents/system-prompt.ts buildAgentSystemPrompt
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

from src.common.logging import get_logger

logger = get_logger("context.system_prompt")

# Workspace bootstrap file names loaded into the system prompt
BOOTSTRAP_FILES = [
    "AGENTS.md",
    "SOUL.md",
    "USER.md",
    "TOOLS.md",
    "IDENTITY.md",
    "MEMORY.md",
    "BOOTSTRAP.md",
    "HEARTBEAT.md",
]


def build_system_prompt(
    workspace_dir: str,
    agent_id: str,
    config: dict[str, Any],
    channel: Optional[str] = None,
    user_timezone: Optional[str] = None,
    tool_names: Optional[list[str]] = None,
    skills_prompt: Optional[str] = None,
) -> str:
    """Build the full system prompt for an agent turn.

    Args:
        workspace_dir: Path to the agent's workspace directory.
        agent_id: The agent identifier.
        config: Gateway configuration dict.
        channel: Originating channel name (for channel-aware prompt hints).
        user_timezone: User's timezone string (e.g. "America/New_York").
        tool_names: List of available tool names for the tool summary section.
        skills_prompt: Pre-formatted skills injection text.

    Returns:
        The assembled system prompt string.
    """
    sections: list[str] = []

    # Load workspace bootstrap files
    ws_path = Path(os.path.expanduser(workspace_dir))
    bootstrap_content = _load_bootstrap_files(ws_path)
    if bootstrap_content:
        sections.append(bootstrap_content)

    # Runtime info section
    runtime_section = _build_runtime_section(agent_id, channel, user_timezone, config)
    if runtime_section:
        sections.append(runtime_section)

    # Tool summary
    if tool_names:
        tool_section = _build_tool_section(tool_names)
        sections.append(tool_section)

    # Skills
    if skills_prompt:
        sections.append(f"## Skills\n\n{skills_prompt}")

    prompt = "\n\n".join(sections)

    logger.info(
        "System prompt built: %d chars, %d bootstrap files loaded",
        len(prompt),
        len([f for f in BOOTSTRAP_FILES if (ws_path / f).exists()]) if ws_path.exists() else 0,
    )
    return prompt


def _load_bootstrap_files(workspace_dir: Path) -> str:
    """Load and concatenate workspace bootstrap files."""
    parts: list[str] = []

    if not workspace_dir.exists():
        logger.debug("Workspace dir does not exist: %s", workspace_dir)
        return ""

    for filename in BOOTSTRAP_FILES:
        filepath = workspace_dir / filename
        if filepath.exists() and filepath.is_file():
            try:
                content = filepath.read_text(encoding="utf-8").strip()
                if content:
                    parts.append(f"## {filename}\n\n{content}")
                    logger.debug("Loaded bootstrap file: %s (%d chars)", filename, len(content))
            except OSError as exc:
                logger.warning("Failed to read %s: %s", filepath, exc)

    return "\n\n".join(parts)


def _build_runtime_section(
    agent_id: str,
    channel: Optional[str],
    user_timezone: Optional[str],
    config: dict[str, Any],
) -> str:
    """Build the runtime information section of the system prompt."""
    lines = ["## Runtime"]
    lines.append(f"- Agent: {agent_id}")
    if channel:
        lines.append(f"- Channel: {channel}")
    if user_timezone:
        lines.append(f"- User timezone: {user_timezone}")

    os_name = os.uname().sysname if hasattr(os, "uname") else "unknown"
    lines.append(f"- OS: {os_name}")

    return "\n".join(lines)


def _build_tool_section(tool_names: list[str]) -> str:
    """Build the tool summary section."""
    lines = ["## Available Tools", ""]
    for name in tool_names:
        lines.append(f"- `{name}`")
    return "\n".join(lines)
