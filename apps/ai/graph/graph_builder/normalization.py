"""Name normalization utilities used for entity deduplication/merging.

Kept dependency-free (stdlib only) so it can be used from both the extractor
and the builder without pulling in extra requirements for what is, in the
end, string cleanup.
"""
import re
import unicodedata

_WHITESPACE_RE = re.compile(r"\s+")
_PUNCTUATION_RE = re.compile(r"[^\w\s&-]", re.UNICODE)
# Common corporate suffixes stripped only for comparison, never for display.
_SUFFIX_RE = re.compile(
    r"\b(inc|inc\.|llc|l\.l\.c\.|ltd|ltd\.|corp|corp\.|corporation|co|co\.|gmbh|plc)\b\.?",
    re.IGNORECASE,
)


def normalize_name(name: str) -> str:
    """
    Produce a comparison key for an entity name: lowercased, accents
    stripped, punctuation removed (except & and -), common corporate
    suffixes stripped, and whitespace collapsed.

    This is a lossy normalization used ONLY for deduplication/merge decisions
    -- the original `name` is always preserved as the node's display value.
    """
    if not name:
        return ""

    value = unicodedata.normalize("NFKD", name)
    value = "".join(ch for ch in value if not unicodedata.combining(ch))
    value = value.lower().strip()
    value = _SUFFIX_RE.sub("", value)
    value = _PUNCTUATION_RE.sub(" ", value)
    value = _WHITESPACE_RE.sub(" ", value).strip()
    return value
