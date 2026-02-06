"""
Agent route resolver - determines which agent handles a given message.

Implements the binding priority chain from OpenClaw:
  peer → parent-peer → guild → team → account → channel → default

Each binding specifies a match pattern and an agent ID. The first matching
binding wins. If nothing matches, the default agent handles the message.

Mirrors: src/routing/resolve-route.ts resolveAgentRoute
"""

from __future__ import annotations

from typing import Any, Optional

from src.common.logging import get_logger
from src.common.types import ChannelType, ChatType, MsgContext, ResolvedAgentRoute
from src.routing.session_key import build_session_key

logger = get_logger("routing.resolver")


def resolve_agent_route(
    ctx: MsgContext,
    config: dict[str, Any],
) -> ResolvedAgentRoute:
    """Resolve the agent route for an inbound message.

    Walks the binding list from most-specific to least-specific match:
    1. Peer (specific DM partner or group ID)
    2. Guild (Discord guild / server)
    3. Team (Slack workspace)
    4. Account (provider account)
    5. Channel (any account on that channel)
    6. Default agent

    Args:
        ctx: Normalized message context from the ingestion stage.
        config: Gateway configuration dict containing ``bindings`` and
            ``agents`` sections.

    Returns:
        A ``ResolvedAgentRoute`` with the matched agent ID, session key,
        and match reason.
    """
    bindings: list[dict[str, Any]] = config.get("bindings", [])
    default_agent_id: str = _resolve_default_agent_id(config)
    channel_str = ctx.channel.value

    # Filter bindings that match channel + account
    candidates = [
        b for b in bindings
        if _matches_channel(b, channel_str) and _matches_account(b, ctx.account_id)
    ]

    # Priority 1: peer match (DM partner or group ID)
    peer_id = ctx.group_id if ctx.chat_type == ChatType.GROUP else ctx.sender_id
    peer_kind = "group" if ctx.chat_type == ChatType.GROUP else "dm"
    if peer_id:
        for b in candidates:
            match = b.get("match", {})
            peer_match = match.get("peer", {})
            if peer_match.get("id") == peer_id and peer_match.get("kind", peer_kind) == peer_kind:
                return _build_route(b["agentId"], ctx, config, matched_by="binding.peer")

    # Priority 2: guild match (Discord)
    guild_id = ctx.group_id if ctx.channel == ChannelType.DISCORD else None
    if guild_id:
        for b in candidates:
            if b.get("match", {}).get("guildId") == guild_id:
                return _build_route(b["agentId"], ctx, config, matched_by="binding.guild")

    # Priority 3: team match (Slack)
    team_id = ctx.group_id if ctx.channel == ChannelType.SLACK else None
    if team_id:
        for b in candidates:
            if b.get("match", {}).get("teamId") == team_id:
                return _build_route(b["agentId"], ctx, config, matched_by="binding.team")

    # Priority 4: account-specific binding (no peer/guild/team constraint)
    for b in candidates:
        match = b.get("match", {})
        if (
            match.get("accountId", "").strip() != "*"
            and not match.get("peer")
            and not match.get("guildId")
            and not match.get("teamId")
        ):
            return _build_route(b["agentId"], ctx, config, matched_by="binding.account")

    # Priority 5: wildcard account binding
    for b in candidates:
        match = b.get("match", {})
        if (
            match.get("accountId", "").strip() == "*"
            and not match.get("peer")
            and not match.get("guildId")
            and not match.get("teamId")
        ):
            return _build_route(b["agentId"], ctx, config, matched_by="binding.channel")

    # Fallback: default agent
    return _build_route(default_agent_id, ctx, config, matched_by="default")


def _build_route(
    agent_id: str,
    ctx: MsgContext,
    config: dict[str, Any],
    matched_by: str,
) -> ResolvedAgentRoute:
    session_key = build_session_key(
        agent_id=agent_id,
        channel=ctx.channel,
        peer_id=ctx.group_id or ctx.sender_id,
        chat_type=ctx.chat_type,
        dm_scope=config.get("session", {}).get("dmScope", "main"),
    )
    main_session_key = f"agent:{agent_id}:main"
    logger.info(
        "Resolved route: agent=%s matched_by=%s session_key=%s",
        agent_id, matched_by, session_key,
    )
    return ResolvedAgentRoute(
        agent_id=agent_id,
        session_key=session_key,
        main_session_key=main_session_key,
        channel=ctx.channel,
        account_id=ctx.account_id,
        matched_by=matched_by,
    )


def _resolve_default_agent_id(config: dict[str, Any]) -> str:
    agents = config.get("agents", {})
    if agents.get("defaultId"):
        return agents["defaultId"]
    agent_list = agents.get("list", [])
    if agent_list:
        return agent_list[0].get("id", "main")
    return "main"


def _matches_channel(binding: dict[str, Any], channel: str) -> bool:
    match_channel = binding.get("match", {}).get("channel", "")
    if not match_channel:
        return True  # no channel constraint
    return match_channel.strip().lower() == channel.lower()


def _matches_account(binding: dict[str, Any], account_id: Optional[str]) -> bool:
    match_account = binding.get("match", {}).get("accountId", "")
    if not match_account or match_account.strip() == "*":
        return True
    if not account_id:
        return False
    return match_account.strip().lower() == account_id.strip().lower()
