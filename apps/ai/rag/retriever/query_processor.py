"""Query cleaning, normalization, and lightweight expansion.

This module handles the first stages of the query pipeline:
    Query Cleaning -> Query Expansion -> Metadata Extraction (hints)

It intentionally avoids calling an LLM for cheap operations (cleaning,
whitespace/punctuation normalization, synonym expansion) to keep latency low;
LLM-based query classification (intent) lives in `query_classifier.py`.
"""
from typing import List, Optional
import re

from rag.models import MetadataFilters
from utils import logger

_WHITESPACE_RE = re.compile(r"\s+")
_PUNCT_STRIP_RE = re.compile(r"[^\w\s\-\?\.\,]")

# Minimal domain synonym map for lightweight query expansion.
# Kept small and deterministic (no LLM call) for speed; can be extended.
_SYNONYMS = {
    "hr": ["human resources"],
    "pto": ["paid time off", "vacation"],
    "policy": ["policies", "guideline", "guidelines"],
    "doc": ["document"],
    "docs": ["documents"],
    "faq": ["frequently asked questions"],
}

# Simple department keyword hints for metadata extraction.
_DEPARTMENT_HINTS = [
    "hr", "human resources", "finance", "engineering", "legal", "sales",
    "marketing", "operations", "it", "security", "product", "support",
]

_DOC_TYPE_HINTS = {
    "pdf": "pdf", "spreadsheet": "xlsx", "excel": "xlsx", "presentation": "pptx",
    "slide": "pptx", "slides": "pptx", "word doc": "docx", "image": "image",
}


class QueryProcessor:
    """Cleans, normalizes, and lightly expands raw user queries."""

    def clean(self, query: str) -> str:
        """Trim, collapse whitespace, and strip unsafe characters."""
        if not query:
            return ""

        cleaned = query.strip()
        cleaned = _PUNCT_STRIP_RE.sub(" ", cleaned)
        cleaned = _WHITESPACE_RE.sub(" ", cleaned)
        return cleaned.strip()

    def expand(self, query: str) -> str:
        """Append known synonyms for domain-specific abbreviations to widen recall."""
        tokens = query.lower().split()
        expansions: List[str] = []

        for token in tokens:
            stripped = token.strip("?.,")
            if stripped in _SYNONYMS:
                expansions.extend(_SYNONYMS[stripped])

        if not expansions:
            return query

        expanded = f"{query} {' '.join(expansions)}"
        logger.info("Query expanded", original=query, expanded=expanded)
        return expanded

    @staticmethod
    def _contains_phrase(text: str, phrase: str) -> bool:
        """Whole-word/phrase match using regex word boundaries.

        Plain substring checks (`phrase in text`) incorrectly match short
        hints inside unrelated words -- e.g. the department hint "it" would
        match inside "lim**it**" or "cred**it**", silently attaching an IT
        department filter to unrelated queries and filtering out all correct
        results. Word boundaries prevent this false-positive class entirely.
        """
        pattern = r"\b" + re.escape(phrase) + r"\b"
        return re.search(pattern, text) is not None

    def extract_metadata_hints(self, query: str) -> MetadataFilters:
        """
        Heuristically extract metadata filter hints from the raw query text
        (e.g. "HR policy from last month" -> department=HR).

        This is a best-effort, zero-cost heuristic layer. It does not replace
        explicit filters passed by the client/UI, which always take precedence
        when merged (see Retriever.retrieve).
        """
        lower = query.lower()
        filters = MetadataFilters()

        departments = [d for d in _DEPARTMENT_HINTS if self._contains_phrase(lower, d)]
        if departments:
            filters.department = [d.upper() if len(d) <= 3 else d.title() for d in departments]

        doc_types = {v for k, v in _DOC_TYPE_HINTS.items() if self._contains_phrase(lower, k)}
        if doc_types:
            filters.document_type = list(doc_types)

        return filters

    def process(self, raw_query: str, expand: bool = True) -> str:
        """Full query cleaning + optional expansion pipeline."""
        cleaned = self.clean(raw_query)
        if expand:
            cleaned = self.expand(cleaned)
        return cleaned


# Global instance
query_processor = QueryProcessor()
