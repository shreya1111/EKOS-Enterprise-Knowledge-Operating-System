"""Generates structured citations from retrieved chunks and detects which
citation indices ([1], [2], ...) were actually referenced in the LLM's answer.
"""
from typing import List, Set
import re

from rag.models import SearchResultItem, Citation

_CITATION_REF_RE = re.compile(r"\[(\d+)\]")

# Cap excerpt length so citation payloads stay small in API responses/streams.
_MAX_EXCERPT_CHARS = 320


class CitationEngine:
    """Builds `Citation` objects from search results and extracts referenced indices."""

    def build_citations(self, results: List[SearchResultItem]) -> List[Citation]:
        """Build a numbered citation for every context chunk (1-indexed, matching the prompt)."""
        citations: List[Citation] = []

        for idx, result in enumerate(results, start=1):
            excerpt = result.chunk_text.strip()
            if len(excerpt) > _MAX_EXCERPT_CHARS:
                excerpt = excerpt[:_MAX_EXCERPT_CHARS].rsplit(" ", 1)[0] + "..."

            citations.append(
                Citation(
                    citation_index=idx,
                    document_id=result.document_id,
                    document_title=result.document_title,
                    document_filename=result.document_filename,
                    chunk_id=result.chunk_id,
                    page_number=result.page_number,
                    section=result.section,
                    similarity_score=round(result.final_score, 4),
                    excerpt=excerpt,
                    document_link=result.document_link,
                )
            )

        return citations

    def extract_referenced_indices(self, answer_text: str) -> Set[int]:
        """Parse the LLM's answer for [n] style references."""
        return {int(m) for m in _CITATION_REF_RE.findall(answer_text)}

    def filter_used_citations(self, answer_text: str, citations: List[Citation]) -> List[Citation]:
        """
        Return only the citations that were actually referenced in the answer text.

        Falls back to returning all citations if the model didn't emit any
        [n] markers (better to over-cite than under-cite for enterprise trust).
        """
        referenced = self.extract_referenced_indices(answer_text)

        if not referenced:
            return citations

        return [c for c in citations if c.citation_index in referenced]

    def highlight_excerpt(self, chunk_text: str, query_terms: List[str]) -> str:
        """
        Wrap matched query terms in `**term**` markdown-style highlighting
        within a chunk excerpt, for display in the citation/source viewer panel.
        """
        highlighted = chunk_text

        for term in sorted(set(t for t in query_terms if t), key=len, reverse=True):
            if not term.strip():
                continue
            pattern = re.compile(re.escape(term), re.IGNORECASE)
            highlighted = pattern.sub(lambda m: f"**{m.group(0)}**", highlighted)

        return highlighted


# Global instance
citation_engine = CitationEngine()
