#!/usr/bin/env python3
"""
Run the agent message loop for a single message.

Usage:
    python scripts/run_loop.py --message "Hello, what can you do?"
    python scripts/run_loop.py --message "Search the web for Python tips" --channel telegram
    python scripts/run_loop.py --config config/default.json --message "Hi"
    python scripts/run_loop.py --help
"""

import argparse
import json
import logging
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.common.types import ChannelType, ReplyPayload
from src.config.loader import load_config
from src.pipeline import run_message_loop

logger = logging.getLogger("openclaw.agent_loop.cli")


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--message", "-m",
        required=True,
        help="The message text to process",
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
        help="Path to gateway config JSON file (default: ~/.openclaw/openclaw.json)",
    )
    parser.add_argument(
        "--max-tool-rounds",
        type=int,
        default=20,
        help="Maximum tool call round-trips (default: 20)",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable debug logging",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Output the reply as JSON",
    )

    args = parser.parse_args()

    if args.verbose:
        logging.root.setLevel(logging.DEBUG)

    # Load config
    config = load_config(args.config) if args.config else load_config()

    # Build raw event
    raw_event = {
        "body": args.message,
        "from": args.sender,
        "to": "agent",
    }

    channel = ChannelType(args.channel)

    def print_reply(payload: ReplyPayload) -> None:
        """Simple delivery callback that prints to stdout."""
        if payload.text:
            print(payload.text)

    try:
        result = run_message_loop(
            raw_event=raw_event,
            channel=channel,
            config=config,
            deliver_fn=None if args.json_output else print_reply,
            max_tool_rounds=args.max_tool_rounds,
        )

        if args.json_output:
            output = {
                "text": result.text,
                "media_urls": result.media_urls,
                "media_paths": result.media_paths,
                "metadata": result.metadata,
            }
            print(json.dumps(output, indent=2, ensure_ascii=False))

    except Exception as exc:
        logger.error("Message loop failed: %s", exc)
        if args.verbose:
            raise
        sys.exit(1)


if __name__ == "__main__":
    main()
