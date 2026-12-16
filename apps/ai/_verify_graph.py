"""Temporary manual verification script for Phase 4 graph builder. Not a test file."""
import asyncio
from graph.connection import init_graph_db, close_graph_db, neo4j_connection


async def main():
    await init_graph_db()

    rows = await neo4j_connection.run_query(
        "MATCH (n) WHERE n.organization_id = $org RETURN labels(n) AS labels, n.name AS name, n.mention_count as mentions",
        {"org": "test-org-1"},
    )
    print("--- NODES ---")
    for r in rows:
        print(r)

    rels = await neo4j_connection.run_query(
        "MATCH (a)-[r]->(b) WHERE r.organization_id = $org "
        "RETURN a.name AS src, type(r) AS rel, b.name AS tgt, r.confidence AS confidence",
        {"org": "test-org-1"},
    )
    print("--- RELATIONSHIPS ---")
    for r in rels:
        print(r)

    await close_graph_db()


asyncio.run(main())
