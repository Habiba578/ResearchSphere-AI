"""Academic research tools backed by official, free APIs."""

from __future__ import annotations

import json
import logging
import time
import urllib.parse
from typing import Any

from pydantic import ValidationError

from .schemas import DOIInput, ReferenceVerification, SearchInput, validate_source
from .state import Source
from .tools import ToolError, _http_get, clean_text

logger = logging.getLogger(__name__)


def _get_json(
    url: str,
    *,
    timeout: float,
    service: str,
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    """GET JSON with retries and optional request headers."""
    raw = _http_get(
        url,
        timeout=timeout,
        headers=headers,
    )

    try:
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as exc:
        raise ToolError(
            f"{service} returned an unreadable response: {exc}"
        ) from exc

    if not isinstance(data, dict):
        raise ToolError(
            f"{service} returned an unexpected response shape."
        )

    return data


def _validated(raw_sources: list[dict[str, Any]]) -> list[Source]:
    """Validate raw records through Pydantic, dropping unusable ones."""
    sources: list[Source] = []

    for raw in raw_sources:
        try:
            sources.append(validate_source(raw))  # type: ignore[arg-type]
        except ValidationError as exc:
            logger.warning(
                "Dropping malformed source record %r: %s",
                raw,
                exc,
            )

    return sources


def _year_from_date_parts(
    item: dict[str, Any],
) -> tuple[int | None, str]:
    """Extract year and date from a Crossref date field."""
    for key in (
        "published",
        "published-print",
        "published-online",
        "issued",
        "created",
    ):
        parts = ((item.get(key) or {}).get("date-parts") or [[]])[0]

        if parts and isinstance(parts[0], int):
            year = parts[0]
            date = "-".join(
                f"{int(part):02d}" if index else str(part)
                for index, part in enumerate(parts)
            )
            return year, date

    return None, ""


def _crossref_record(
    item: dict[str, Any],
    query: str,
) -> dict[str, Any] | None:
    """Convert one Crossref work item into a raw source dict."""
    titles = item.get("title") or []
    title = clean_text(
        str(titles[0]) if titles else "",
        limit=300,
    )

    if not title:
        return None

    authors = []

    for author in item.get("author") or []:
        name = " ".join(
            part
            for part in (
                author.get("given", ""),
                author.get("family", ""),
            )
            if part
        ).strip() or str(author.get("name", "")).strip()

        if name:
            authors.append(name)

    year, date = _year_from_date_parts(item)
    doi = str(item.get("DOI") or "").strip()

    abstract = clean_text(
        str(item.get("abstract") or ""),
        limit=1200,
    )

    venue = ""
    containers = item.get("container-title") or []

    if containers:
        venue = clean_text(
            str(containers[0]),
            limit=200,
        )

    return {
        "title": title,
        "url": str(
            item.get("URL")
            or (f"https://doi.org/{doi}" if doi else "")
        ),
        "snippet": abstract[:600],
        "abstract": abstract,
        "source_type": "crossref",
        "query": query,
        "authors": authors,
        "year": year,
        "published_date": date,
        "doi": doi,
        "venue": venue,
    }


class SemanticScholarSearchTool:
    """Academic paper search via the Semantic Scholar Graph API."""

    name = "semantic_scholar_search_tool"
    endpoint = "https://api.semanticscholar.org/graph/v1/paper/search"

    _fields = (
        "title,authors,year,publicationDate,abstract,"
        "externalIds,url,venue"
    )

    def __init__(
        self,
        timeout: float = 20.0,
        api_key: str | None = None,
    ) -> None:
        self._timeout = timeout
        self._api_key = api_key

    def search(
        self,
        query: str,
        max_results: int = 5,
    ) -> list[Source]:
        validated = SearchInput(
            query=query,
            max_results=max_results,
        )

        params = urllib.parse.urlencode(
            {
                "query": validated.query,
                "limit": validated.max_results,
                "fields": self._fields,
            }
        )

        headers = {}

        if self._api_key:
            headers["x-api-key"] = self._api_key.strip()

        data = _get_json(
            f"{self.endpoint}?{params}",
            timeout=self._timeout,
            service="Semantic Scholar",
            headers=headers or None,
        )

        return self.parse_results(data, validated.query)

    @staticmethod
    def parse_results(
        data: dict[str, Any],
        query: str,
    ) -> list[Source]:
        raw_sources: list[dict[str, Any]] = []

        for item in data.get("data") or []:
            title = clean_text(
                str(item.get("title") or ""),
                limit=300,
            )

            if not title:
                continue

            authors = [
                str(author.get("name", "")).strip()
                for author in item.get("authors") or []
                if (
                    isinstance(author, dict)
                    and str(author.get("name", "")).strip()
                )
            ]

            external = item.get("externalIds") or {}
            doi = str(external.get("DOI") or "").strip()

            abstract = clean_text(
                str(item.get("abstract") or ""),
                limit=1200,
            )

            url = str(item.get("url") or "").strip()

            if not url and doi:
                url = f"https://doi.org/{doi}"

            raw_sources.append(
                {
                    "title": title,
                    "url": url,
                    "snippet": abstract[:600],
                    "abstract": abstract,
                    "source_type": "semantic_scholar",
                    "query": query,
                    "authors": authors,
                    "year": (
                        item.get("year")
                        if isinstance(item.get("year"), int)
                        else None
                    ),
                    "published_date": str(
                        item.get("publicationDate") or ""
                    ),
                    "doi": doi,
                    "venue": clean_text(
                        str(item.get("venue") or ""),
                        limit=200,
                    ),
                }
            )

        return _validated(raw_sources)


class CrossrefSearchTool:
    """Scholarly works search via the Crossref REST API."""

    name = "crossref_search_tool"
    endpoint = "https://api.crossref.org/works"

    def __init__(self, timeout: float = 20.0) -> None:
        self._timeout = timeout

    def search(
        self,
        query: str,
        max_results: int = 5,
    ) -> list[Source]:
        validated = SearchInput(
            query=query,
            max_results=max_results,
        )

        params = urllib.parse.urlencode(
            {
                "query.bibliographic": validated.query,
                "rows": validated.max_results,
                "select": (
                    "DOI,title,author,published,issued,"
                    "abstract,URL,container-title"
                ),
            }
        )

        data = _get_json(
            f"{self.endpoint}?{params}",
            timeout=self._timeout,
            service="Crossref",
        )

        return self.parse_results(data, validated.query)

    @staticmethod
    def parse_results(
        data: dict[str, Any],
        query: str,
    ) -> list[Source]:
        items = (
            (data.get("message") or {}).get("items")
        ) or []

        raw = [
            record
            for item in items
            if (
                record := _crossref_record(item, query)
            )
        ]

        return _validated(raw)


class DOILookupTool:
    """Resolve a single DOI to its registered metadata via Crossref."""

    name = "doi_lookup_tool"
    endpoint = "https://api.crossref.org/works"

    def __init__(self, timeout: float = 20.0) -> None:
        self._timeout = timeout

    def lookup(self, doi: str) -> Source:
        """Return the source record for a DOI or raise ToolError."""
        validated = DOIInput(doi=doi)

        url = (
            f"{self.endpoint}/"
            f"{urllib.parse.quote(validated.doi, safe='')}"
        )

        try:
            data = _get_json(
                url,
                timeout=self._timeout,
                service="Crossref DOI lookup",
            )

            record = _crossref_record(
                data.get("message") or {},
                query=validated.doi,
            )

        except ToolError as crossref_error:
            try:
                record = self._lookup_via_doi_org(
                    validated.doi
                )
            except ToolError as doi_error:
                raise ToolError(
                    f"DOI {validated.doi} could not be resolved. "
                    f"Crossref: {crossref_error} "
                    f"doi.org: {doi_error}"
                ) from doi_error

        if record is None:
            raise ToolError(
                f"DOI {validated.doi} resolved "
                "but has no usable metadata."
            )

        sources = _validated([record])

        if not sources:
            raise ToolError(
                f"DOI {validated.doi} metadata failed validation."
            )

        return sources[0]

    def _lookup_via_doi_org(
        self,
        doi: str,
    ) -> dict[str, Any] | None:
        """CSL-JSON metadata from doi.org."""
        raw = _http_get(
            f"https://doi.org/{urllib.parse.quote(doi, safe='/')}",
            timeout=self._timeout,
            headers={
                "Accept": "application/vnd.citationstyles.csl+json"
            },
        )

        try:
            item = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise ToolError(
                f"doi.org returned an unreadable response: {exc}"
            ) from exc

        if not isinstance(item, dict):
            return None

        if isinstance(item.get("title"), str):
            item = {
                **item,
                "title": [item["title"]],
            }

        record = _crossref_record(item, query=doi)

        if record is not None:
            record["source_type"] = "doi"
            record["url"] = f"https://doi.org/{doi}"

        return record

    def search(
        self,
        query: str,
        max_results: int = 5,
    ) -> list[Source]:
        """SearchTool-shaped adapter for composite search."""
        return [self.lookup(query)]


class ReferenceVerificationTool:
    """Verify that a DOI reference is real and matches its claims."""

    name = "reference_verification_tool"

    def __init__(
        self,
        lookup_tool: DOILookupTool | None = None,
    ) -> None:
        self._lookup = lookup_tool or DOILookupTool()

    def verify(
        self,
        doi: str,
        *,
        expected_title: str = "",
        expected_author: str = "",
    ) -> ReferenceVerification:
        """Check DOI against optional expected title and author."""
        started = time.perf_counter()

        logger.info("DOI VERIFY START")

        try:
            validated = DOIInput(doi=doi)
        except ValueError as exc:
            elapsed = time.perf_counter() - started

            logger.info(
                "DOI VERIFY COMPLETE | status=unresolved | duration=%.2fs",
                elapsed,
            )

            return ReferenceVerification(
                doi=str(doi),
                verified=False,
                status="unresolved",
                detail=str(exc),
            )

        try:
            source = self._lookup.lookup(validated.doi)
        except ToolError as exc:
            elapsed = time.perf_counter() - started

            logger.warning(
                "DOI VERIFY FAILED | duration=%.2fs | error=%s",
                elapsed,
                exc,
            )

            return ReferenceVerification(
                doi=validated.doi,
                verified=False,
                status="unresolved",
                detail=f"DOI did not resolve: {exc}",
            )

        problems: list[str] = []

        title = str(source.get("title", ""))
        authors = list(
            source.get("authors") or []
        )  # type: ignore[arg-type]

        if (
            expected_title
            and expected_title.strip().lower() not in title.lower()
        ):
            problems.append(
                f"title mismatch: registered title is {title!r}"
            )

        if expected_author and not any(
            expected_author.strip().lower() in author.lower()
            for author in authors
        ):
            problems.append(
                f"author mismatch: registered authors are {authors}"
            )

        result = ReferenceVerification(
            doi=validated.doi,
            verified=not problems,
            status="verified" if not problems else "unverified",
            resolved_url=str(source.get("url", "")),
            matched_title=title,
            matched_authors=authors,
            year=source.get("year"),  # type: ignore[arg-type]
            detail=(
                "; ".join(problems)
                if problems
                else "DOI resolves and metadata matches."
            ),
        )

        logger.info(
            "DOI VERIFY COMPLETE | status=%s | duration=%.2fs",
            result.status,
            time.perf_counter() - started,
        )

        return result