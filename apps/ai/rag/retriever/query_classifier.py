"""Lightweight, rule-based query intent classification.

Deliberately avoids an LLM round-trip for classification to keep search
latency low. Uses keyword/pattern heuristics to detect intent, which is
sufficient for routing/logging purposes (e.g. summarization queries may want
a larger context window; comparison queries may want more diverse chunks).
"""
import re

from rag.models import QueryIntent
from utils import logger

_SUMMARY_PATTERNS = re.compile(r"\b(summarize|summary|overview|tl;?dr|brief)\b", re.IGNORECASE)
_COMPARISON_PATTERNS = re.compile(r"\b(compare|comparison|versus|vs\.?|difference between)\b", re.IGNORECASE)
_LOOKUP_PATTERNS = re.compile(r"\b(what is|define|definition of|who is)\b", re.IGNORECASE)
_NAVIGATIONAL_PATTERNS = re.compile(r"\b(find|locate|where is|show me|link to)\b", re.IGNORECASE)
_FOLLOWUP_PATTERNS = re.compile(r"^\s*(and|also|what about|how about|ok but|but what)\b", re.IGNORECASE)


class QueryClassifier:
    """Classifies query intent using deterministic pattern matching."""

    def classify(self, query: str, has_conversation_history: bool = False) -> QueryIntent:
        """Detect the most likely intent for a query."""
        if not query or not query.strip():
            return QueryIntent.UNKNOWN

        if has_conversation_history and _FOLLOWUP_PATTERNS.search(query):
            return QueryIntent.CONVERSATIONAL

        if _SUMMARY_PATTERNS.search(query):
            return QueryIntent.SUMMARIZATION

        if _COMPARISON_PATTERNS.search(query):
            return QueryIntent.COMPARISON

        if _LOOKUP_PATTERNS.search(query):
            return QueryIntent.LOOKUP

        if _NAVIGATIONAL_PATTERNS.search(query):
            return QueryIntent.NAVIGATIONAL

        if query.strip().endswith("?"):
            return QueryIntent.FACTUAL

        return QueryIntent.FACTUAL

    def suggest_top_k_multiplier(self, intent: QueryIntent) -> float:
        """
        Suggest a multiplier on the default final_k for the retriever based on
        intent (e.g. summarization/comparison benefit from more diverse chunks).
        """
        if intent in (QueryIntent.SUMMARIZATION, QueryIntent.COMPARISON):
            return 1.5
        return 1.0


# Global instance
query_classifier = QueryClassifier()
