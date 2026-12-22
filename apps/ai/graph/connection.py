"""Neo4j async driver lifecycle management.

Mirrors `models/database.py` conventions (module-level singleton + explicit
init/close functions called from the FastAPI lifespan) but for the graph
database. Uses the official async Neo4j driver so graph operations don't
block the FastAPI event loop.
"""
from typing import Optional, Any, AsyncIterator
from contextlib import asynccontextmanager
import logging as _stdlib_logging

from neo4j import AsyncGraphDatabase, AsyncDriver, AsyncSession
from neo4j.exceptions import ServiceUnavailable, AuthError

from utils import logger, settings

# The neo4j driver logs server-side notifications (index-already-exists,
# cartesian-product warnings, etc.) at INFO/WARNING via the stdlib `logging`
# module, independent of this project's structlog `logger`. These are
# harmless (mostly triggered by the idempotent `IF NOT EXISTS` constraint
# statements in `graph.schema`) but extremely noisy; raise the driver's log
# level so they don't drown out application logs.
_stdlib_logging.getLogger("neo4j").setLevel(_stdlib_logging.ERROR)


class GraphConnectionError(Exception):
    """Raised when the Neo4j database is unreachable or misconfigured."""


class Neo4jConnection:
    """Owns a single async Neo4j driver instance for the process lifetime."""

    def __init__(self):
        self._driver: Optional[AsyncDriver] = None

    def is_connected(self) -> bool:
        return self._driver is not None

    async def connect(self) -> None:
        """Create the driver and verify connectivity. Idempotent."""
        if self._driver is not None:
            return

        try:
            self._driver = AsyncGraphDatabase.driver(
                settings.neo4j_uri,
                auth=(settings.neo4j_user, settings.neo4j_password),
                max_connection_pool_size=settings.neo4j_max_connection_pool_size,
                connection_timeout=settings.neo4j_connection_timeout_seconds,
                max_transaction_retry_time=settings.neo4j_max_transaction_retry_seconds,
            )
            await self._driver.verify_connectivity()
            logger.info("Neo4j connection established", uri=settings.neo4j_uri)
        except AuthError as e:
            self._driver = None
            logger.error("Neo4j authentication failed", error=str(e))
            raise GraphConnectionError("Neo4j authentication failed") from e
        except ServiceUnavailable as e:
            self._driver = None
            logger.error("Neo4j service unavailable", uri=settings.neo4j_uri, error=str(e))
            raise GraphConnectionError(f"Neo4j service unavailable at {settings.neo4j_uri}") from e
        except Exception as e:
            self._driver = None
            logger.error("Unexpected error connecting to Neo4j", error=str(e))
            raise GraphConnectionError(f"Unexpected error connecting to Neo4j: {e}") from e

    async def close(self) -> None:
        """Close the driver. Safe to call multiple times."""
        if self._driver is not None:
            await self._driver.close()
            self._driver = None
            logger.info("Neo4j connection closed")

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        """Yield a Neo4j async session scoped to the configured database."""
        if self._driver is None:
            raise GraphConnectionError(
                "Neo4j driver is not connected. Call connect() during application startup."
            )

        session = self._driver.session(database=settings.neo4j_database)
        try:
            yield session
        finally:
            await session.close()

    async def health_check(self) -> bool:
        """Best-effort connectivity check for the /health/graph endpoint."""
        if self._driver is None:
            return False
        try:
            await self._driver.verify_connectivity()
            return True
        except Exception as e:
            logger.warning("Neo4j health check failed", error=str(e))
            return False

    async def run_query(self, query: str, parameters: Optional[dict] = None) -> list[dict[str, Any]]:
        """Execute a single Cypher query and return all records as dicts.

        Deliberately does NOT use `Result.data()`: that method serializes
        `Node`/`Relationship` graph objects into plain dicts/tuples and, for
        relationships specifically, collapses them into a bare
        `(start_props, type, end_props)` tuple with relationship PROPERTIES
        DISCARDED. Since callers need `id`/`confidence`/`created_at` etc. off
        returned relationships (see `graph_search.search_engine`), records
        are converted via `dict(record)` instead, which preserves the raw
        driver `Node`/`Relationship`/`Path` objects as values so callers can
        still call `dict(node_or_rel)` themselves to access properties.

        Convenience helper for simple read/write queries that don't need
        explicit transaction control. For multi-statement transactions use
        `session()` directly with `session.execute_write`/`execute_read`.
        """
        async with self.session() as session:
            result = await session.run(query, parameters or {})
            records = [dict(record) async for record in result]
            return records


# Global instance
neo4j_connection = Neo4jConnection()


async def init_graph_db() -> None:
    """Connect to Neo4j and provision constraints/indexes. Called from FastAPI lifespan."""
    from graph.schema import constraint_statements

    await neo4j_connection.connect()

    for statement in constraint_statements():
        try:
            await neo4j_connection.run_query(statement)
        except Exception as e:
            # Non-fatal: constraints may already exist in a different form,
            # or the Neo4j edition/version may not support a given index type.
            logger.warning("Failed to apply graph constraint/index", statement=statement, error=str(e))

    logger.info("Graph database schema initialized")


async def close_graph_db() -> None:
    """Close the Neo4j driver. Called from FastAPI lifespan on shutdown."""
    await neo4j_connection.close()
