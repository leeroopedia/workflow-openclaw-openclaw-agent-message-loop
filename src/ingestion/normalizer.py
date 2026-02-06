"""
Message normalizer - converts raw channel events into MsgContext envelopes.

Each channel SDK delivers messages in its own format (Telegram Update,
Discord Message, WhatsApp baileys proto, etc.). This module provides a
unified ``normalize_message`` function that maps any supported raw event
into the canonical ``MsgContext`` dataclass.

Mirrors: src/channels/plugins/normalize/*.ts in the OpenClaw source.
"""

from __future__ import annotations

import time
from typing import Any, Optional

from src.common.logging import get_logger
from src.common.types import (
    ChannelType,
    ChatType,
    MediaAttachment,
    MsgContext,
)
from src.ingestion.media import process_media_attachments

logger = get_logger("ingestion.normalizer")


def normalize_message(
    raw_event: dict[str, Any],
    channel: ChannelType,
    account_id: Optional[str] = None,
) -> MsgContext:
    """Convert a raw channel event dict into a normalized MsgContext.

    Args:
        raw_event: Channel-specific message payload. Expected keys vary by
            channel but at minimum should include ``body`` and ``from``.
        channel: The originating channel type.
        account_id: Optional provider account identifier (for multi-account
            setups).

    Returns:
        A populated ``MsgContext`` ready for routing.

    Example::

        ctx = normalize_message(
            {"body": "Hello!", "from": "+15551234567", "to": "bot"},
            channel=ChannelType.WHATSAPP,
        )
    """
    logger.info("Normalizing %s message from %s", channel.value, raw_event.get("from", "?"))

    body = str(raw_event.get("body", ""))
    sender_id = str(raw_event.get("from", ""))
    recipient_id = str(raw_event.get("to", ""))
    sender_name = raw_event.get("sender_name") or raw_event.get("senderName")
    sender_username = raw_event.get("sender_username") or raw_event.get("senderUsername")

    # Determine chat type
    group_id = raw_event.get("group_id") or raw_event.get("groupId")
    chat_type = ChatType.GROUP if group_id else ChatType.DM

    # Media attachments
    raw_media = raw_event.get("media", [])
    media = _parse_media(raw_media)
    media = process_media_attachments(media, channel)

    ctx = MsgContext(
        body=body,
        raw_body=body,
        body_for_agent=body,
        sender_id=sender_id,
        sender_name=sender_name,
        sender_username=sender_username,
        recipient_id=recipient_id,
        channel=channel,
        account_id=account_id,
        chat_type=chat_type,
        group_id=group_id,
        group_subject=raw_event.get("group_subject") or raw_event.get("groupSubject"),
        thread_id=raw_event.get("thread_id") or raw_event.get("threadId"),
        media=media,
        reply_to_id=raw_event.get("reply_to_id") or raw_event.get("replyToId"),
        reply_to_body=raw_event.get("reply_to_body") or raw_event.get("replyToBody"),
        forwarded_from=raw_event.get("forwarded_from") or raw_event.get("forwardedFrom"),
        was_mentioned=bool(raw_event.get("was_mentioned", False)),
        timestamp=raw_event.get("timestamp") or time.time(),
    )

    logger.debug(
        "Normalized context: channel=%s sender=%s chat_type=%s media_count=%d",
        ctx.channel.value,
        ctx.sender_id,
        ctx.chat_type.value,
        len(ctx.media),
    )
    return ctx


def _parse_media(raw_media: Any) -> list[MediaAttachment]:
    """Parse raw media entries into MediaAttachment objects."""
    if not isinstance(raw_media, list):
        return []
    attachments: list[MediaAttachment] = []
    for item in raw_media:
        if isinstance(item, dict):
            attachments.append(
                MediaAttachment(
                    path=item.get("path", ""),
                    url=item.get("url"),
                    media_type=item.get("media_type") or item.get("mediaType"),
                )
            )
        elif isinstance(item, str):
            attachments.append(MediaAttachment(path=item))
    return attachments
