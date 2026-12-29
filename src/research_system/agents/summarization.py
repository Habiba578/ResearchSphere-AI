
"""Summarization Agent: turns findings into a structured report."""

from __future__ import annotations

import re

from ..llm import TextGenerator, build_prompt
from ..state import ResearchState, Source
from ..tools import compact_sources_for_prompt, format_citations


_SYSTEM = (
    "You are a professional report writer. Write clear, structured "
    "Markdown. Each source has an explicit ID such as SOURCE_1. "
    "Cite claims using the exact source ID in square brackets, "
    "such as [SOURCE_1]. Copy IDs exactly from the supplied source "
    "records. Never invent or guess source IDs. Never use numeric "
    "citations such as [1]. Never invent references."
)

_STRUCTURE = (
    "Write a structured Markdown research report with these sections: "
    "a level-1 title, '## Executive Summary', '## Key Findings' "
    "(bulleted, each evidence-based point cited with exact source IDs), "
    "'## Analysis' (compare findings across sources: where they "
    "agree, where they differ, and why), '## Limitations and "
    "Research Gaps' (what the collected sources do not cover), "
    "'## Conclusion', and '## References'. Use source IDs exactly "
    "as provided, for example [SOURCE_1]. Do not convert them to "
    "numeric citations yourself. Use only the provided sources; "
    "never invent references, authors, DOIs, or statistics."
)


def _report_sources(
    sources: list[Source],
    abstract_limit: int = 500,
) -> list[dict]:
    """Build a compact source payload while preserving source IDs."""
    compact_sources = compact_sources_for_prompt(
        sources,
        abstract_limit=abstract_limit,
    )

    return [
        {
            "source_id": source.get("source_id", ""),
            "title": source.get("title", ""),
            "authors": (source.get("authors") or [])[:3],
            "year": source.get("year"),
            "text": source.get("text", ""),
        }
        for source in compact_sources
    ]


def _source_id_map(sources: list[Source]) -> dict[str, int]:
    """Map stable source IDs to their canonical reference numbers."""
    mapping: dict[str, int] = {}

    for index, source in enumerate(sources, start=1):
        source_id = str(
            source.get("source_id") or f"SOURCE_{index}"
        ).strip()

        mapping[source_id] = index

    return mapping


def find_invalid_source_ids(
    report: str,
    sources: list[Source],
) -> list[str]:
    """Find source IDs that do not exist in the supplied source list."""
    body = re.split(
        r"(?m)^##\s+References\s*$",
        report,
        maxsplit=1,
    )[0]

    valid_ids = _source_id_map(sources)

    found_ids = re.findall(
        r"\[(SOURCE_[A-Za-z0-9_-]+)\]",
        body,
    )

    return sorted({
        source_id
        for source_id in found_ids
        if source_id not in valid_ids
    })


def convert_source_ids_to_numeric(
    report: str,
    sources: list[Source],
) -> str:
    """Convert valid source IDs into canonical numeric citations."""
    valid_ids = _source_id_map(sources)

    def replace_group(match: re.Match) -> str:
        source_ids = re.findall(
            r"SOURCE_[A-Za-z0-9_-]+",
            match.group(1),
        )

        # Keep the original citation unchanged if any ID is unknown.
        if not source_ids or any(
            source_id not in valid_ids
            for source_id in source_ids
        ):
            return match.group(0)

        numbers = [
            str(valid_ids[source_id])
            for source_id in source_ids
        ]

        return "[" + ", ".join(numbers) + "]"

    return re.sub(
        r"\[((?:SOURCE_[A-Za-z0-9_-]+)"
        r"(?:\s*,\s*SOURCE_[A-Za-z0-9_-]+)*)\]",
        replace_group,
        report,
    )


def convert_numeric_to_source_ids(
    report: str,
    sources: list[Source],
) -> str:
    """Convert numeric citations in an earlier draft into source IDs."""

    def replace_group(match: re.Match) -> str:
        numbers = re.findall(r"\d+", match.group(1))
        converted = []

        for number_text in numbers:
            number = int(number_text)

            if 1 <= number <= len(sources):
                converted.append(f"SOURCE_{number}")
            else:
                converted.append(f"[{number}]")

        return "[" + ", ".join(converted) + "]"

    parts = re.split(
        r"(?m)^(##\s+References\s*)$",
        report,
        maxsplit=1,
    )

    body = parts[0]

    converted_body = re.sub(
        r"\[(\d+(?:\s*,\s*\d+)*)\]",
        replace_group,
        body,
    )

    if len(parts) >= 3:
        return converted_body + parts[1] + parts[2]

    return converted_body


def find_invalid_citations(
    report: str,
    sources: list[Source],
) -> list[int]:
    """Find numeric inline citation numbers outside the source range."""
    body = re.split(
        r"(?m)^##\s+References\s*$",
        report,
        maxsplit=1,
    )[0]

    invalid: set[int] = set()

    for match in re.finditer(
        r"\[(\d+(?:\s*,\s*\d+)*)\]",
        body,
    ):
        for number in re.findall(r"\d+", match.group(1)):
            citation_number = int(number)

            if not 1 <= citation_number <= len(sources):
                invalid.add(citation_number)

    return sorted(invalid)


def ensure_references(
    report: str,
    sources: list[Source],
) -> str:
    """Convert IDs, validate citations, and append canonical references."""
    body = re.split(
        r"(?m)^##\s+References\s*$",
        report,
        maxsplit=1,
    )[0].rstrip()

    invalid_source_ids = find_invalid_source_ids(body, sources)

    body = convert_source_ids_to_numeric(body, sources)

    invalid_numbers = find_invalid_citations(body, sources)

    warnings = []

    if invalid_source_ids:
        invalid_text = ", ".join(
            f"[{source_id}]"
            for source_id in invalid_source_ids
        )
        warnings.append(
            "**Warning:** These source IDs do not match the "
            f"available source list: {invalid_text}. "
            "Please review these citations manually."
        )

    if invalid_numbers:
        invalid_text = ", ".join(
            f"[{number}]"
            for number in invalid_numbers
        )
        warnings.append(
            "**Warning:** These numeric citation numbers do not "
            f"match the available source list: {invalid_text}. "
            "No automatic renumbering was performed."
        )

    if warnings:
        body += (
            "\n\n## Citation Validation\n\n"
            + "\n\n".join(warnings)
        )

    return (
        f"{body}\n\n"
        f"## References\n\n"
        f"{format_citations(sources)}\n"
    )


class SummarizationAgent:
    """Drafts and revises the research report."""

    def __init__(self, llm: TextGenerator) -> None:
        self._llm = llm

    def draft(self, state: ResearchState) -> str:
        sources = state.get("sources", [])

        prompt = build_prompt(
            "draft_report",
            _STRUCTURE,
            {
                "topic": state["topic"],
                "findings": state.get("findings", "")[:2200],
                "sources": _report_sources(
                    sources,
                    abstract_limit=500,
                ),
            },
        )

        report = self._llm.complete(_SYSTEM, prompt).strip()

        return ensure_references(report, sources)

    def revise(self, state: ResearchState) -> str:
        sources = state.get("sources", [])

        previous_draft = convert_numeric_to_source_ids(
            state.get("draft_report", "")[:3000],
            sources,
        )

        prompt = build_prompt(
            "revise_report",
            _STRUCTURE
            + " Revise the previous draft so that it directly addresses "
            "the reviewer feedback in the payload, and include a short "
            "'## Revision Note' section (before '## References') "
            "explaining what changed. Continue using exact SOURCE IDs "
            "for all inline citations.",
            {
                "topic": state["topic"],
                "findings": state.get("findings", "")[:1500],
                "sources": _report_sources(
                    sources,
                    abstract_limit=400,
                ),
                "previous_draft": previous_draft,
                "human_feedback": state.get("human_feedback", ""),
            },
        )

        report = self._llm.complete(_SYSTEM, prompt).strip()

        return ensure_references(report, sources)

    # -- LangGraph nodes -------------------------------------------------

    def run_draft(self, state: ResearchState) -> dict:
        report = self.draft(state)

        if not report.strip():
            raise RuntimeError(
                "Summarization Agent produced an empty draft."
            )

        agent_status = dict(state.get("agent_status") or {})
        agent_status["summarization"] = "complete"

        return {
            "draft_report": report,
            "summary": report,
            "status": "draft_ready",
            "agent_status": agent_status,
            "approval_status": "pending",
            "failed_step": "",
            "activity_log": [
                "Summarization Agent produced a draft report."
            ],
        }

    def run_revise(self, state: ResearchState) -> dict:
        report = self.revise(state)
        revision = state.get("revision_count", 0) + 1

        if not report.strip():
            raise RuntimeError(
                "Summarization Agent produced an empty revision."
            )

        return {
            "draft_report": report,
            "summary": report,
            "human_decision": None,
            "approval_status": "pending",
            "failed_step": "",
            "revision_count": revision,
            "status": "draft_revised",
            "activity_log": [
                f"Summarization Agent revised the draft "
                f"(revision {revision}) using reviewer feedback."
            ],
        }
