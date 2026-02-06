"""Stage 5 - Tool Execution: dispatch and execute tool calls from the LLM."""

from src.tools.dispatcher import dispatch_tool_call
from src.tools.policy import is_tool_allowed

__all__ = ["dispatch_tool_call", "is_tool_allowed"]
