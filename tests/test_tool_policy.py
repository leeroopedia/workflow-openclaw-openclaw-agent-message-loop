"""Tests for the tool policy engine."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.tools.policy import is_tool_allowed


def test_default_all_allowed():
    config = {"agents": {"defaults": {}, "list": []}}
    assert is_tool_allowed("read", config, "main") is True
    assert is_tool_allowed("exec", config, "main") is True


def test_deny_list():
    config = {
        "agents": {
            "defaults": {"tools": {"deny": ["exec"]}},
            "list": [],
        }
    }
    assert is_tool_allowed("exec", config, "main") is False
    assert is_tool_allowed("read", config, "main") is True


def test_allow_list():
    config = {
        "agents": {
            "defaults": {},
            "list": [
                {
                    "id": "restricted",
                    "tools": {"allow": ["read", "web_search"]},
                }
            ],
        }
    }
    assert is_tool_allowed("read", config, "restricted") is True
    assert is_tool_allowed("web_search", config, "restricted") is True
    assert is_tool_allowed("exec", config, "restricted") is False


def test_group_expansion():
    config = {
        "agents": {
            "defaults": {},
            "list": [
                {
                    "id": "fs-only",
                    "tools": {"allow": ["group:filesystem"]},
                }
            ],
        }
    }
    assert is_tool_allowed("read", config, "fs-only") is True
    assert is_tool_allowed("write", config, "fs-only") is True
    assert is_tool_allowed("exec", config, "fs-only") is False
    assert is_tool_allowed("web_search", config, "fs-only") is False


def test_deny_overrides_allow():
    config = {
        "agents": {
            "defaults": {},
            "list": [
                {
                    "id": "mixed",
                    "tools": {
                        "allow": ["group:filesystem", "exec"],
                        "deny": ["write"],
                    },
                }
            ],
        }
    }
    assert is_tool_allowed("read", config, "mixed") is True
    assert is_tool_allowed("write", config, "mixed") is False  # denied
    assert is_tool_allowed("exec", config, "mixed") is True


if __name__ == "__main__":
    test_default_all_allowed()
    test_deny_list()
    test_allow_list()
    test_group_expansion()
    test_deny_overrides_allow()
    print("All tool policy tests passed!")
