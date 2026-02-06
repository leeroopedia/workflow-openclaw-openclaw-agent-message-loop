#!/usr/bin/env python3
"""
Inspect a stored session's history.

Reads a session JSONL file and prints the conversation turns in a
human-readable format.

Usage:
    python scripts/inspect_session.py --session-key "agent:main:cli:dm:user-1"
    python scripts/inspect_session.py --agent-id main --list
    python scripts/inspect_session.py --help
"""

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.context.history import DEFAULT_SESSIONS_DIR


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--session-key", "-k",
        help="Session key to inspect",
    )
    parser.add_argument(
        "--agent-id", "-a",
        default="main",
        help="Agent ID (default: main)",
    )
    parser.add_argument(
        "--sessions-dir",
        default=DEFAULT_SESSIONS_DIR,
        help=f"Base sessions directory (default: {DEFAULT_SESSIONS_DIR})",
    )
    parser.add_argument(
        "--list", "-l",
        action="store_true",
        help="List available sessions for the agent",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Output as JSON",
    )

    args = parser.parse_args()

    sessions_path = Path(args.sessions_dir) / args.agent_id / "sessions"

    if args.list:
        if not sessions_path.exists():
            print(f"No sessions directory found: {sessions_path}")
            return
        for f in sorted(sessions_path.glob("*.jsonl")):
            key = f.stem.replace("_", ":")
            size = f.stat().st_size
            print(f"  {key}  ({size} bytes)")
        return

    if not args.session_key:
        parser.error("--session-key is required (or use --list)")

    safe_key = args.session_key.replace("/", "_").replace(":", "_")
    session_file = sessions_path / f"{safe_key}.jsonl"

    if not session_file.exists():
        print(f"Session file not found: {session_file}")
        sys.exit(1)

    entries = []
    with open(session_file, "r") as f:
        for line in f:
            line = line.strip()
            if line:
                entries.append(json.loads(line))

    if args.json_output:
        print(json.dumps(entries, indent=2, ensure_ascii=False))
    else:
        print(f"Session: {args.session_key}")
        print(f"Turns: {len(entries)}")
        print("=" * 60)
        for entry in entries:
            role = entry.get("role", "?")
            content = entry.get("content", "")
            if isinstance(content, list):
                content = " ".join(
                    part.get("text", "") for part in content if isinstance(part, dict)
                )
            prefix = "User" if role == "user" else "Agent"
            print(f"\n[{prefix}]")
            print(content[:500])
            if len(content) > 500:
                print(f"  ... ({len(content)} chars total)")


if __name__ == "__main__":
    main()
