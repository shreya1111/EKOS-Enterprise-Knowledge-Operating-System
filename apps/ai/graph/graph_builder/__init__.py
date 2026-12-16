"""Incremental knowledge graph construction: extract -> resolve -> merge -> write."""
from .builder import GraphBuilder, graph_builder

__all__ = ["GraphBuilder", "graph_builder"]
