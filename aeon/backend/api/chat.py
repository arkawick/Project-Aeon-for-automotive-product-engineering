"""
Aeon Assistant — conversational chat over failure memory.

Multi-turn: history is kept server-side per session_id (in-memory, demo
scale). Every user turn triggers a two-stage memory recall whose matches are
injected as context, so answers cite record ids. Streams tokens via SSE.

Mock mode (no ANTHROPIC_API_KEY): composes a deterministic answer from the
actual recall results — ChromaDB works without any API key, so even the mock
chat cites real records.
"""
import json
import os
from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from typing import Any

import anthropic

from services.rerank import recall
from services.graphrag import build_graph_context

router = APIRouter(prefix="/chat", tags=["chat"])

MODEL_ID = os.getenv("CLAUDE_MODEL_ID", "claude-opus-4-8")
MAX_TURNS = 20  # cap history per session

# session_id -> list[{"role", "content"}]  (in-memory, cleared on restart)
SESSIONS: dict[str, list[dict]] = {}

SYSTEM_PROMPT = """\
You are Aeon Assistant, a design-reliability copilot for automotive thermal
management and powertrain engineering. You answer questions using the context
provided below each question, which has two layers:
1. FAILURE MEMORY MATCHES — records semantically similar to the question.
2. GRAPH KNOWLEDGE — multi-hop expansion from those matches through the
   failure graph: all known failure modes on the affected components, proven
   mitigations with reuse counts, sibling records on other platforms
   (recurrence signal), and downstream components.
Use the graph layer to answer structural questions (recurrence, propagation,
what else fails on this part) that the matches alone can't.

Rules:
- Cite record ids explicitly when you use them (e.g. "per wf_seed_004 ...").
- Use probabilistic language — pattern analysis, not diagnosis.
- If memory has nothing relevant, say so plainly instead of inventing history.
- Keep answers concise: a short paragraph, plus bullets only when listing
  failure modes or recommendations.
"""


def _memory_block(matches: list[dict]) -> str:
    if not matches:
        return "(no relevant records found in failure memory for this question)"
    lines = ["FAILURE MEMORY MATCHES for the latest question:"]
    for m in matches:
        meta = m.get("metadata", {})
        lines.append(
            f"- [{m['id']}] sim={int(m.get('similarity', 0) * 100)}% "
            f"component={meta.get('component', '?')} platform={meta.get('platform', '?')}\n"
            f"  root_cause: {meta.get('root_cause', '')[:200]}\n"
            f"  fix: {meta.get('corrective_action', '')[:200]}"
        )
    return "\n".join(lines)


def _graph_summary_lines(entities: dict | None) -> list[str]:
    if not entities:
        return []
    lines = []
    modes = entities.get("failure_modes", [])
    if modes:
        lines.append("From the failure graph (multi-hop):")
        for fm in modes[:4]:
            lines.append(f"• known mode **{fm['mode']}** ({fm['count']} record(s))")
    if entities.get("related_records"):
        lines.append(f"• related records via graph: {', '.join(entities['related_records'][:5])}")
    if entities.get("downstream"):
        lines.append(f"• propagates downstream to: {', '.join(entities['downstream'][:8])}")
    return lines


def _mock_answer(message: str, matches: list[dict]) -> str:
    if not matches:
        return (
            "I searched failure memory but found no records relevant to that question. "
            "Try mentioning a component (e.g. coolant pump, radiator, EGR cooler) or a symptom — "
            "or ingest more data on the Data Sources page. (mock mode — no API key)"
        )
    parts = [f"Based on failure memory, here's what history says ({len(matches)} relevant record(s)):", ""]
    for m in matches:
        meta = m.get("metadata", {})
        parts.append(
            f"• **{m['id']}** ({int(m.get('similarity', 0) * 100)}% match, "
            f"{meta.get('component', '?')} on {meta.get('platform', '?')}): "
            f"{meta.get('root_cause', 'no root cause recorded')[:180]}"
        )
        if meta.get("corrective_action"):
            parts.append(f"  ↳ past fix: {meta['corrective_action'][:160]}")
    parts.append("")
    parts.append(
        "Treat these as hypotheses from pattern analysis, not a diagnosis. "
        "(mock mode — set ANTHROPIC_API_KEY for live reasoning)"
    )
    return "\n".join(parts)


@router.get("/stream")
async def chat_stream(message: str, session_id: str = "default"):
    """SSE: recall → stream answer tokens → done event with cited sources."""

    async def event_generator():
        history = SESSIONS.setdefault(session_id, [])

        matches = await recall(message, top_k=3)
        graph = await build_graph_context(matches, message)
        sources = [
            {"id": m["id"], "similarity": m.get("similarity", 0),
             "component": m.get("metadata", {}).get("component", "")}
            for m in matches
        ]
        yield f"data: {json.dumps({'type': 'sources', 'sources': sources, 'graph': graph['entities']})}\n\n"

        user_content = f"{message}\n\n---\n{_memory_block(matches)}"
        if graph["text"]:
            user_content += f"\n\n{graph['text']}"
        answer = ""

        if not os.getenv("ANTHROPIC_API_KEY", "").strip():
            answer = _mock_answer(message, matches)
            graph_lines = _graph_summary_lines(graph["entities"])
            if graph_lines:
                answer += "\n\n" + "\n".join(graph_lines)
            for word in answer.split(" "):
                yield f"data: {json.dumps({'type': 'text_delta', 'text': word + ' '})}\n\n"
        else:
            try:
                client = anthropic.AsyncAnthropic()
                async with client.messages.stream(
                    model=MODEL_ID,
                    max_tokens=1024,
                    system=SYSTEM_PROMPT,
                    messages=history + [{"role": "user", "content": user_content}],
                ) as stream:
                    async for text in stream.text_stream:
                        if text:
                            answer += text
                            yield f"data: {json.dumps({'type': 'text_delta', 'text': text})}\n\n"
            except Exception as exc:
                answer = _mock_answer(message, matches)
                yield f"data: {json.dumps({'type': 'text_delta', 'text': answer})}\n\n"
                yield f"data: {json.dumps({'type': 'error', 'message': str(exc)[:200]})}\n\n"

        # Persist the turn (history holds the bare question, not the memory block,
        # so recall context never compounds across turns)
        history.append({"role": "user", "content": message})
        history.append({"role": "assistant", "content": answer})
        del history[:-MAX_TURNS * 2]

        yield f"data: {json.dumps({'type': 'done'})}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/reset")
async def reset_session(session_id: str = "default") -> dict[str, Any]:
    SESSIONS.pop(session_id, None)
    return {"reset": True}
