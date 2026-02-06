"""
Session key derivation for deterministic session identification.

The session key uniquely identifies a conversation thread between an agent
and a peer (user or group). It is deterministic: the same inputs always
produce the same key.

Format: ``agent:<agentId>:<channel>:<chatType>:<peerId>``

Mirrors: src/config/sessions/session-key.ts
"""

from __future__ import annotations

from src.common.types import ChannelType, ChatType


def build_session_key(
    agent_id: str,
    channel: ChannelType,
    peer_id: str,
    chat_type: ChatType = ChatType.DM,
    dm_scope: str = "main",
) -> str:
    """Build a deterministic session key.

    Args:
        agent_id: The resolved agent identifier.
        channel: Originating channel type.
        peer_id: The sender ID (DM) or group ID (group chat).
        chat_type: Whether this is a DM or group conversation.
        dm_scope: Scope for DM sessions (``"main"`` or ``"per-channel"``).

    Returns:
        A lowercased session key string.

    Example::

        key = build_session_key("main", ChannelType.WHATSAPP, "+15551234567")
        # "agent:main:whatsapp:dm:+15551234567"
    """
    parts = ["agent", agent_id, channel.value, chat_type.value, peer_id]
    return ":".join(parts).lower()
