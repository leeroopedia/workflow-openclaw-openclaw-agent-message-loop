#!/usr/bin/env python3
"""
Simulate a multi-turn conversation through the agent message loop.

Reads messages from a JSON file (or stdin) and processes each one through
the full pipeline, printing replies.

Usage:
    python scripts/simulate_conversation.py --input examples/conversation.json
    echo '["Hello", "What tools do you have?"]' | python scripts/simulate_conversation.py
    python scripts/simulate_conversation.py --help
"""

import argparse
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.common.types import ChannelType, ReplyPayload
from src.config.loader import load_config
from src.pipeline import run_message_loop

logger = logging.getLogger("openclaw.agent_loop.simulate")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--input", "-i",
        default=None,
        help="Path to JSON file with message list (or reads from stdin)",
    )
    parser.add_argument(
        "--channel", "-c",
        default="cli",
        choices=[c.value for c in ChannelType],
        help="Originating channel (default: cli)",
    )
    parser.add_argument(
        "--sender",
        default="user-1",
        help="Sender identifier (default: user-1)",
    )
    parser.add_argument(
        "--config",
        default=None,
        help="Path to gateway config JSON file",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable debug logging",
    )

    args = parser.parse_args()

    if args.verbose:
        logging.root.setLevel(logging.DEBUG)

    # Load messages
    if args.input:
        with open(args.input, "r") as f:
            messages = json.load(f)
    else:
        messages = json.load(sys.stdin)

    if not isinstance(messages, list):
        print("Error: input must be a JSON array of message strings", file=sys.stderr)
        sys.exit(1)

    config = load_config(args.config) if args.config else load_config()
    channel = ChannelType(args.channel)

    for i, message in enumerate(messages):
        print(f"\n--- Turn {i + 1} ---")
        print(f"User: {message}")

        raw_event = {
            "body": message,
            "from": args.sender,
            "to": "agent",
        }

        try:
            result = run_message_loop(
                raw_event=raw_event,
                channel=channel,
                config=config,
            )
            print(f"Agent: {result.text}")
        except Exception as exc:
            print(f"Error: {exc}", file=sys.stderr)
            if args.verbose:
                raise


if __name__ == "__main__":
    main()
