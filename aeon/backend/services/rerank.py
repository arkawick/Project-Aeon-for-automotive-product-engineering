"""
Two-stage retrieval for failure memory.

Stage 1: ChromaDB vector recall of a wide candidate set (RECALL_K).
Stage 2: weighted re-rank blending cosine similarity with domain-field
agreement (component / subsystem / platform / failure mode) and recency,
plus an optional fix-evidence filter so only records with a concrete
corrective action feed recommendations.

Pattern adopted from a production ticket-RCA system: pure vector similarity
finds "reads the same"; field agreement confirms "is the same kind of
problem". The blend beats either alone.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from core.instances import chroma

RECALL_K = 10  # wide vector recall before re-rank

# Weights sum to 1.0 — vector similarity dominates, fields confirm.
WEIGHTS = {
    "vector":       0.60,
    "component":    0.15,
    "failure_mode": 0.10,
    "subsystem":    0.05,
    "platform":     0.05,
    "recency":      0.05,
}


def _tokenize(s: str) -> set[str]:
    return set(re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).split()) - {""}


def _jaccard(a: str, b: str) -> float:
    ta, tb = _tokenize(a), _tokenize(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _soft_eq(a: str, b: str) -> float:
    """Exact match → 1.0; otherwise weak fuzzy token overlap."""
    a, b = (a or "").strip().lower(), (b or "").strip().lower()
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    return _jaccard(a, b) * 0.6


def _recency(created_at: str) -> float:
    """Recent failures matter more: ≤90 days → 1.0, ≤1 year → 0.5, older → 0.2."""
    if not created_at:
        return 0.0
    try:
        ts = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
        days = (datetime.now(timezone.utc) - ts).days
    except ValueError:
        return 0.0
    if days <= 90:
        return 1.0
    if days <= 365:
        return 0.5
    return 0.2


def has_fix_evidence(meta: dict) -> bool:
    """A record contributes to recommendations only with a concrete fix."""
    return bool((meta.get("corrective_action") or "").strip())


def rerank_hits(hits: list[dict], query_text: str, context: dict | None = None) -> list[dict]:
    """Re-score chroma hits in place-order by the blended score (descending).

    context may carry any of: component, subsystem, platform, failure_mode.
    Without context, field weights fold into text-overlap evidence so scores
    stay comparable.
    """
    context = context or {}
    scored = []
    for h in hits:
        meta = h.get("metadata", {})
        vector_sim = float(h.get("similarity", 0.0))

        field_scores = {
            "component":    _soft_eq(context.get("component", ""),    meta.get("component", "")),
            "failure_mode": _soft_eq(context.get("failure_mode", ""), meta.get("failure_mode", "")),
            "subsystem":    _soft_eq(context.get("subsystem", ""),    meta.get("subsystem", "")),
            "platform":     _soft_eq(context.get("platform", ""),     meta.get("platform", "")),
        }
        # Fields absent from the query context shouldn't penalize a hit:
        # redistribute their weight onto text overlap with the stored document.
        doc_overlap = _jaccard(query_text, h.get("document", ""))
        score = WEIGHTS["vector"] * vector_sim + WEIGHTS["recency"] * _recency(meta.get("created_at", ""))
        reasons = []
        for field, w in (("component", WEIGHTS["component"]), ("failure_mode", WEIGHTS["failure_mode"]),
                         ("subsystem", WEIGHTS["subsystem"]), ("platform", WEIGHTS["platform"])):
            if context.get(field):
                score += w * field_scores[field]
                if field_scores[field] >= 0.99:
                    reasons.append(f"same {field}")
            else:
                score += w * doc_overlap

        if vector_sim >= 0.6:
            reasons.insert(0, f"{int(vector_sim * 100)}% semantic")

        scored.append({
            **h,
            "similarity": round(min(score, 1.0), 4),   # blended — what the UI shows
            "vector_similarity": round(vector_sim, 4),  # raw cosine, kept for transparency
            "match_reasons": reasons,
        })

    scored.sort(key=lambda x: -x["similarity"])
    return scored


async def recall(
    query_text: str,
    context: dict | None = None,
    top_k: int = 3,
    require_fix_evidence: bool = False,
    return_meta: bool = False,
) -> Any:
    """Two-stage retrieval: wide vector recall → weighted re-rank → top_k.

    With return_meta=True, returns (hits, meta) where meta reports which
    filter tier was actually used — callers surface this instead of silently
    degrading (pattern from the reference RCA system's two-tier filtering).
    """
    meta = {"recalled": 0, "used_fallback": False, "filter_message": ""}
    hits = await chroma.search_similar(query_text, top_k=RECALL_K)
    meta["recalled"] = len(hits)
    if not hits:
        return ([], meta) if return_meta else []

    if require_fix_evidence:
        with_fix = [h for h in hits if has_fix_evidence(h.get("metadata", {}))]
        if with_fix:
            meta["filter_message"] = f"{len(with_fix)}/{len(hits)} candidates carry a corrective action"
            hits = with_fix
        else:
            # Graceful but announced: better a fix-less match than silence,
            # and the caller should say so.
            meta["used_fallback"] = True
            meta["filter_message"] = "no candidate has a recorded corrective action — showing unfixed records"

    ranked = rerank_hits(hits, query_text, context)[:top_k]
    return (ranked, meta) if return_meta else ranked
