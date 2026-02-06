"""
Main pipeline orchestrator for the agent message loop.

Connects all six stages into a single ``run_message_loop`` function that
processes an inbound message end-to-end:

    Message Ingestion → Session Resolution → Context Assembly →
    LLM Inference ⇄ Tool Execution → Reply Delivery

This is the primary entry point for running the full pipeline
programmatically.
"""

from __future__ import annotations

from typing import Any, Callable, Optional

from src.common.logging import get_logger
from src.common.types import (
    ChannelType,
    MsgContext,
    ReplyPayload,
    ResolvedAgentRoute,
    ToolCallRequest,
    ToolCallResult,
)
from src.config.loader import load_config
from src.ingestion.normalizer import normalize_message
from src.routing.resolver import resolve_agent_route
from src.context.assembler import assemble_context
from src.context.history import save_session_turn
from src.inference.runner import InferenceResult, run_inference, InferenceError
from src.tools.dispatcher import dispatch_tool_call
from src.delivery.dispatcher import deliver_reply
from src.delivery.formatter import format_reply_for_channel

logger = get_logger("pipeline")

# Maximum tool-call round-trips before forcing a final response
DEFAULT_MAX_TOOL_ROUNDS = 20


def run_message_loop(
    raw_event: dict[str, Any],
    channel: ChannelType,
    config: Optional[dict[str, Any]] = None,
    account_id: Optional[str] = None,
    deliver_fn: Optional[Callable[[ReplyPayload], None]] = None,
    max_tool_rounds: int = DEFAULT_MAX_TOOL_ROUNDS,
) -> ReplyPayload:
    """Run the full agent message loop for a single inbound message.

    This is the top-level orchestrator. It:

    1. **Ingests** the raw channel event into a ``MsgContext``
    2. **Resolves** the agent route and session key
    3. **Assembles** the LLM prompt context
    4. **Runs inference** against the configured model
    5. **Executes tool calls** in a loop until the model produces a final reply
    6. **Delivers** the formatted reply to the originating channel

    Args:
        raw_event: Channel-specific message payload dict.
        channel: Originating channel type.
        config: Gateway configuration dict. If None, loads from the default
            config file path.
        account_id: Optional provider account identifier.
        deliver_fn: Optional callback for actually sending the reply. If
            None, the reply is returned but not sent.
        max_tool_rounds: Maximum number of tool round-trips.

    Returns:
        The final ``ReplyPayload`` delivered (or ready to deliver).

    Raises:
        InferenceError: If LLM inference fails after exhausting retries.
    """
    if config is None:
        config = load_config()

    # Stage 1: Message Ingestion
    logger.info("=== Stage 1: Message Ingestion ===")
    ctx = normalize_message(raw_event, channel, account_id)

    # Stage 2: Session Resolution
    logger.info("=== Stage 2: Session Resolution ===")
    route = resolve_agent_route(ctx, config)
    ctx.session_key = route.session_key

    # Stage 3: Context Assembly
    logger.info("=== Stage 3: Context Assembly ===")
    assembled = assemble_context(ctx, route, config)

    # Stage 4 + 5: Inference ⇄ Tool Execution Loop
    logger.info("=== Stage 4/5: Inference + Tool Execution ===")
    result = _inference_tool_loop(
        assembled_context=assembled,
        config=config,
        route=route,
        max_rounds=max_tool_rounds,
    )

    # Stage 6: Reply Delivery
    logger.info("=== Stage 6: Reply Delivery ===")
    reply_text = "\n\n".join(result.assistant_texts) if result.assistant_texts else ""
    payload = ReplyPayload(text=reply_text)
    final = deliver_reply(ctx, payload, deliver_fn)

    # Persist session history
    user_msg = {"role": "user", "content": ctx.body}
    assistant_msg = {"role": "assistant", "content": reply_text}
    save_session_turn(route.session_key, route.agent_id, user_msg, assistant_msg)

    logger.info(
        "Message loop complete: agent=%s reply_length=%d tool_rounds=%d",
        route.agent_id, len(final.text), _count_tool_rounds(result),
    )
    return final


def _inference_tool_loop(
    assembled_context: dict[str, Any],
    config: dict[str, Any],
    route: ResolvedAgentRoute,
    max_rounds: int,
) -> InferenceResult:
    """Run the inference ⇄ tool execution loop.

    After each inference call, if the model requests tool calls, we
    execute them and feed results back. This continues until the model
    produces a final response or we hit the max rounds limit.
    """
    workspace_dir = assembled_context.get("metadata", {}).get("workspace_dir", ".")
    sandbox_mode = config.get("sandbox", {}).get("mode", "off")
    rounds = 0

    result = run_inference(assembled_context)

    while not result.is_complete and result.tool_calls and rounds < max_rounds:
        rounds += 1
        logger.info("Tool round %d: %d tool call(s)", rounds, len(result.tool_calls))

        # Execute each tool call
        tool_results: list[ToolCallResult] = []
        for tc in result.tool_calls:
            tr = dispatch_tool_call(
                request=tc,
                config=config,
                agent_id=route.agent_id,
                workspace_dir=workspace_dir,
                sandbox_mode=sandbox_mode,
            )
            tool_results.append(tr)

        # Feed tool results back into the conversation
        for tr in tool_results:
            assembled_context["messages"].append({
                "role": "tool",
                "tool_use_id": tr.call_id,
                "content": tr.output,
            })

        # Run inference again with updated context
        result = run_inference(assembled_context)

    if rounds >= max_rounds and not result.is_complete:
        logger.warning(
            "Hit max tool rounds (%d) without final response", max_rounds
        )

    return result


def _count_tool_rounds(result: InferenceResult) -> int:
    """Count tool calls in a result (for logging)."""
    return len(result.tool_calls)
