"""
Context assembler - builds the complete prompt payload for LLM inference.

Brings together the system prompt (from workspace files), session history,
available tools, and injected context from skills/hooks. Applies compaction
when the assembled context exceeds the configured token threshold.

Mirrors: src/auto-reply/reply/get-reply.ts getReplyFromConfig
"""

from __future__ import annotations

from typing import Any, Optional

from src.common.logging import get_logger
from src.common.types import MsgContext, ResolvedAgentRoute, SessionState
from src.context.system_prompt import build_system_prompt
from src.context.history import load_session_history

logger = get_logger("context.assembler")


def assemble_context(
    ctx: MsgContext,
    route: ResolvedAgentRoute,
    config: dict[str, Any],
    workspace_dir: Optional[str] = None,
) -> dict[str, Any]:
    """Assemble the full LLM prompt context for a message turn.

    This is the orchestrator for Stage 3. It:
    1. Loads workspace bootstrap files (AGENTS.md, SOUL.md, etc.)
    2. Builds the system prompt
    3. Loads and prunes session history
    4. Enumerates available tools
    5. Injects skill prompts
    6. Applies compaction if needed

    Args:
        ctx: Normalized message context from ingestion.
        route: Resolved agent route from routing.
        config: Gateway configuration dict.
        workspace_dir: Override workspace directory (defaults to agent config).

    Returns:
        A dict with keys ``system_prompt``, ``messages``, ``tools``,
        ``model``, ``provider``, and ``metadata`` ready for the inference
        stage.
    """
    agent_cfg = config.get("agents", {}).get("defaults", {})
    session_cfg = config.get("session", {})

    # Resolve workspace
    ws_dir = workspace_dir or _resolve_workspace_dir(config, route.agent_id)

    # Build system prompt from workspace files
    system_prompt = build_system_prompt(
        workspace_dir=ws_dir,
        agent_id=route.agent_id,
        config=config,
        channel=ctx.channel.value,
        user_timezone=session_cfg.get("timezone"),
    )

    # Load session history
    session = load_session_history(
        session_key=route.session_key,
        agent_id=route.agent_id,
        config=config,
    )

    # Build the user message for this turn
    user_message = _build_user_message(ctx)

    # Enumerate available tools
    tools = _enumerate_tools(config, route.agent_id)

    # Resolve model
    model_cfg = _resolve_model(config, route.agent_id)

    # Assemble messages array
    messages = list(session.history)
    messages.append(user_message)

    # Apply compaction if context is too large
    max_history = session_cfg.get("maxHistoryTurns", 100)
    if len(messages) > max_history:
        logger.info(
            "Compacting history: %d messages → %d", len(messages), max_history
        )
        messages = messages[-max_history:]

    assembled = {
        "system_prompt": system_prompt,
        "messages": messages,
        "tools": tools,
        "model": model_cfg.get("model", "claude-sonnet-4-20250514"),
        "provider": model_cfg.get("provider", "anthropic"),
        "metadata": {
            "session_key": route.session_key,
            "agent_id": route.agent_id,
            "channel": ctx.channel.value,
            "turn_count": session.turn_count + 1,
            "is_new_session": session.is_new,
        },
    }

    logger.info(
        "Context assembled: agent=%s messages=%d tools=%d model=%s/%s",
        route.agent_id,
        len(messages),
        len(tools),
        assembled["provider"],
        assembled["model"],
    )
    return assembled


def _build_user_message(ctx: MsgContext) -> dict[str, Any]:
    """Build the user message dict for the LLM conversation."""
    content_parts: list[dict[str, Any]] = []

    # Text content
    body = ctx.body_for_agent or ctx.body
    if body:
        content_parts.append({"type": "text", "text": body})

    # Media transcripts
    for attachment in ctx.media:
        if attachment.transcript:
            content_parts.append({
                "type": "text",
                "text": f"[Audio transcript]: {attachment.transcript}",
            })

    # Media understanding
    for description in ctx.media_understanding:
        content_parts.append({
            "type": "text",
            "text": f"[Media description]: {description}",
        })

    if len(content_parts) == 1 and content_parts[0]["type"] == "text":
        return {"role": "user", "content": content_parts[0]["text"]}

    return {"role": "user", "content": content_parts}


def _resolve_workspace_dir(config: dict[str, Any], agent_id: str) -> str:
    """Resolve the workspace directory for an agent."""
    agents_list = config.get("agents", {}).get("list", [])
    for agent in agents_list:
        if agent.get("id") == agent_id and agent.get("workspace"):
            return agent["workspace"]
    return config.get("agents", {}).get("defaults", {}).get("workspace", "~/.openclaw/workspace")


def _enumerate_tools(config: dict[str, Any], agent_id: str) -> list[dict[str, Any]]:
    """Enumerate available tools for the agent, respecting allow/deny policies.

    Returns a list of tool definition dicts (name + description).
    """
    # Core tool definitions
    core_tools = [
        {"name": "read", "description": "Read file contents"},
        {"name": "write", "description": "Create or overwrite files"},
        {"name": "edit", "description": "Make precise edits to files"},
        {"name": "exec", "description": "Run shell commands"},
        {"name": "grep", "description": "Search file contents for patterns"},
        {"name": "find", "description": "Find files by glob pattern"},
        {"name": "ls", "description": "List directory contents"},
        {"name": "web_search", "description": "Search the web"},
        {"name": "web_fetch", "description": "Fetch content from a URL"},
        {"name": "browser", "description": "Control web browser"},
        {"name": "message", "description": "Send messages and channel actions"},
    ]

    # Apply tool policy
    agent_tools_cfg = _get_agent_tools_config(config, agent_id)
    allow = agent_tools_cfg.get("allow", [])
    deny = agent_tools_cfg.get("deny", [])

    filtered = []
    for tool in core_tools:
        name = tool["name"]
        if deny and name in deny:
            continue
        if allow and name not in allow:
            continue
        filtered.append(tool)

    return filtered


def _get_agent_tools_config(config: dict[str, Any], agent_id: str) -> dict[str, Any]:
    """Get tool allow/deny config for a specific agent."""
    agents_list = config.get("agents", {}).get("list", [])
    for agent in agents_list:
        if agent.get("id") == agent_id:
            return agent.get("tools", {})
    return config.get("agents", {}).get("defaults", {}).get("tools", {})


def _resolve_model(config: dict[str, Any], agent_id: str) -> dict[str, str]:
    """Resolve the model provider and ID for an agent."""
    agents_list = config.get("agents", {}).get("list", [])
    for agent in agents_list:
        if agent.get("id") == agent_id and agent.get("model"):
            return _parse_model_ref(agent["model"])

    default_model = config.get("agents", {}).get("defaults", {}).get("model", {})
    if isinstance(default_model, str):
        return _parse_model_ref(default_model)
    if isinstance(default_model, dict):
        return {
            "provider": default_model.get("provider", "anthropic"),
            "model": default_model.get("id", "claude-sonnet-4-20250514"),
        }
    return {"provider": "anthropic", "model": "claude-sonnet-4-20250514"}


def _parse_model_ref(raw: str) -> dict[str, str]:
    """Parse a model reference string like 'anthropic/claude-sonnet-4-20250514'."""
    if "/" in raw:
        provider, model = raw.split("/", 1)
        return {"provider": provider, "model": model}
    return {"provider": "anthropic", "model": raw}
