"""Knowledge graph schema definition: node labels, relationship types, and
the Cypher statements used to provision constraints/indexes.

Kept as plain Python data (not an ORM) since the graph schema is intentionally
lightweight: every node carries a common set of properties (`id`,
`organization_id`, `name`, `created_at`, `updated_at`) regardless of label,
and labels/relationship types are just strings validated against the enums
below before being interpolated into Cypher (never accept raw label/type
strings from API input -- see `graph.graph_builder.validation`).
"""
from enum import Enum


class NodeLabel(str, Enum):
    """Supported knowledge graph node types."""
    ORGANIZATION = "Organization"
    DEPARTMENT = "Department"
    EMPLOYEE = "Employee"
    PROJECT = "Project"
    DOCUMENT = "Document"
    POLICY = "Policy"
    MEETING = "Meeting"
    TASK = "Task"
    CONTRACT = "Contract"
    CUSTOMER = "Customer"
    VENDOR = "Vendor"
    INVOICE = "Invoice"
    ASSET = "Asset"
    APPLICATION = "Application"
    REPOSITORY = "Repository"
    API = "API"
    EVENT = "Event"


class RelationshipType(str, Enum):
    """Supported knowledge graph relationship types."""
    BELONGS_TO = "BELONGS_TO"
    OWNS = "OWNS"
    WORKS_ON = "WORKS_ON"
    MANAGES = "MANAGES"
    REPORTS_TO = "REPORTS_TO"
    CREATED = "CREATED"
    UPDATED = "UPDATED"
    APPROVED = "APPROVED"
    DEPENDS_ON = "DEPENDS_ON"
    MENTIONS = "MENTIONS"
    RELATED_TO = "RELATED_TO"
    REFERENCES = "REFERENCES"
    ASSIGNED_TO = "ASSIGNED_TO"
    PART_OF = "PART_OF"
    USES = "USES"


# Common properties every node carries, regardless of label. `id` is a
# UUIDv4 string (matching the Postgres convention used throughout the rest
# of the codebase -- `Column(String(36), primary_key=True)`).
COMMON_NODE_PROPERTIES = ["id", "organization_id", "name", "normalized_name", "created_at", "updated_at"]

# Every relationship also carries organization_id (defense in depth: even
# though both endpoint nodes are already organization-scoped, storing it on
# the relationship lets Cypher filter with a single indexed property lookup
# instead of two node hops, and prevents any accidental cross-tenant edge if
# a future bug ever mismatches node organization_id on either end).
COMMON_RELATIONSHIP_PROPERTIES = ["organization_id", "created_at", "confidence", "source_document_id"]


def constraint_statements() -> list[str]:
    """
    Cypher statements to provision uniqueness constraints (one per label) and
    supporting indexes. Idempotent (`IF NOT EXISTS`) so this can be safely
    re-run on every application startup and in tests.

    Uniqueness is scoped to `id` alone (not composite with organization_id)
    because `id` is already a globally unique UUID; organization_id is
    separately indexed for fast tenant-scoped lookups/filtering.
    """
    statements = []

    for label in NodeLabel:
        statements.append(
            f"CREATE CONSTRAINT node_{label.value.lower()}_id_unique IF NOT EXISTS "
            f"FOR (n:{label.value}) REQUIRE n.id IS UNIQUE"
        )
        statements.append(
            f"CREATE INDEX node_{label.value.lower()}_org_idx IF NOT EXISTS "
            f"FOR (n:{label.value}) ON (n.organization_id)"
        )
        statements.append(
            f"CREATE INDEX node_{label.value.lower()}_norm_name_idx IF NOT EXISTS "
            f"FOR (n:{label.value}) ON (n.normalized_name)"
        )

    return statements


def all_node_labels() -> list[str]:
    return [label.value for label in NodeLabel]


def all_relationship_types() -> list[str]:
    return [rel.value for rel in RelationshipType]
