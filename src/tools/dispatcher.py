"""
Tool dispatcher - executes tool calls requested by the LLM.

Each tool call is validated against the sandbox policy, then dispatched
to the appropriate handler. Handlers include file operations, shell
commands, web search/fetch, browser control, and messaging.

Mirrors: src/tools/ and src/agents/pi-tools.ts in the OpenClaw source.
"""

from __future__ import annotations

import json
import os
import subprocess
from typing import Any, Optional

from src.common.logging import get_logger
from src.common.types import ToolCallRequest, ToolCallResult
from src.tools.policy import is_tool_allowed

logger = get_logger("tools.dispatcher")

# Maximum output size returned to the LLM (characters)
MAX_OUTPUT_CHARS = 30_000

# Default tool execution timeout (seconds)
DEFAULT_TIMEOUT_SECONDS = 120


def dispatch_tool_call(
    request: ToolCallRequest,
    config: dict[str, Any],
    agent_id: str,
    workspace_dir: str = ".",
    sandbox_mode: str = "off",
) -> ToolCallResult:
    """Dispatch a single tool call and return the result.

    Args:
        request: The tool call request from the LLM.
        config: Gateway configuration dict.
        agent_id: Current agent ID (for policy lookup).
        workspace_dir: Working directory for file/exec operations.
        sandbox_mode: Sandbox mode (``"off"``, ``"non-main"``, ``"all"``).

    Returns:
        A ``ToolCallResult`` with the execution output or error message.
    """
    tool_name = request.tool_name
    tool_input = request.tool_input

    logger.info("Dispatching tool: %s (call_id=%s)", tool_name, request.call_id)

    # Check tool policy
    if not is_tool_allowed(tool_name, config, agent_id):
        return ToolCallResult(
            call_id=request.call_id,
            tool_name=tool_name,
            output=f"Tool '{tool_name}' is not allowed by the agent's tool policy.",
            is_error=True,
        )

    try:
        output = _execute_tool(tool_name, tool_input, workspace_dir)
    except ToolExecutionError as exc:
        logger.warning("Tool execution failed: %s - %s", tool_name, exc)
        return ToolCallResult(
            call_id=request.call_id,
            tool_name=tool_name,
            output=str(exc),
            is_error=True,
        )
    except Exception as exc:
        logger.error("Unexpected tool error: %s - %s", tool_name, exc, exc_info=True)
        return ToolCallResult(
            call_id=request.call_id,
            tool_name=tool_name,
            output=f"Internal error: {exc}",
            is_error=True,
        )

    # Truncate output if too large
    if len(output) > MAX_OUTPUT_CHARS:
        output = output[:MAX_OUTPUT_CHARS] + "\n... (output truncated)"

    return ToolCallResult(
        call_id=request.call_id,
        tool_name=tool_name,
        output=output,
    )


def _execute_tool(name: str, input_data: dict[str, Any], workspace_dir: str) -> str:
    """Route to the correct tool handler."""
    handlers = {
        "read": _tool_read,
        "write": _tool_write,
        "edit": _tool_edit,
        "exec": _tool_exec,
        "ls": _tool_ls,
        "find": _tool_find,
        "grep": _tool_grep,
        "web_search": _tool_web_search,
        "web_fetch": _tool_web_fetch,
    }

    handler = handlers.get(name)
    if handler is None:
        raise ToolExecutionError(f"Unknown tool: {name}")

    return handler(input_data, workspace_dir)


def _tool_read(input_data: dict[str, Any], workspace_dir: str) -> str:
    """Read a file and return its contents."""
    file_path = input_data.get("file_path", "")
    if not file_path:
        raise ToolExecutionError("file_path is required")

    resolved = _resolve_path(file_path, workspace_dir)
    if not os.path.isfile(resolved):
        raise ToolExecutionError(f"File not found: {file_path}")

    with open(resolved, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def _tool_write(input_data: dict[str, Any], workspace_dir: str) -> str:
    """Write content to a file."""
    file_path = input_data.get("file_path", "")
    content = input_data.get("content", "")
    if not file_path:
        raise ToolExecutionError("file_path is required")

    resolved = _resolve_path(file_path, workspace_dir)
    os.makedirs(os.path.dirname(resolved), exist_ok=True)
    with open(resolved, "w", encoding="utf-8") as f:
        f.write(content)

    return f"Written {len(content)} characters to {file_path}"


def _tool_edit(input_data: dict[str, Any], workspace_dir: str) -> str:
    """Apply a find-and-replace edit to a file."""
    file_path = input_data.get("file_path", "")
    old_string = input_data.get("old_string", "")
    new_string = input_data.get("new_string", "")
    if not file_path or not old_string:
        raise ToolExecutionError("file_path and old_string are required")

    resolved = _resolve_path(file_path, workspace_dir)
    with open(resolved, "r", encoding="utf-8") as f:
        content = f.read()

    if old_string not in content:
        raise ToolExecutionError(f"old_string not found in {file_path}")

    content = content.replace(old_string, new_string, 1)
    with open(resolved, "w", encoding="utf-8") as f:
        f.write(content)

    return f"Edited {file_path}"


def _tool_exec(input_data: dict[str, Any], workspace_dir: str) -> str:
    """Execute a shell command."""
    command = input_data.get("command", "")
    if not command:
        raise ToolExecutionError("command is required")

    timeout = input_data.get("timeout", DEFAULT_TIMEOUT_SECONDS)

    try:
        result = subprocess.run(
            command,
            shell=True,
            cwd=workspace_dir,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        output = result.stdout
        if result.stderr:
            output += f"\nSTDERR:\n{result.stderr}"
        if result.returncode != 0:
            output += f"\n(exit code: {result.returncode})"
        return output
    except subprocess.TimeoutExpired:
        raise ToolExecutionError(f"Command timed out after {timeout}s")


def _tool_ls(input_data: dict[str, Any], workspace_dir: str) -> str:
    """List directory contents."""
    path = input_data.get("path", ".")
    resolved = _resolve_path(path, workspace_dir)
    if not os.path.isdir(resolved):
        raise ToolExecutionError(f"Not a directory: {path}")

    entries = sorted(os.listdir(resolved))
    return "\n".join(entries)


def _tool_find(input_data: dict[str, Any], workspace_dir: str) -> str:
    """Find files matching a glob pattern."""
    import glob as glob_module

    pattern = input_data.get("pattern", "*")
    resolved = _resolve_path(".", workspace_dir)
    matches = glob_module.glob(os.path.join(resolved, "**", pattern), recursive=True)
    relative = [os.path.relpath(m, resolved) for m in matches[:200]]
    return "\n".join(relative)


def _tool_grep(input_data: dict[str, Any], workspace_dir: str) -> str:
    """Search file contents for a pattern."""
    pattern = input_data.get("pattern", "")
    path = input_data.get("path", ".")
    if not pattern:
        raise ToolExecutionError("pattern is required")

    resolved = _resolve_path(path, workspace_dir)
    try:
        result = subprocess.run(
            ["grep", "-rn", "--include=*", pattern, resolved],
            capture_output=True,
            text=True,
            timeout=30,
        )
        return result.stdout or "(no matches)"
    except FileNotFoundError:
        raise ToolExecutionError("grep not available on this system")


def _tool_web_search(input_data: dict[str, Any], workspace_dir: str) -> str:
    """Placeholder for web search (requires Brave API key)."""
    query = input_data.get("query", "")
    return f"Web search for '{query}' — configure BRAVE_API_KEY for live results."


def _tool_web_fetch(input_data: dict[str, Any], workspace_dir: str) -> str:
    """Fetch and return readable content from a URL."""
    import urllib.request
    import urllib.error

    url = input_data.get("url", "")
    if not url:
        raise ToolExecutionError("url is required")

    try:
        req = urllib.request.Request(url, headers={"User-Agent": "OpenClaw-Agent/1.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except urllib.error.URLError as exc:
        raise ToolExecutionError(f"Fetch failed: {exc}")


def _resolve_path(path: str, workspace_dir: str) -> str:
    """Resolve a file path relative to the workspace directory."""
    if os.path.isabs(path):
        return path
    return os.path.join(workspace_dir, path)


class ToolExecutionError(Exception):
    """Raised when a tool execution fails."""
    pass
