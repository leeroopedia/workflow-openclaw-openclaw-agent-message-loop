"""Tests for the session resolution / routing stage."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.common.types import ChannelType, ChatType, MsgContext
from src.routing.resolver import resolve_agent_route
from src.routing.session_key import build_session_key


def test_default_route():
    ctx = MsgContext(
        body="Hello",
        sender_id="user-1",
        channel=ChannelType.CLI,
    )
    config = {
        "agents": {
            "defaultId": "main",
            "defaults": {},
            "list": [{"id": "main"}],
        },
        "bindings": [],
        "session": {"dmScope": "main"},
    }
    route = resolve_agent_route(ctx, config)

    assert route.agent_id == "main"
    assert route.matched_by == "default"
    assert "main" in route.session_key
    assert "cli" in route.session_key


def test_channel_binding():
    ctx = MsgContext(
        body="Hello",
        sender_id="user-1",
        channel=ChannelType.TELEGRAM,
        account_id="bot-1",
    )
    config = {
        "agents": {
            "defaultId": "main",
            "defaults": {},
            "list": [{"id": "main"}, {"id": "telegram-agent"}],
        },
        "bindings": [
            {
                "agentId": "telegram-agent",
                "match": {"channel": "telegram", "accountId": "*"},
            }
        ],
        "session": {"dmScope": "main"},
    }
    route = resolve_agent_route(ctx, config)

    assert route.agent_id == "telegram-agent"
    assert route.matched_by == "binding.channel"


def test_peer_binding_priority():
    ctx = MsgContext(
        body="Hello",
        sender_id="vip-user",
        channel=ChannelType.WHATSAPP,
        chat_type=ChatType.DM,
    )
    config = {
        "agents": {
            "defaultId": "main",
            "defaults": {},
            "list": [{"id": "main"}, {"id": "vip-agent"}, {"id": "wa-agent"}],
        },
        "bindings": [
            {
                "agentId": "wa-agent",
                "match": {"channel": "whatsapp", "accountId": "*"},
            },
            {
                "agentId": "vip-agent",
                "match": {
                    "channel": "whatsapp",
                    "accountId": "*",
                    "peer": {"kind": "dm", "id": "vip-user"},
                },
            },
        ],
        "session": {"dmScope": "main"},
    }
    route = resolve_agent_route(ctx, config)

    assert route.agent_id == "vip-agent"
    assert route.matched_by == "binding.peer"


def test_session_key_format():
    key = build_session_key("main", ChannelType.WHATSAPP, "+15551234567")
    assert key == "agent:main:whatsapp:dm:+15551234567"


def test_session_key_group():
    key = build_session_key(
        "main", ChannelType.DISCORD, "channel-123", ChatType.GROUP
    )
    assert key == "agent:main:discord:group:channel-123"


if __name__ == "__main__":
    test_default_route()
    test_channel_binding()
    test_peer_binding_priority()
    test_session_key_format()
    test_session_key_group()
    print("All routing tests passed!")
