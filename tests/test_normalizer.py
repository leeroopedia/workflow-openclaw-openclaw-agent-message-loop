"""Tests for the message ingestion normalizer."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.common.types import ChannelType, ChatType
from src.ingestion.normalizer import normalize_message


def test_basic_dm_normalization():
    raw = {"body": "Hello!", "from": "+15551234567", "to": "bot"}
    ctx = normalize_message(raw, ChannelType.WHATSAPP)

    assert ctx.body == "Hello!"
    assert ctx.sender_id == "+15551234567"
    assert ctx.recipient_id == "bot"
    assert ctx.channel == ChannelType.WHATSAPP
    assert ctx.chat_type == ChatType.DM
    assert ctx.group_id is None


def test_group_message_normalization():
    raw = {
        "body": "Hey team",
        "from": "user123",
        "to": "bot",
        "group_id": "group-abc",
        "group_subject": "Project Chat",
    }
    ctx = normalize_message(raw, ChannelType.TELEGRAM)

    assert ctx.chat_type == ChatType.GROUP
    assert ctx.group_id == "group-abc"
    assert ctx.group_subject == "Project Chat"


def test_media_attachment_parsing():
    raw = {
        "body": "Check this image",
        "from": "user1",
        "to": "bot",
        "media": [
            {"path": "/tmp/photo.jpg", "media_type": "image/jpeg"},
            {"path": "/tmp/voice.ogg", "media_type": "audio/ogg"},
        ],
    }
    ctx = normalize_message(raw, ChannelType.DISCORD)

    assert len(ctx.media) == 2
    assert ctx.media[0].path == "/tmp/photo.jpg"
    assert ctx.media[0].media_type == "image/jpeg"
    assert ctx.media[1].media_type == "audio/ogg"


def test_empty_message():
    raw = {"from": "user1", "to": "bot"}
    ctx = normalize_message(raw, ChannelType.CLI)

    assert ctx.body == ""
    assert ctx.channel == ChannelType.CLI


def test_reply_context():
    raw = {
        "body": "Yes, that's right",
        "from": "user1",
        "to": "bot",
        "reply_to_id": "msg-42",
        "reply_to_body": "Is this correct?",
    }
    ctx = normalize_message(raw, ChannelType.SLACK)

    assert ctx.reply_to_id == "msg-42"
    assert ctx.reply_to_body == "Is this correct?"


if __name__ == "__main__":
    test_basic_dm_normalization()
    test_group_message_normalization()
    test_media_attachment_parsing()
    test_empty_message()
    test_reply_context()
    print("All normalizer tests passed!")
