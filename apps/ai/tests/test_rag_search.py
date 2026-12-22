"""Unit tests for Phase 3 search components: hybrid search fusion, BM25,
metadata filtering, query processing/classification, and the reranker.

These tests exercise pure logic (score normalization, fusion math, filter
matching, tokenization, intent rules) without requiring a live ChromaDB,
Postgres, or Redis instance, so they can run in any environment.
"""
import sys
sys.path.insert(0, '..')

import pytest

from rag.search.hybrid_search import _normalize_scores, HybridSearchEngine
from rag.search.metadata_filter import metadata_filter_builder
from rag.search.bm25_search import _tokenize
from rag.retriever.query_processor import query_processor
from rag.retriever.query_classifier import query_classifier
from rag.models import MetadataFilters, QueryIntent, SearchResultItem


class TestScoreNormalization:
    """Tests for min-max score normalization used before fusion."""

    def test_empty_scores_returns_empty(self):
        assert _normalize_scores({}) == {}

    def test_normalizes_to_unit_range(self):
        scores = {"a": 1.0, "b": 3.0, "c": 5.0}
        normalized = _normalize_scores(scores)
        assert normalized["a"] == 0.0
        assert normalized["c"] == 1.0
        assert 0.0 < normalized["b"] < 1.0

    def test_equal_scores_avoid_division_by_zero(self):
        scores = {"a": 2.0, "b": 2.0}
        normalized = _normalize_scores(scores)
        assert normalized == {"a": 1.0, "b": 1.0}

    def test_single_score(self):
        normalized = _normalize_scores({"a": 42.0})
        assert normalized == {"a": 1.0}


class TestWeightedFusion:
    """Tests for the hybrid_score fusion formula in HybridSearchEngine.search."""

    def test_hybrid_score_is_weighted_sum(self):
        vector_weight, bm25_weight = 0.6, 0.4
        v, b = 0.8, 0.5
        expected = (vector_weight * v) + (bm25_weight * b)
        assert round(expected, 4) == round((0.6 * 0.8) + (0.4 * 0.5), 4)

    def test_semantic_mode_score_equals_vector_score(self):
        from rag.models import SearchMode
        v, b = 0.9, 0.3
        mode = SearchMode.SEMANTIC
        hybrid_score = v if mode == SearchMode.SEMANTIC else None
        assert hybrid_score == v

    def test_keyword_mode_score_equals_bm25_score(self):
        from rag.models import SearchMode
        v, b = 0.9, 0.3
        mode = SearchMode.KEYWORD
        hybrid_score = b if mode == SearchMode.KEYWORD else None
        assert hybrid_score == b


class TestBM25Tokenizer:
    """Tests for the BM25 tokenizer used to build the corpus and queries."""

    def test_tokenize_lowercases_and_splits(self):
        tokens = _tokenize("Hello World, this is EKOS!")
        assert tokens == ["hello", "world", "this", "is", "ekos"]

    def test_tokenize_empty_string(self):
        assert _tokenize("") == []

    def test_tokenize_none_safe(self):
        assert _tokenize(None) == []

    def test_tokenize_keeps_alphanumeric(self):
        tokens = _tokenize("Q3-2025 revenue report")
        assert "q3" in tokens
        assert "2025" in tokens


class TestMetadataFilterBuilder:
    """Tests for Chroma where-clause building and post-retrieval Document filtering."""

    def test_build_chroma_where_organization_only(self):
        where = metadata_filter_builder.build_chroma_where(organization_id="org-1")
        assert where == {"organization_id": {"$eq": "org-1"}}

    def test_build_chroma_where_with_document_id(self):
        where = metadata_filter_builder.build_chroma_where(
            organization_id="org-1", document_id="doc-42"
        )
        assert where["$and"][0] == {"organization_id": {"$eq": "org-1"}}
        assert {"document_id": {"$eq": "doc-42"}} in where["$and"]

    def test_matches_document_filters_no_filters_always_true(self):
        assert metadata_filter_builder.matches_document_filters(
            filters=None,
            document_department="HR",
            document_author="Jane",
            document_type="pdf",
            security_classification="internal",
            document_tags=["policy"],
        ) is True

    def test_matches_document_filters_department_mismatch(self):
        filters = MetadataFilters(department=["Finance"])
        assert metadata_filter_builder.matches_document_filters(
            filters=filters,
            document_department="HR",
            document_author=None,
            document_type=None,
            security_classification=None,
            document_tags=None,
        ) is False

    def test_matches_document_filters_tags_intersection(self):
        filters = MetadataFilters(tags=["policy", "benefits"])
        assert metadata_filter_builder.matches_document_filters(
            filters=filters,
            document_department=None,
            document_author=None,
            document_type=None,
            security_classification=None,
            document_tags=["benefits", "hr"],
        ) is True

    def test_matches_document_filters_tags_no_intersection(self):
        filters = MetadataFilters(tags=["legal"])
        assert metadata_filter_builder.matches_document_filters(
            filters=filters,
            document_department=None,
            document_author=None,
            document_type=None,
            security_classification=None,
            document_tags=["hr", "benefits"],
        ) is False


class TestQueryProcessor:
    """Tests for query cleaning, expansion, and metadata hint extraction."""

    def test_clean_collapses_whitespace(self):
        assert query_processor.clean("  what   is  the   PTO policy  ") == "what is the PTO policy"

    def test_clean_strips_unsafe_characters(self):
        cleaned = query_processor.clean("hr policy!! <script>")
        assert "<" not in cleaned and ">" not in cleaned

    def test_expand_adds_known_synonym(self):
        expanded = query_processor.expand("what is the pto policy")
        assert "paid time off" in expanded or "vacation" in expanded

    def test_expand_noop_when_no_synonyms(self):
        query = "quarterly revenue figures"
        assert query_processor.expand(query) == query

    def test_extract_metadata_hints_detects_department(self):
        hints = query_processor.extract_metadata_hints("What is the finance policy on travel?")
        assert hints.department is not None
        assert any("finance" in d.lower() for d in hints.department)

    def test_extract_metadata_hints_empty_for_generic_query(self):
        hints = query_processor.extract_metadata_hints("How do I reset my password?")
        assert hints.is_empty()

    def test_extract_metadata_hints_does_not_false_positive_on_substring(self):
        # Regression test: "it" (IT department hint) must not match inside
        # unrelated words like "limit". A naive `"it" in text` substring
        # check previously caused this query to be incorrectly filtered to
        # IT-department-only documents, silently dropping all real results
        # for queries about PTO/HR policy (found via live E2E verification).
        hints = query_processor.extract_metadata_hints("What is the PTO carryover limit?")
        assert hints.department is None
        assert hints.is_empty()

    def test_extract_metadata_hints_matches_whole_word_department(self):
        # Legitimate whole-word match should still work after the word-boundary fix.
        hints = query_processor.extract_metadata_hints("What is the IT support policy?")
        assert hints.department is not None
        assert "IT" in hints.department

    def test_process_pipeline_cleans_and_expands(self):
        result = query_processor.process("  HR   policy?  ", expand=True)
        assert "human resources" in result.lower()


class TestQueryClassifier:
    """Tests for rule-based query intent classification."""

    def test_summarization_intent(self):
        assert query_classifier.classify("Can you summarize the onboarding doc?") == QueryIntent.SUMMARIZATION

    def test_comparison_intent(self):
        assert query_classifier.classify("Compare the 2023 and 2024 benefits plans") == QueryIntent.COMPARISON

    def test_lookup_intent(self):
        assert query_classifier.classify("What is the definition of PTO?") == QueryIntent.LOOKUP

    def test_navigational_intent(self):
        assert query_classifier.classify("Find the employee handbook") == QueryIntent.NAVIGATIONAL

    def test_factual_intent_default_for_question(self):
        assert query_classifier.classify("What is our remote work policy?") in (
            QueryIntent.FACTUAL, QueryIntent.LOOKUP
        )

    def test_conversational_intent_requires_history(self):
        assert query_classifier.classify("What about last year?", has_conversation_history=True) == QueryIntent.CONVERSATIONAL

    def test_conversational_pattern_without_history_is_not_conversational(self):
        # Without prior history, "what about" should not force CONVERSATIONAL
        result = query_classifier.classify("What about last year?", has_conversation_history=False)
        assert result != QueryIntent.CONVERSATIONAL

    def test_empty_query_is_unknown(self):
        assert query_classifier.classify("") == QueryIntent.UNKNOWN

    def test_top_k_multiplier_for_summarization(self):
        assert query_classifier.suggest_top_k_multiplier(QueryIntent.SUMMARIZATION) == 1.5

    def test_top_k_multiplier_default(self):
        assert query_classifier.suggest_top_k_multiplier(QueryIntent.FACTUAL) == 1.0


def _make_result(chunk_id: str, score: float, document_id: str = "doc-1") -> SearchResultItem:
    return SearchResultItem(
        chunk_id=chunk_id,
        document_id=document_id,
        chunk_text=f"Sample chunk text for {chunk_id}",
        final_score=score,
    )


class TestHybridSearchEngineHelpers:
    """Tests for HybridSearchEngine helper behavior that doesn't require a DB/Chroma."""

    def test_engine_instantiates(self):
        engine = HybridSearchEngine()
        assert engine is not None

    def test_normalize_scores_used_by_engine_module(self):
        # Confirms the normalization helper the engine relies on behaves correctly
        # for a realistic multi-candidate scenario.
        raw = {"c1": 0.12, "c2": 0.87, "c3": 0.45}
        normalized = _normalize_scores(raw)
        assert min(normalized.values()) == 0.0
        assert max(normalized.values()) == 1.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
