"""
Shared type definitions for the agent message loop pipeline.

These dataclasses define the contracts passed between pipeline stages.
The design mirrors OpenClaw's internal MsgContext envelope, ResolvedAgentRoute,
and ReplyPayload structures.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


class ChannelType(str, Enum):
    """Supported messaging channel identifiers."""

    WHATSAPP = "whatsapp"
    TELEGRAM = "telegram"
    DISCORD = "discord"
    SLACK = "slack"
    SIGNAL = "signal"
    IMESSAGE = "imessage"
    WEB = "web"
    CLI = "cli"
    MATRIX = "matrix"
    MSTEAMS = "msteams"


class ChatType(str, Enum):
    """Whether the message originates from a DM or group conversation."""

    DM = "dm"
    GROUP = "group"
    CHANNEL = "channel"


class DmPolicy(str, Enum):
    """Access policy for direct messages."""

    PAIRING = "pairing"
    ALLOWLIST = "allowlist"
    OPEN = "open"
    DISABLED = "disabled"


@dataclass
class MediaAttachment:
    """A media file attached to an inbound message."""

    path: str
    url: Optional[str] = None
    media_type: Optional[str] = None  # e.g. "image/png", "audio/ogg"
    transcript: Optional[str] = None  # speech-to-text result for audio


@dataclass
class MsgContext:
    """
    Normalized message envelope produced by channel adapters.

    This is the canonical representation of an inbound message, independent of
    the originating channel. Every pipeline stage reads from or enriches this
    context object.

    Mirrors: src/auto-reply/templating.ts MsgContext
    """

    body: str = ""
    body_for_agent: Optional[str] = None
    raw_body: Optional[str] = None

    # Sender / recipient
    sender_id: str = ""
    sender_name: Optional[str] = None
    sender_username: Optional[str] = None
    recipient_id: str = ""

    # Channel metadata
    channel: ChannelType = ChannelType.CLI
    account_id: Optional[str] = None
    chat_type: ChatType = ChatType.DM
    group_id: Optional[str] = None
    group_subject: Optional[str] = None
    thread_id: Optional[str] = None

    # Media
    media: list[MediaAttachment] = field(default_factory=list)
    media_understanding: list[str] = field(default_factory=list)

    # Reply / forward context
    reply_to_id: Optional[str] = None
    reply_to_body: Optional[str] = None
    forwarded_from: Optional[str] = None

    # Routing (set during session resolution)
    session_key: Optional[str] = None
    was_mentioned: bool = False
    command_authorized: bool = False

    # Timestamps
    timestamp: Optional[float] = None


@dataclass
class ResolvedAgentRoute:
    """
    Result of binding-based agent routing.

    Determines which agent handles a message and what session key to use.

    Mirrors: src/routing/resolve-route.ts ResolvedAgentRoute
    """

    agent_id: str
    session_key: str
    main_session_key: str
    channel: ChannelType
    account_id: Optional[str] = None
    matched_by: str = "default"  # e.g. "binding.peer", "binding.guild", "default"


@dataclass
class SessionState:
    """
    In-memory representation of a conversation session.

    Holds the message history, workspace metadata, and compaction state.
    """

    session_key: str
    agent_id: str
    history: list[dict[str, Any]] = field(default_factory=list)
    workspace_dir: str = ""
    agent_dir: str = ""
    is_new: bool = False
    turn_count: int = 0


@dataclass
class ToolCallRequest:
    """An LLM-requested tool invocation."""

    tool_name: str
    tool_input: dict[str, Any] = field(default_factory=dict)
    call_id: Optional[str] = None


@dataclass
class ToolCallResult:
    """Result of executing a tool call."""

    call_id: Optional[str]
    tool_name: str
    output: str = ""
    is_error: bool = False


@dataclass
class ReplyPayload:
    """
    A formatted reply ready for channel delivery.

    Mirrors: src/agents/pi-embedded-runner/run/payloads.ts ReplyPayload
    """

    text: str = ""
    media_urls: list[str] = field(default_factory=list)
    media_paths: list[str] = field(default_factory=list)
    reply_to_id: Optional[str] = None
    is_partial: bool = False
    metadata: dict[str, Any] = field(default_factory=dict)
