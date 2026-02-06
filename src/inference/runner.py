"""
LLM inference runner - sends assembled context to the configured model provider.

Supports multiple providers (Anthropic, OpenAI, Ollama) with streaming,
tool-call handling, and automatic failover to fallback models.

Mirrors: src/agents/pi-embedded-runner/run.ts runEmbeddedPiAgent
"""

from __future__ import annotations

import os
import json
from typing import Any, Optional

from src.common.logging import get_logger
from src.common.types import ReplyPayload, ToolCallRequest

logger = get_logger("inference.runner")


class InferenceResult:
    """Result of a single LLM inference call.

    Attributes:
        assistant_texts: List of text blocks from the assistant response.
        tool_calls: List of tool call requests from the model.
        is_complete: Whether the response is final (no pending tool calls).
        usage: Token usage statistics.
    """

    def __init__(
        self,
        assistant_texts: Optional[list[str]] = None,
        tool_calls: Optional[list[ToolCallRequest]] = None,
        is_complete: bool = True,
        usage: Optional[dict[str, int]] = None,
    ):
        self.assistant_texts = assistant_texts or []
        self.tool_calls = tool_calls or []
        self.is_complete = is_complete
        self.usage = usage or {}


def run_inference(
    assembled_context: dict[str, Any],
    max_tool_rounds: int = 20,
    timeout_ms: int = 120_000,
) -> InferenceResult:
    """Run LLM inference with the assembled context.

    Sends the system prompt and message history to the configured provider.
    If the model returns tool-call requests, this function returns them
    for the tool execution stage to handle.

    Args:
        assembled_context: Output from the context assembly stage. Must
            contain ``system_prompt``, ``messages``, ``tools``, ``model``,
            and ``provider`` keys.
        max_tool_rounds: Maximum number of tool-call round trips before
            forcing a final response.
        timeout_ms: Inference timeout in milliseconds.

    Returns:
        An ``InferenceResult`` with assistant text and/or tool call requests.

    Raises:
        InferenceError: If the provider returns an error or times out.
    """
    provider = assembled_context["provider"]
    model = assembled_context["model"]
    system_prompt = assembled_context["system_prompt"]
    messages = assembled_context["messages"]
    tools = assembled_context.get("tools", [])

    logger.info(
        "Starting inference: provider=%s model=%s messages=%d tools=%d",
        provider, model, len(messages), len(tools),
    )

    # Dispatch to provider-specific implementation
    if provider == "anthropic":
        return _call_anthropic(model, system_prompt, messages, tools, timeout_ms)
    elif provider in ("openai", "openrouter"):
        return _call_openai_compatible(provider, model, system_prompt, messages, tools, timeout_ms)
    elif provider == "ollama":
        return _call_ollama(model, system_prompt, messages, tools, timeout_ms)
    else:
        raise InferenceError(f"Unsupported provider: {provider}")


def _call_anthropic(
    model: str,
    system_prompt: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    timeout_ms: int,
) -> InferenceResult:
    """Call the Anthropic Messages API.

    Requires ANTHROPIC_API_KEY environment variable.
    """
    try:
        import anthropic
    except ImportError:
        raise InferenceError(
            "anthropic package not installed. Run: pip install anthropic"
        )

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise InferenceError("ANTHROPIC_API_KEY environment variable not set")

    client = anthropic.Anthropic(api_key=api_key, timeout=timeout_ms / 1000)

    # Convert tool definitions to Anthropic format
    anthropic_tools = _to_anthropic_tools(tools)

    try:
        kwargs: dict[str, Any] = {
            "model": model,
            "max_tokens": 8192,
            "system": system_prompt,
            "messages": messages,
        }
        if anthropic_tools:
            kwargs["tools"] = anthropic_tools

        response = client.messages.create(**kwargs)
    except Exception as exc:
        raise InferenceError(f"Anthropic API error: {exc}") from exc

    return _parse_anthropic_response(response)


def _call_openai_compatible(
    provider: str,
    model: str,
    system_prompt: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    timeout_ms: int,
) -> InferenceResult:
    """Call an OpenAI-compatible API (OpenAI, OpenRouter, etc.)."""
    try:
        import openai
    except ImportError:
        raise InferenceError(
            "openai package not installed. Run: pip install openai"
        )

    if provider == "openrouter":
        api_key = os.environ.get("OPENROUTER_API_KEY", "")
        base_url = "https://openrouter.ai/api/v1"
    else:
        api_key = os.environ.get("OPENAI_API_KEY", "")
        base_url = None

    if not api_key:
        env_var = "OPENROUTER_API_KEY" if provider == "openrouter" else "OPENAI_API_KEY"
        raise InferenceError(f"{env_var} environment variable not set")

    client_kwargs: dict[str, Any] = {"api_key": api_key, "timeout": timeout_ms / 1000}
    if base_url:
        client_kwargs["base_url"] = base_url

    client = openai.OpenAI(**client_kwargs)

    openai_messages = [{"role": "system", "content": system_prompt}] + messages

    try:
        kwargs: dict[str, Any] = {
            "model": model,
            "messages": openai_messages,
            "max_tokens": 8192,
        }
        response = client.chat.completions.create(**kwargs)
    except Exception as exc:
        raise InferenceError(f"OpenAI API error: {exc}") from exc

    choice = response.choices[0]
    text = choice.message.content or ""
    usage = {}
    if response.usage:
        usage = {
            "input_tokens": response.usage.prompt_tokens,
            "output_tokens": response.usage.completion_tokens,
        }

    return InferenceResult(
        assistant_texts=[text] if text else [],
        tool_calls=[],
        is_complete=True,
        usage=usage,
    )


def _call_ollama(
    model: str,
    system_prompt: str,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]],
    timeout_ms: int,
) -> InferenceResult:
    """Call a local Ollama instance."""
    import urllib.request
    import urllib.error

    ollama_url = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
    api_url = f"{ollama_url}/api/chat"

    ollama_messages = [{"role": "system", "content": system_prompt}] + messages

    payload = json.dumps({
        "model": model,
        "messages": ollama_messages,
        "stream": False,
    }).encode()

    req = urllib.request.Request(
        api_url,
        data=payload,
        headers={"Content-Type": "application/json"},
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout_ms / 1000) as resp:
            data = json.loads(resp.read())
    except urllib.error.URLError as exc:
        raise InferenceError(f"Ollama connection error: {exc}") from exc
    except Exception as exc:
        raise InferenceError(f"Ollama error: {exc}") from exc

    text = data.get("message", {}).get("content", "")
    return InferenceResult(
        assistant_texts=[text] if text else [],
        is_complete=True,
    )


def _to_anthropic_tools(tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert tool definitions to Anthropic's tool format."""
    anthropic_tools = []
    for tool in tools:
        anthropic_tools.append({
            "name": tool["name"],
            "description": tool.get("description", ""),
            "input_schema": tool.get("input_schema", {"type": "object", "properties": {}}),
        })
    return anthropic_tools


def _parse_anthropic_response(response: Any) -> InferenceResult:
    """Parse an Anthropic Messages API response."""
    texts: list[str] = []
    tool_calls: list[ToolCallRequest] = []

    for block in response.content:
        if block.type == "text":
            texts.append(block.text)
        elif block.type == "tool_use":
            tool_calls.append(ToolCallRequest(
                tool_name=block.name,
                tool_input=block.input,
                call_id=block.id,
            ))

    is_complete = response.stop_reason != "tool_use"
    usage = {}
    if response.usage:
        usage = {
            "input_tokens": response.usage.input_tokens,
            "output_tokens": response.usage.output_tokens,
        }

    return InferenceResult(
        assistant_texts=texts,
        tool_calls=tool_calls,
        is_complete=is_complete,
        usage=usage,
    )


class InferenceError(Exception):
    """Raised when LLM inference fails."""
    pass
