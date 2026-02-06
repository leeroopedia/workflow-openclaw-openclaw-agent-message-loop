# OpenClaw Agent Message Loop

> End-to-end pipeline for routing inbound messages through the OpenClaw agent runtime, executing tool calls, and delivering replies across messaging channels.

## Overview

### What is this?

The Agent Message Loop is the core message-processing engine that powers every interaction in [OpenClaw](https://github.com/openclaw/openclaw). When a user sends a message on any connected channel (WhatsApp, Telegram, Discord, Slack, Signal, web, CLI), this pipeline routes it to the right agent, builds the LLM prompt context, runs inference, handles tool calls, and delivers the reply back to the user.

### Why use this?

Building an LLM agent that works across multiple messaging platforms requires solving several non-trivial problems: normalizing messages from different channel formats, routing conversations to the right agent in multi-agent setups, managing session history, assembling prompt context with the right tools and skills, handling multi-round tool execution, and formatting replies for each platform's conventions. This pipeline handles all of that as a composable, stage-based architecture.

### When to use this?

Use this workflow when you need to:

- Understand how OpenClaw processes messages from ingestion to reply
- Build a similar multi-channel agent runtime
- Customize the message processing pipeline for your own deployment
- Test agent routing, tool policies, or reply formatting in isolation

**Example use cases:**

- Running a personal AI assistant across WhatsApp, Telegram, and Discord simultaneously
- Setting up multi-agent routing where different agents handle different channels or user groups
- Adding custom tools that the agent can invoke during conversations
- Testing how messages are routed and processed without running the full gateway

---

## Quick Start

### Prerequisites

- Python 3.10+
- An API key for at least one LLM provider (Anthropic, OpenAI, or a local Ollama instance)

### Installation

```bash
git clone https://github.com/leeroopedia/workflow-openclaw-openclaw-agent-message-loop.git
cd workflow-openclaw-openclaw-agent-message-loop
pip install -r requirements.txt
```

### Basic Usage

```bash
# Set your API key
export ANTHROPIC_API_KEY="your-key-here"

# Run the loop for a single message
python scripts/run_loop.py --message "Hello, what can you do?"

# Use a specific channel format
python scripts/run_loop.py --message "Search the web for Python tips" --channel telegram

# Use a custom config
python scripts/run_loop.py --config config/default.json --message "Hi there"

# Get JSON output
python scripts/run_loop.py --message "Hello" --json
```

---

## Project Structure

```
workflow-openclaw-openclaw-agent-message-loop/
├── README.md
├── requirements.txt
├── .gitignore
├── config/
│   ├── default.json              # Default single-agent configuration
│   └── multi_agent.json          # Multi-agent routing example
├── src/
│   ├── __init__.py
│   ├── pipeline.py               # Main orchestrator (connects all 6 stages)
│   ├── common/
│   │   ├── __init__.py
│   │   ├── types.py              # Shared dataclasses (MsgContext, ReplyPayload, etc.)
│   │   └── logging.py            # Structured logging factory
│   ├── ingestion/                # Stage 1: Message Ingestion
│   │   ├── __init__.py
│   │   ├── normalizer.py         # Raw event → MsgContext normalization
│   │   └── media.py              # Media download, transcription, understanding
│   ├── routing/                  # Stage 2: Session Resolution
│   │   ├── __init__.py
│   │   ├── resolver.py           # Binding-based agent route resolution
│   │   └── session_key.py        # Deterministic session key derivation
│   ├── context/                  # Stage 3: Context Assembly
│   │   ├── __init__.py
│   │   ├── assembler.py          # Full prompt context builder
│   │   ├── system_prompt.py      # System prompt from workspace files
│   │   └── history.py            # Session history load/save (JSONL)
│   ├── inference/                # Stage 4: LLM Inference
│   │   ├── __init__.py
│   │   └── runner.py             # Multi-provider inference (Anthropic/OpenAI/Ollama)
│   ├── tools/                    # Stage 5: Tool Execution
│   │   ├── __init__.py
│   │   ├── dispatcher.py         # Tool dispatch and execution
│   │   └── policy.py             # Allow/deny policy with group expansion
│   ├── delivery/                 # Stage 6: Reply Delivery
│   │   ├── __init__.py
│   │   ├── dispatcher.py         # Reply queuing, chunking, delivery
│   │   └── formatter.py          # Channel-specific markdown adaptation
│   └── config/
│       ├── __init__.py
│       └── loader.py             # Configuration loading with defaults
├── scripts/
│   ├── run_loop.py               # CLI: process a single message
│   ├── simulate_conversation.py  # CLI: multi-turn conversation simulation
│   └── inspect_session.py        # CLI: inspect stored session history
└── tests/
    ├── __init__.py
    ├── test_normalizer.py        # Message ingestion tests
    ├── test_routing.py           # Agent routing tests
    ├── test_tool_policy.py       # Tool policy engine tests
    └── test_formatter.py         # Reply formatting tests
```

**Why this structure?** The pipeline is organized by its six execution stages, each in its own package. This maps directly to the data flow (ingestion → routing → context → inference → tools → delivery) and allows each stage to be tested, extended, or replaced independently. Shared types live in `common/` to avoid circular imports.

---

## Configuration

The pipeline reads configuration from a JSON file (default: `~/.openclaw/openclaw.json`). Example configs are provided in `config/`.

### Key Parameters

| Parameter | Description | Default |
|-----------|-------------|---------|
| `agents.defaultId` | Default agent ID when no binding matches | `"main"` |
| `agents.defaults.model.provider` | LLM provider name | `"anthropic"` |
| `agents.defaults.model.id` | Model identifier | `"claude-sonnet-4-20250514"` |
| `bindings` | Array of agent routing rules (channel/peer/guild matching) | `[]` |
| `session.dmScope` | DM session scope (`"main"` or `"per-channel"`) | `"main"` |
| `session.maxHistoryTurns` | Maximum conversation turns kept in context | `100` |
| `sandbox.mode` | Tool sandbox mode (`"off"`, `"non-main"`, `"all"`) | `"off"` |

### Environment Variables

| Variable | Description |
|----------|-------------|
| `ANTHROPIC_API_KEY` | API key for Anthropic models |
| `OPENAI_API_KEY` | API key for OpenAI models |
| `OPENROUTER_API_KEY` | API key for OpenRouter |
| `OLLAMA_HOST` | Ollama server URL (default: `http://localhost:11434`) |

---

## Detailed Usage

### The Six Pipeline Stages

#### Stage 1: Message Ingestion

Channel adapters normalize raw events into a `MsgContext` envelope — a unified representation of any inbound message regardless of its source channel.

```python
from src.ingestion import normalize_message
from src.common.types import ChannelType

ctx = normalize_message(
    {"body": "Hello!", "from": "+15551234567", "to": "bot"},
    channel=ChannelType.WHATSAPP,
)
```

#### Stage 2: Session Resolution

The routing engine resolves which agent handles the message using binding priority: peer → guild → team → account → channel → default.

```python
from src.routing import resolve_agent_route

route = resolve_agent_route(ctx, config)
# route.agent_id = "main", route.matched_by = "default"
```

#### Stage 3: Context Assembly

Builds the full LLM prompt: system prompt from workspace files, session history, available tools, and the current user message.

```python
from src.context import assemble_context

assembled = assemble_context(ctx, route, config)
# assembled["system_prompt"], assembled["messages"], assembled["tools"]
```

#### Stage 4: LLM Inference

Sends the assembled context to the configured provider. Supports Anthropic, OpenAI, OpenRouter, and Ollama.

```python
from src.inference import run_inference

result = run_inference(assembled)
# result.assistant_texts, result.tool_calls, result.is_complete
```

#### Stage 5: Tool Execution

If the model requests tool calls, the dispatcher validates them against the agent's policy and executes them (file ops, shell commands, web search).

```python
from src.tools import dispatch_tool_call

tool_result = dispatch_tool_call(request, config, agent_id="main")
```

#### Stage 6: Reply Delivery

The reply is formatted for the target channel (WhatsApp uses `*bold*`, Slack uses `<url|text>` links) and chunked to fit message size limits.

```python
from src.delivery import deliver_reply

final = deliver_reply(ctx, payload, deliver_fn=my_send_callback)
```

### Running the Full Pipeline

```python
from src.pipeline import run_message_loop
from src.common.types import ChannelType

reply = run_message_loop(
    raw_event={"body": "What is the weather?", "from": "user-1", "to": "bot"},
    channel=ChannelType.CLI,
)
print(reply.text)
```

### Multi-Turn Conversation Simulation

```bash
echo '["Hello!", "What tools do you have?", "Search for Python best practices"]' \
  | python scripts/simulate_conversation.py --channel cli
```

### Inspecting Session History

```bash
# List sessions for the default agent
python scripts/inspect_session.py --list

# View a specific session
python scripts/inspect_session.py --session-key "agent:main:cli:dm:user-1"
```

---

## Development

### Running Tests

```bash
# Run all tests
python -m pytest tests/ -v

# Run a specific test file
python -m pytest tests/test_routing.py -v

# Run tests directly
python tests/test_normalizer.py
```

### Adding a New Tool

1. Add a handler function in `src/tools/dispatcher.py`
2. Register it in the `handlers` dict inside `_execute_tool()`
3. Add the tool name to `_enumerate_tools()` in `src/context/assembler.py`
4. Add tests in `tests/`

### Adding a New Channel Formatter

1. Add a `_format_<channel>()` function in `src/delivery/formatter.py`
2. Add the channel's message size limit in `src/delivery/dispatcher.py`
3. Add the channel to `ChannelType` in `src/common/types.py` if not present

---

## References

- [OpenClaw Repository](https://github.com/openclaw/openclaw)
- [Agent Loop Documentation](https://docs.openclaw.ai/concepts/agent-loop)
- [Session Management](https://docs.openclaw.ai/concepts/session)
- [Multi-Agent Routing](https://docs.openclaw.ai/concepts/multi-agent)

---

## License

MIT
