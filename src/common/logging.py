"""
Structured logging for the agent message loop.

Provides a consistent logger factory so every pipeline stage logs with a
uniform format and subsystem tag.
"""

import logging
import sys

_LOG_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
_configured = False


def _ensure_root_handler() -> None:
    global _configured
    if _configured:
        return
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter(_LOG_FORMAT))
    logging.root.addHandler(handler)
    logging.root.setLevel(logging.INFO)
    _configured = True


def get_logger(name: str) -> logging.Logger:
    """Return a named logger with the shared format.

    Args:
        name: Dot-separated logger name (e.g. "ingestion.normalizer").

    Returns:
        A configured ``logging.Logger`` instance.
    """
    _ensure_root_handler()
    return logging.getLogger(f"openclaw.agent_loop.{name}")
