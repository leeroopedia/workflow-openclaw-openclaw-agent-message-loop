"""
Channel-specific reply formatter.

Adapts markdown formatting for each channel's conventions. For example,
WhatsApp uses ``*bold*`` while Telegram and Discord use ``**bold**``.

Mirrors: reply formatting in src/auto-reply/ and channel adapters.
"""

from __future__ import annotations

import re

from src.common.logging import get_logger
from src.common.types import ChannelType, ReplyPayload

logger = get_logger("delivery.formatter")


def format_reply_for_channel(
    payload: ReplyPayload,
    channel: ChannelType,
) -> ReplyPayload:
    """Apply channel-specific formatting to a reply payload.

    Args:
        payload: Raw reply payload from the inference stage.
        channel: Target channel for formatting adaptation.

    Returns:
        A new ``ReplyPayload`` with channel-adapted text formatting.
    """
    text = payload.text

    if channel == ChannelType.WHATSAPP:
        text = _format_whatsapp(text)
    elif channel == ChannelType.TELEGRAM:
        text = _format_telegram(text)
    elif channel == ChannelType.DISCORD:
        text = _format_discord(text)
    elif channel == ChannelType.SLACK:
        text = _format_slack(text)
    # Other channels use standard markdown as-is

    return ReplyPayload(
        text=text.strip(),
        media_urls=list(payload.media_urls),
        media_paths=list(payload.media_paths),
        reply_to_id=payload.reply_to_id,
        is_partial=payload.is_partial,
        metadata=dict(payload.metadata),
    )


def _format_whatsapp(text: str) -> str:
    """Convert standard markdown to WhatsApp formatting.

    WhatsApp uses: *bold*, _italic_, ~strikethrough~, ```code```
    """
    # Convert **bold** → *bold*
    text = re.sub(r"\*\*(.+?)\*\*", r"*\1*", text)
    # Convert ~~strike~~ → ~strike~
    text = re.sub(r"~~(.+?)~~", r"~\1~", text)
    return text


def _format_telegram(text: str) -> str:
    """Telegram uses standard Markdown (MarkdownV2), keep as-is mostly."""
    return text


def _format_discord(text: str) -> str:
    """Discord uses standard Markdown, keep as-is."""
    return text


def _format_slack(text: str) -> str:
    """Convert standard markdown to Slack mrkdwn.

    Slack uses: *bold*, _italic_, ~strikethrough~, `code`
    """
    # Convert **bold** → *bold*
    text = re.sub(r"\*\*(.+?)\*\*", r"*\1*", text)
    # Convert ~~strike~~ → ~strike~
    text = re.sub(r"~~(.+?)~~", r"~\1~", text)
    # Convert [text](url) → <url|text>
    text = re.sub(r"\[(.+?)\]\((.+?)\)", r"<\2|\1>", text)
    return text
