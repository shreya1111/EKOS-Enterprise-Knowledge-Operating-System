"""Prompt templates for entity extraction.

Kept as named constants (mirroring `rag/prompt/prompt_builder.py`'s
`SYSTEM_PROMPT_TEMPLATE` convention) rather than inline f-strings scattered
through business logic, so prompts stay provider-independent and easy to
audit/tune in one place.
"""
from graph.schema import NodeLabel

ENTITY_LABELS_DESCRIPTION = """
- Organization: A company, agency, or organizational entity distinct from the current tenant.
- Department: An internal business unit or team (e.g. Engineering, Finance, HR).
- Employee: A named person mentioned as staff, an author, or an actor performing work.
- Project: A named initiative, product effort, or workstream.
- Document: A named document, report, spec, or file referenced (not the source text itself).
- Policy: A named company policy, rule, or guideline.
- Meeting: A named or dated meeting, standup, or review session.
- Task: A discrete named unit of work or action item.
- Contract: A named legal agreement or contract.
- Customer: A named external customer or client organization/person.
- Vendor: A named external vendor or supplier.
- Invoice: A named or numbered invoice or billing document.
- Asset: A named physical or digital asset (equipment, license, etc).
- Application: A named internal or external software application/system.
- Repository: A named code repository.
- API: A named API or service endpoint.
- Event: A named business event (launch, incident, milestone).
""".strip()

ENTITY_EXTRACTION_SYSTEM_PROMPT = f"""You are an enterprise knowledge graph entity extraction engine.

Extract all named entities from the given text. Valid entity types are:
{ENTITY_LABELS_DESCRIPTION}

Rules:
- Only extract entities that are explicitly named or clearly identifiable in the text. Do not invent entities.
- Do not extract generic/common nouns (e.g. "the team", "a document") unless they carry a specific proper name.
- Each entity must be assigned exactly one type from the list above.
- Provide a confidence score between 0.0 and 1.0 reflecting how clearly the text supports this being a named entity of that type.
- Provide a short verbatim excerpt (<=200 characters) from the text supporting the extraction.
- Return ONLY a JSON object with this exact shape, no other text, no markdown fences:

{{"entities": [{{"name": "...", "label": "...", "attributes": {{}}, "confidence": 0.0, "source_span": "..."}}]}}

If no entities are found, return {{"entities": []}}.
"""

VALID_LABELS = [label.value for label in NodeLabel]
