"""Tests for the channel-specific reply formatter."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.common.types import ChannelType, ReplyPayload
from src.delivery.formatter import format_reply_for_channel


def test_whatsapp_bold_conversion():
    payload = ReplyPayload(text="This is **bold** text")
    result = format_reply_for_channel(payload, ChannelType.WHATSAPP)
    assert result.text == "This is *bold* text"


def test_whatsapp_strikethrough():
    payload = ReplyPayload(text="This is ~~removed~~ text")
    result = format_reply_for_channel(payload, ChannelType.WHATSAPP)
    assert result.text == "This is ~removed~ text"


def test_slack_link_conversion():
    payload = ReplyPayload(text="Visit [OpenClaw](https://openclaw.ai)")
    result = format_reply_for_channel(payload, ChannelType.SLACK)
    assert result.text == "Visit <https://openclaw.ai|OpenClaw>"


def test_discord_passthrough():
    payload = ReplyPayload(text="**Bold** and `code`")
    result = format_reply_for_channel(payload, ChannelType.DISCORD)
    assert result.text == "**Bold** and `code`"


def test_media_preserved():
    payload = ReplyPayload(
        text="Here's an image",
        media_urls=["https://example.com/img.png"],
    )
    result = format_reply_for_channel(payload, ChannelType.TELEGRAM)
    assert result.media_urls == ["https://example.com/img.png"]


if __name__ == "__main__":
    test_whatsapp_bold_conversion()
    test_whatsapp_strikethrough()
    test_slack_link_conversion()
    test_discord_passthrough()
    test_media_preserved()
    print("All formatter tests passed!")
