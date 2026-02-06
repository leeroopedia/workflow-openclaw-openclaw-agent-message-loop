"""
Tool policy engine - determines which tools an agent is allowed to use.

Implements allow/deny pattern matching with support for wildcard patterns
and tool group expansion.

Mirrors: src/agents/pi-tools.policy.ts
"""

from __future__ import annotations

import re
from typing import Any

from src.common.logging import get_logger

logger = get_logger("tools.policy")

# Named tool groups that expand to multiple tool names
TOOL_GROUPS: dict[str, list[str]] = {
    "group:filesystem": ["read", "write", "edit", "ls", "find", "grep", "apply_patch"],
    "group:execution": ["exec", "process"],
    "group:web": ["web_search", "web_fetch", "browser"],
    "group:communication": ["message", "nodes", "canvas"],
    "group:session": [
        "sessions_list", "sessions_history", "sessions_send",
        "sessions_spawn", "session_status", "agents_list",
    ],
}


def is_tool_allowed(
    tool_name: str,
    config: dict[str, Any],
    agent_id: str,
) -> bool:
    """Check whether a tool is allowed by the agent's policy.

    The policy is resolved from the agent-specific config, falling back to
    the global defaults. Deny rules take priority over allow rules.

    Args:
        tool_name: The tool name to check.
        config: Gateway configuration dict.
        agent_id: The agent identifier.

    Returns:
        True if the tool is allowed, False if denied.
    """
    policy = _resolve_policy(config, agent_id)
    allow = _expand_patterns(policy.get("allow", []))
    deny = _expand_patterns(policy.get("deny", []))

    normalized = tool_name.strip().lower()

    # Deny takes priority
    if _matches_any(normalized, deny):
        logger.debug("Tool denied by policy: %s (agent=%s)", tool_name, agent_id)
        return False

    # If allow list is empty, all non-denied tools are allowed
    if not allow:
        return True

    # Check allow list
    if _matches_any(normalized, allow):
        return True

    logger.debug("Tool not in allow list: %s (agent=%s)", tool_name, agent_id)
    return False


def _resolve_policy(config: dict[str, Any], agent_id: str) -> dict[str, Any]:
    """Resolve the tool policy for an agent."""
    agents_list = config.get("agents", {}).get("list", [])
    for agent in agents_list:
        if agent.get("id") == agent_id and "tools" in agent:
            return agent["tools"]
    return config.get("agents", {}).get("defaults", {}).get("tools", {})


def _expand_patterns(patterns: list[str]) -> list[str]:
    """Expand tool group references into individual tool names."""
    expanded: list[str] = []
    for pattern in patterns:
        group_tools = TOOL_GROUPS.get(pattern)
        if group_tools:
            expanded.extend(group_tools)
        else:
            expanded.append(pattern.strip().lower())
    return expanded


def _matches_any(name: str, patterns: list[str]) -> bool:
    """Check if a tool name matches any pattern (supports * wildcards)."""
    for pattern in patterns:
        if pattern == "*":
            return True
        if "*" in pattern:
            regex = re.escape(pattern).replace(r"\*", ".*")
            if re.fullmatch(regex, name):
                return True
        elif pattern == name:
            return True
    return False
