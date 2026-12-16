"""Prompt templates for relationship extraction."""
from graph.schema import RelationshipType

RELATIONSHIP_TYPES_DESCRIPTION = """
- BELONGS_TO: entity is a member/part of another (e.g. Employee BELONGS_TO Department).
- OWNS: entity owns/is responsible for another (e.g. Employee OWNS Project).
- WORKS_ON: entity works on another (e.g. Employee WORKS_ON Project).
- MANAGES: entity manages another (e.g. Employee MANAGES Department, Employee MANAGES Employee).
- REPORTS_TO: entity reports to another (e.g. Employee REPORTS_TO Employee).
- CREATED: entity created another (e.g. Employee CREATED Document).
- UPDATED: entity updated another (e.g. Employee UPDATED Document).
- APPROVED: entity approved another (e.g. Employee APPROVED Contract).
- DEPENDS_ON: entity depends on another (e.g. Project DEPENDS_ON Project, Application DEPENDS_ON API).
- MENTIONS: a document mentions another entity (e.g. Document MENTIONS Employee).
- RELATED_TO: a generic, undirected-in-spirit association when no more specific type applies.
- REFERENCES: a document references another document/policy/contract.
- ASSIGNED_TO: a task/project is assigned to an employee or department.
- PART_OF: entity is a component/subset of another (e.g. Task PART_OF Project).
- USES: entity uses another (e.g. Application USES Repository, Project USES Vendor).
""".strip()

RELATIONSHIP_EXTRACTION_SYSTEM_PROMPT = f"""You are an enterprise knowledge graph relationship extraction engine.

You will be given a text passage and a list of named entities already identified in that text
(each with a name and a type). Identify relationships between pairs of these entities that are
explicitly stated or clearly implied by the text.

Valid relationship types are:
{RELATIONSHIP_TYPES_DESCRIPTION}

Rules:
- Only use entity names from the provided entity list, exactly as given (source_name/target_name must match).
- Only extract relationships clearly supported by the text. Do not invent relationships.
- Each relationship must use exactly one type from the list above.
- Provide a confidence score between 0.0 and 1.0.
- Return ONLY a JSON object with this exact shape, no other text, no markdown fences:

{{"relationships": [{{"source_name": "...", "target_name": "...", "type": "...", "confidence": 0.0}}]}}

If no relationships are found, return {{"relationships": []}}.
"""

VALID_RELATIONSHIP_TYPES = [rel.value for rel in RelationshipType]
