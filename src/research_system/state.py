"""Custom shared state schema for the multi-agent workflow.

The state is a ``TypedDict`` that every agent reads from and writes
partial updates to. Two fields use reducers so that updates from
different nodes merge instead of overwriting each other:

* ``sources`` — merged with de-duplication (by URL, falling back to
  title), so a revision round that re-runs research cannot create
  duplicate references.
* ``activity_log`` — append-only, giving the UI and the tests a
  readable trace of which agent did what, in order.
"""

from __future__ import annotations

import operator
from typing import Annotated, Literal, TypedDict

# The supervisor stores its routing decision in ``next_step``; the
# conditional edge after the supervisor node reads exactly this value.
NextStep = Literal[
    "plan_research",
    "tool_approval",
    "research",
    "summarize",
    "human_review",
    "revise",
    "finalize",
]

HumanDecision = Literal["approve", "reject"]


class Source(TypedDict, total=False):
    """One collected source that a report can cite.

    Academic tools also fill ``authors``, ``year``,
    ``published_date``, ``doi``, ``abstract`` and ``venue`` when the
    API provides them. Records are validated through
    ``schemas.SourceModel`` before entering the state.
    """

    title: str
    url: str
    snippet: str
    source_type: str  # web/wikipedia/arxiv/semantic_scholar/crossref
    query: str
    authors: list[str]
    year: int
    published_date: str
    doi: str
    abstract: str
    venue: str
    verification_status: str  # verified/unverified/unresolved/not_checked
    verification_detail: str


def _source_key(source: Source) -> str:
    """Identity of a source for de-duplication: DOI first, then URL/title."""
    doi = (source.get("doi") or "").strip().lower()
    if doi:
        return f"doi:{doi}"
    return (source.get("url") or source.get("title") or "").strip().lower()


def merge_sources(existing: list[Source] | None, new: list[Source] | None) -> list[Source]:
    """Reducer: append new sources, enriching duplicates in place.

    A later update for an already-known source (same DOI/URL) merges
    its fields into the stored record instead of creating a duplicate
    reference — this is how DOI-verification results enrich sources
    that are already in the state.
    """
    merged: list[Source] = [dict(s) for s in (existing or [])]  # type: ignore[misc]
    index_by_key = {_source_key(s): i for i, s in enumerate(merged)}
    for source in new or []:
        key = _source_key(source)
        if key and key in index_by_key:
            existing = merged[index_by_key[key]]
            for field, value in source.items():
                if value in ("", [], None):
                    continue
                # Verification results always refresh; other fields
                # only fill gaps so the first record stays canonical.
                if field.startswith("verification_") or not existing.get(field):
                    existing[field] = value  # type: ignore[literal-required]
            continue
        if key:
            index_by_key[key] = len(merged)
        merged.append(dict(source))  # type: ignore[arg-type]
    return merged


class ResearchState(TypedDict, total=False):
    """Shared state passed between Supervisor, Research and Summarization agents."""

    # Input
    topic: str
    instructions: str
    max_revisions: int
    max_retries: int

    # Research agent output
    research_questions: list[str]
    search_results: list[Source]
    sources: Annotated[list[Source], merge_sources]
    findings: str
    verification_summary: dict[str, int]

    # Summarization agent output
    summary: str
    draft_report: str
    final_report: str

    # Supervisor / workflow control
    status: str
    next_step: NextStep
    revision_count: int
    agent_status: dict[str, str]
    failed_step: str
    retry_counts: dict[str, int]

    # Human-in-the-loop: approval BEFORE critical tool execution
    planned_tools: list[dict]
    tool_approval_status: str  # pending / approved / rejected
    tool_approval_feedback: str

    # Human-in-the-loop: draft report approval
    human_decision: HumanDecision | None
    human_feedback: str
    approval_status: str  # pending / approved / rejected / finalised

    # Workflow metadata (provider, model, timestamps, ...)
    metadata: dict[str, str]

    # Observability
    activity_log: Annotated[list[str], operator.add]
    errors: Annotated[list[str], operator.add]


def initial_state(
    topic: str,
    max_revisions: int = 2,
    *,
    instructions: str = "",
    max_retries: int = 1,
    metadata: dict[str, str] | None = None,
) -> ResearchState:
    """Build the starting state for a new research run."""
    cleaned = topic.strip()
    if not cleaned:
        raise ValueError("Research topic must not be empty.")
    return ResearchState(
        topic=cleaned,
        instructions=instructions.strip(),
        max_revisions=max_revisions,
        max_retries=max(0, max_retries),
        research_questions=[],
        search_results=[],
        sources=[],
        findings="",
        verification_summary={},
        summary="",
        draft_report="",
        final_report="",
        planned_tools=[],
        tool_approval_status="pending",
        tool_approval_feedback="",
        status="started",
        next_step="plan_research",
        revision_count=0,
        agent_status={"supervisor": "active"},
        failed_step="",
        retry_counts={},
        human_decision=None,
        human_feedback="",
        approval_status="pending",
        metadata=dict(metadata or {}),
        activity_log=[f"Run started for topic: {cleaned}"],
        errors=[],
    )
