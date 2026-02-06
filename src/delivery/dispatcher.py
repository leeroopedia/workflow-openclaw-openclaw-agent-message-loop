"""
Reply dispatcher - serializes and delivers outbound replies.

Handles reply queuing, human-like delay between block replies, and
channel-specific delivery via adapter callbacks.

Mirrors: src/auto-reply/reply/reply-dispatcher.ts createReplyDispatcher
"""

from __future__ import annotations

import time
from typing import Any, Callable, Optional

from src.common.logging import get_logger
from src.common.types import ChannelType, MsgContext, ReplyPayload
from src.delivery.formatter import format_reply_for_channel

logger = get_logger("delivery.dispatcher")

# Channel-specific message size limits (characters)
CHANNEL_LIMITS: dict[str, int] = {
    "whatsapp": 4096,
    "telegram": 4096,
    "discord": 2000,
    "slack": 4000,
    "signal": 6000,
    "web": 100_000,
    "cli": 100_000,
}


DeliverCallback = Callable[[ReplyPayload], None]


def create_reply_dispatcher(
    channel: ChannelType,
    deliver_fn: DeliverCallback,
    human_delay_ms: int = 0,
) -> Callable[[ReplyPayload], None]:
    """Create a reply dispatcher that formats and delivers replies.

    Args:
        channel: Target channel for formatting.
        deliver_fn: Callback that actually sends the message to the channel.
        human_delay_ms: Optional delay between block replies (milliseconds).

    Returns:
        A callable that accepts a ``ReplyPayload`` and delivers it.
    """
    first_sent = False

    def dispatch(payload: ReplyPayload) -> None:
        nonlocal first_sent

        formatted = format_reply_for_channel(payload, channel)

        # Chunk if needed
        limit = CHANNEL_LIMITS.get(channel.value, 4096)
        chunks = _chunk_text(formatted.text, limit)

        for i, chunk_text in enumerate(chunks):
            if first_sent and human_delay_ms > 0:
                time.sleep(human_delay_ms / 1000)

            chunk_payload = ReplyPayload(
                text=chunk_text,
                media_urls=formatted.media_urls if i == 0 else [],
                media_paths=formatted.media_paths if i == 0 else [],
                reply_to_id=formatted.reply_to_id if i == 0 else None,
                is_partial=i < len(chunks) - 1,
                metadata=formatted.metadata,
            )
            deliver_fn(chunk_payload)
            first_sent = True

    return dispatch


def deliver_reply(
    ctx: MsgContext,
    payload: ReplyPayload,
    deliver_fn: Optional[DeliverCallback] = None,
) -> ReplyPayload:
    """Format and deliver a reply for the given message context.

    If no ``deliver_fn`` is provided, returns the formatted payload without
    sending (useful for testing or preview).

    Args:
        ctx: Original message context (for channel and reply-to info).
        payload: The reply payload from inference.
        deliver_fn: Optional delivery callback.

    Returns:
        The formatted reply payload.
    """
    formatted = format_reply_for_channel(payload, ctx.channel)

    if deliver_fn:
        dispatcher = create_reply_dispatcher(ctx.channel, deliver_fn)
        dispatcher(formatted)
    else:
        logger.info(
            "Reply ready (no deliver_fn): channel=%s length=%d",
            ctx.channel.value, len(formatted.text),
        )

    return formatted


def _chunk_text(text: str, max_chars: int) -> list[str]:
    """Split text into chunks that fit within the channel's message limit.

    Prefers splitting at paragraph boundaries, then sentence boundaries,
    then hard-cuts at max_chars.
    """
    if len(text) <= max_chars:
        return [text]

    chunks: list[str] = []
    remaining = text

    while remaining:
        if len(remaining) <= max_chars:
            chunks.append(remaining)
            break

        # Try to split at a paragraph boundary
        split_at = remaining.rfind("\n\n", 0, max_chars)
        if split_at < max_chars // 2:
            # Try sentence boundary
            split_at = remaining.rfind(". ", 0, max_chars)
        if split_at < max_chars // 4:
            # Hard cut
            split_at = max_chars

        chunk = remaining[:split_at].rstrip()
        remaining = remaining[split_at:].lstrip()
        if chunk:
            chunks.append(chunk)

    return chunks
