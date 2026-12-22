"""BM25 keyword search over document chunks, scoped per organization.

Since Phase 2 already persists chunks in PostgreSQL (`DocumentChunk`), this
module builds an in-memory BM25 index per organization on first use, caches it
to disk (JSON) for fast warm restarts, and exposes a `search()` API that
returns chunk_id -> score pairs. The index is rebuilt when the underlying
chunk count changes (best-effort, not real-time) or explicitly via
`rebuild_index()`.
"""
from typing import List, Dict, Optional, Tuple
import os
import json
import tempfile
import re
import threading

from rank_bm25 import BM25Okapi
from sqlalchemy.orm import Session

from models import DocumentChunk, Document
from utils import logger, settings

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _tokenize(text: str) -> List[str]:
    """Simple, fast tokenizer: lowercase alphanumeric tokens."""
    if not text:
        return []
    return _TOKEN_RE.findall(text.lower())


class _OrgBM25Index:
    """Holds the BM25 index and chunk id mapping for a single organization."""

    __slots__ = ("bm25", "chunk_ids", "corpus_size")

    def __init__(self, bm25: BM25Okapi, chunk_ids: List[str], corpus_size: int):
        self.bm25 = bm25
        self.chunk_ids = chunk_ids
        self.corpus_size = corpus_size


class BM25Search:
    """
    In-memory, per-organization BM25 keyword search engine.

    Thread-safe for concurrent reads; index rebuilds are guarded by a lock
    per organization to avoid duplicate concurrent rebuilds.
    """

    def __init__(self, cache_dir: Optional[str] = None):
        self.cache_dir = cache_dir or settings.bm25_index_cache_dir
        os.makedirs(self.cache_dir, exist_ok=True)
        self._indices: Dict[str, _OrgBM25Index] = {}
        self._locks: Dict[str, threading.Lock] = {}

    def _get_lock(self, organization_id: str) -> threading.Lock:
        if organization_id not in self._locks:
            self._locks[organization_id] = threading.Lock()
        return self._locks[organization_id]

    def _cache_path(self, organization_id: str) -> str:
        safe_id = organization_id.replace("/", "_")
        return os.path.join(self.cache_dir, f"bm25_{safe_id}.json")

    def _load_from_disk(self, organization_id: str) -> Optional[_OrgBM25Index]:
        path = self._cache_path(organization_id)
        if not os.path.exists(path):
            return None
        try:
            with open(path, "rb") as f:
                data = json.load(f)
            return _OrgBM25Index(BM25Okapi(data["tokens"]), data["chunk_ids"], len(data["chunk_ids"]))
        except Exception as e:
            logger.warning("Failed to load BM25 index from disk", organization_id=organization_id, error=str(e))
            return None

    def _save_to_disk(self, organization_id: str, index: _OrgBM25Index, tokens):
        path = self._cache_path(organization_id)
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.cache_dir, delete=False) as f:
                json.dump({"tokens": tokens, "chunk_ids": index.chunk_ids}, f)
            os.replace(f.name, path)
        except Exception as e:
            logger.warning("Failed to persist BM25 index to disk", organization_id=organization_id, error=str(e))

    def build_index(self, db: Session, organization_id: str) -> _OrgBM25Index:
        """Build a BM25 index from all embedded chunks belonging to an organization."""
        rows: List[Tuple[str, str]] = (
            db.query(DocumentChunk.id, DocumentChunk.chunk_text)
            .join(Document, Document.id == DocumentChunk.document_id)
            .filter(
                Document.organization_id == organization_id,
                Document.deleted_at.is_(None),
                DocumentChunk.embedded == True,  # noqa: E712
            )
            .limit(settings.bm25_max_corpus_size)
            .all()
        )

        chunk_ids = [row[0] for row in rows]
        tokenized_corpus = [_tokenize(row[1]) for row in rows]

        if not tokenized_corpus:
            tokenized_corpus = [[]]
            chunk_ids = []

        bm25 = BM25Okapi(tokenized_corpus) if any(tokenized_corpus) else BM25Okapi([[""]])

        index = _OrgBM25Index(bm25, chunk_ids, len(chunk_ids))
        self._indices[organization_id] = index
        self._save_to_disk(organization_id, index, tokenized_corpus if any(tokenized_corpus) else [[""]])

        logger.info("BM25 index built", organization_id=organization_id, chunks=len(chunk_ids))
        return index

    def get_or_build_index(self, db: Session, organization_id: str) -> _OrgBM25Index:
        """Return the cached in-memory index, loading from disk or rebuilding as needed."""
        if organization_id in self._indices:
            return self._indices[organization_id]

        with self._get_lock(organization_id):
            if organization_id in self._indices:
                return self._indices[organization_id]

            disk_index = self._load_from_disk(organization_id)
            if disk_index is not None:
                self._indices[organization_id] = disk_index
                return disk_index

            return self.build_index(db, organization_id)

    def rebuild_index(self, db: Session, organization_id: str) -> int:
        """Force a rebuild of the BM25 index for an organization. Returns corpus size."""
        with self._get_lock(organization_id):
            index = self.build_index(db, organization_id)
            return index.corpus_size

    def search(
        self,
        db: Session,
        organization_id: str,
        query: str,
        top_k: int = 40,
        candidate_chunk_ids: Optional[List[str]] = None,
    ) -> List[Tuple[str, float]]:
        """
        Search for the top_k most relevant chunks by BM25 score.

        Args:
            db: database session (used to build/refresh the index if needed)
            organization_id: tenant scope
            query: raw query text
            top_k: number of results to return
            candidate_chunk_ids: if provided, restrict results to this set
                (used to intersect with vector search candidates or metadata filters)

        Returns:
            List of (chunk_id, bm25_score) tuples, sorted descending by score.
        """
        index = self.get_or_build_index(db, organization_id)

        if index.corpus_size == 0:
            return []

        tokenized_query = _tokenize(query)
        if not tokenized_query:
            return []

        scores = index.bm25.get_scores(tokenized_query)

        candidate_set = set(candidate_chunk_ids) if candidate_chunk_ids else None

        scored: List[Tuple[str, float]] = []
        for chunk_id, score in zip(index.chunk_ids, scores):
            if score <= 0:
                continue
            if candidate_set is not None and chunk_id not in candidate_set:
                continue
            scored.append((chunk_id, float(score)))

        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:top_k]


# Global instance
bm25_search = BM25Search()
