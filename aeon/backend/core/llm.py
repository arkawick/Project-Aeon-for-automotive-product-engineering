"""
Provider-agnostic LLM layer — Aeon is model-agnostic.

Every AI call site (design-risk agent, GraphRAG assistant, impact + co-failure
services) goes through this module, so the whole app can swap between Anthropic
(Claude) and Azure OpenAI (e.g. gpt-5-mini) with a single env var and zero code
changes. When no provider is configured, callers fall back to their own
demo-quality mock output (the mock-fallback-everywhere rule still holds).

Provider selection — LLM_PROVIDER overrides; otherwise auto-detect:
    azure      if AZURE_OPENAI_API_KEY + AZURE_OPENAI_ENDPOINT are set
    anthropic  if ANTHROPIC_API_KEY is set
    (none)     -> available() is False, callers use mock

Neutral message format (Anthropic-shaped, translated to OpenAI for Azure):
    {"role": "user"|"assistant", "content": <str> | [parts]}
    parts: {"type":"text","text":...}
           {"type":"tool_use","id":...,"name":...,"input":{...}}       (assistant)
           {"type":"tool_result","tool_use_id":...,"content":"..."}    (user)
Tool schemas are Anthropic-shaped: {"name","description","input_schema"}.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, AsyncIterator
from urllib.parse import urlsplit, urlunsplit

# ---------------------------------------------------------------------------
# Provider selection
# ---------------------------------------------------------------------------

def _azure_configured() -> bool:
    return bool(os.getenv("AZURE_OPENAI_API_KEY", "").strip()
                and os.getenv("AZURE_OPENAI_ENDPOINT", "").strip())


def _anthropic_configured() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY", "").strip())


def provider() -> str | None:
    """Active provider: 'azure' | 'anthropic' | None (mock)."""
    forced = os.getenv("LLM_PROVIDER", "").strip().lower()
    if forced == "azure":
        return "azure" if _azure_configured() else None
    if forced == "anthropic":
        return "anthropic" if _anthropic_configured() else None
    if forced in ("none", "mock", "off"):
        return None
    # auto-detect: prefer whichever key is present (Azure first)
    if _azure_configured():
        return "azure"
    if _anthropic_configured():
        return "anthropic"
    return None


def available() -> bool:
    return provider() is not None


def model_name() -> str:
    p = provider()
    if p == "azure":
        return os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-5-mini")
    if p == "anthropic":
        return os.getenv("CLAUDE_MODEL_ID", "claude-opus-4-8")
    return "mock"


def status() -> dict[str, Any]:
    return {"provider": provider() or "mock", "model": model_name(), "available": available()}

# ---------------------------------------------------------------------------
# Clients
# ---------------------------------------------------------------------------

def _anthropic_client():
    import anthropic
    return anthropic.AsyncAnthropic()  # reads ANTHROPIC_API_KEY


def _anthropic_model() -> str:
    return os.getenv("CLAUDE_MODEL_ID", "claude-opus-4-8")


def _azure_client():
    """Build a client for the configured endpoint. Handles two shapes:

    1. Standard Azure OpenAI resource (host ends with .openai.azure.com) →
       AsyncAzureOpenAI, which builds /openai/deployments/<dep>/chat/completions.
    2. Any other gateway (e.g. Azure API Management, *.azure-api.net) whose route
       already embeds the deployment path → AsyncOpenAI pointed straight at that
       base_url, with the api-version as a query param and the key as an
       `api-key` header (how APIM authenticates). Paste the endpoint up to the
       deployment segment (…/deployments/<name>); a trailing /chat/completions
       or ?query is stripped automatically, so either form works.
    """
    api_key = os.getenv("AZURE_OPENAI_API_KEY", "")
    api_version = os.getenv("AZURE_OPENAI_API_VERSION", "2024-12-01-preview")
    parts = urlsplit(os.getenv("AZURE_OPENAI_ENDPOINT", "").strip())

    path = parts.path.rstrip("/")
    if path.endswith("/chat/completions"):
        path = path[: -len("/chat/completions")]
    host = parts.netloc.lower()

    if host.endswith(".openai.azure.com") and path in ("", "/"):
        from openai import AsyncAzureOpenAI
        return AsyncAzureOpenAI(
            api_key=api_key,
            azure_endpoint=f"{parts.scheme}://{parts.netloc}",
            api_version=api_version,
        )

    # Custom gateway: base_url = scheme://host + deployment path; SDK appends
    # /chat/completions. Send both auth headers so it works regardless of which
    # the gateway checks (APIM here validates api-key).
    from openai import AsyncOpenAI
    base_url = urlunsplit((parts.scheme, parts.netloc, path, "", ""))
    return AsyncOpenAI(
        api_key=api_key or "gateway",
        base_url=base_url,
        default_query={"api-version": api_version},
        default_headers={"api-key": api_key},
    )


def _azure_deployment() -> str:
    return os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-5-mini")


def _azure_max_tokens(max_tokens: int) -> int:
    # gpt-5 reasoning models spend part of the budget on reasoning tokens, so
    # give them headroom or the visible answer can come back empty.
    return max(max_tokens, 2048)

# ---------------------------------------------------------------------------
# Message / tool translation (neutral -> OpenAI)
# ---------------------------------------------------------------------------

def _to_openai_messages(messages: list[dict], system: str | None) -> list[dict]:
    out: list[dict] = []
    if system:
        out.append({"role": "system", "content": system})
    for m in messages:
        role, content = m["role"], m["content"]
        if isinstance(content, str):
            out.append({"role": role, "content": content})
            continue
        if role == "assistant":
            texts = [p["text"] for p in content if p.get("type") == "text"]
            tool_uses = [p for p in content if p.get("type") == "tool_use"]
            msg: dict[str, Any] = {"role": "assistant", "content": "\n".join(texts) or None}
            if tool_uses:
                msg["tool_calls"] = [{
                    "id": p["id"], "type": "function",
                    "function": {"name": p["name"], "arguments": json.dumps(p.get("input", {}))},
                } for p in tool_uses]
            out.append(msg)
        else:  # user — may carry text and/or tool_result parts
            texts = [p["text"] for p in content if p.get("type") == "text"]
            if texts:
                out.append({"role": "user", "content": "\n".join(texts)})
            for tr in [p for p in content if p.get("type") == "tool_result"]:
                out.append({"role": "tool", "tool_call_id": tr["tool_use_id"],
                            "content": tr["content"]})
    return out


def _to_openai_tools(tools: list[dict] | None) -> list[dict]:
    return [{
        "type": "function",
        "function": {
            "name": t["name"],
            "description": t.get("description", ""),
            "parameters": t.get("input_schema", {"type": "object", "properties": {}}),
        },
    } for t in (tools or [])]


def _wordsplit(text: str) -> list[str]:
    """Split into word-sized chunks (trailing space kept) for delta events."""
    return [w + " " for w in text.split(" ")] if text else []

# ---------------------------------------------------------------------------
# Public API: text completion + streaming
# ---------------------------------------------------------------------------

async def complete(messages: list[dict], system: str | None = None, max_tokens: int = 1024) -> str:
    """Single non-streaming completion → text. Empty string if no provider."""
    p = provider()
    if p == "anthropic":
        client = _anthropic_client()
        kwargs: dict[str, Any] = {"model": _anthropic_model(), "max_tokens": max_tokens,
                                  "messages": messages}
        if system:
            kwargs["system"] = system
        msg = await client.messages.create(**kwargs)
        return "".join(b.text for b in msg.content if hasattr(b, "text"))
    if p == "azure":
        client = _azure_client()
        resp = await client.chat.completions.create(
            model=_azure_deployment(),
            messages=_to_openai_messages(messages, system),
            max_completion_tokens=_azure_max_tokens(max_tokens),
        )
        return resp.choices[0].message.content or ""
    return ""


async def stream_text(messages: list[dict], system: str | None = None,
                      max_tokens: int = 1024) -> AsyncIterator[str]:
    """Stream answer text chunk-by-chunk. Yields nothing if no provider."""
    p = provider()
    if p == "anthropic":
        client = _anthropic_client()
        kwargs: dict[str, Any] = {"model": _anthropic_model(), "max_tokens": max_tokens,
                                  "messages": messages}
        if system:
            kwargs["system"] = system
        async with client.messages.stream(**kwargs) as stream:
            async for text in stream.text_stream:
                if text:
                    yield text
    elif p == "azure":
        client = _azure_client()
        oai_messages = _to_openai_messages(messages, system)
        try:
            stream = await client.chat.completions.create(
                model=_azure_deployment(),
                messages=oai_messages,
                max_completion_tokens=_azure_max_tokens(max_tokens),
                stream=True,
            )
            async for chunk in stream:
                if chunk.choices and chunk.choices[0].delta and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content
        except Exception:
            # Gateway may not pass SSE through — fall back to one-shot completion.
            resp = await client.chat.completions.create(
                model=_azure_deployment(),
                messages=oai_messages,
                max_completion_tokens=_azure_max_tokens(max_tokens),
            )
            text = resp.choices[0].message.content or ""
            for chunk in _wordsplit(text):
                yield chunk

# ---------------------------------------------------------------------------
# Public API: tool-calling turn (for the LangGraph agent)
# ---------------------------------------------------------------------------

@dataclass
class ToolCall:
    id: str
    name: str
    input: dict


@dataclass
class LLMTurn:
    text: str
    text_chunks: list[str]
    tool_calls: list[ToolCall]
    stop_reason: str            # "tool_use" | "end_turn"
    assistant_message: dict     # neutral assistant message to append to history


async def run_turn(messages: list[dict], system: str, tools: list[dict],
                   max_tokens: int = 4096) -> LLMTurn:
    """One agent turn with tool-calling. Returns a normalized LLMTurn whose
    assistant_message is neutral-format so it can be appended and replayed to
    either provider on the next iteration."""
    p = provider()
    if p == "anthropic":
        client = _anthropic_client()
        chunks: list[str] = []
        async with client.messages.stream(
            model=_anthropic_model(), max_tokens=max_tokens, system=system,
            tools=tools, messages=messages,
        ) as stream:
            async for text in stream.text_stream:
                if text:
                    chunks.append(text)
            resp = await stream.get_final_message()
        parts: list[dict] = []
        tool_calls: list[ToolCall] = []
        for b in resp.content:
            if b.type == "text":
                parts.append({"type": "text", "text": b.text})
            elif b.type == "tool_use":
                parts.append({"type": "tool_use", "id": b.id, "name": b.name, "input": b.input})
                tool_calls.append(ToolCall(b.id, b.name, b.input))
        text = "".join(pt["text"] for pt in parts if pt["type"] == "text")
        stop = "tool_use" if resp.stop_reason == "tool_use" else "end_turn"
        return LLMTurn(text, chunks or _wordsplit(text), tool_calls, stop,
                       {"role": "assistant", "content": parts or [{"type": "text", "text": ""}]})

    if p == "azure":
        client = _azure_client()
        resp = await client.chat.completions.create(
            model=_azure_deployment(),
            messages=_to_openai_messages(messages, system),
            tools=_to_openai_tools(tools),
            tool_choice="auto",
            max_completion_tokens=_azure_max_tokens(max_tokens),
        )
        choice = resp.choices[0]
        m = choice.message
        text = m.content or ""
        parts = []
        if text:
            parts.append({"type": "text", "text": text})
        tool_calls = []
        for tc in (m.tool_calls or []):
            try:
                args = json.loads(tc.function.arguments or "{}")
            except (json.JSONDecodeError, TypeError):
                args = {}
            parts.append({"type": "tool_use", "id": tc.id, "name": tc.function.name, "input": args})
            tool_calls.append(ToolCall(tc.id, tc.function.name, args))
        stop = "tool_use" if (tool_calls or choice.finish_reason == "tool_calls") else "end_turn"
        return LLMTurn(text, _wordsplit(text), tool_calls, stop,
                       {"role": "assistant", "content": parts or [{"type": "text", "text": ""}]})

    raise RuntimeError("No LLM provider configured")
