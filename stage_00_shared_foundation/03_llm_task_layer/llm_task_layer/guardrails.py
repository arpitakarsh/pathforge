"""Grounding guardrails for LLM responses.

Ensures grounded responses cite real source chunks with valid page numbers.
Never calls an LLM or touches the database; it only validates data already in
memory.
"""

from .errors import GroundingError
from .models import Citation, GroundingRequirement


def validate_grounding(
    parsed: dict,
    requirement: GroundingRequirement,
    available_chunks: dict[str, dict],
) -> bool:
    """Validate that ``parsed`` satisfies the grounding requirement.

    Args:
        parsed: the schema-validated LLM output (a dict).
        requirement: grounding rules.
        available_chunks: chunk id -> chunk data (chunks that citations may
            reference).

    Returns:
        True iff all grounding checks pass.

    Raises:
        GroundingError: if grounding is required but not satisfied.
    """
    if not requirement.required:
        return True

    citations = _extract_citations(parsed)
    cited_ids = {c["chunk_id"] for c in citations}

    # 1. Every required chunk id must be cited.
    missing = [cid for cid in requirement.required_chunk_ids if cid not in cited_ids]
    if missing:
        raise GroundingError(
            "Grounding required but the following chunk ids are not cited: "
            + ", ".join(missing)
        )

    # 2. Every cited chunk id must exist in available_chunks.
    unknown = [c["chunk_id"] for c in citations if c["chunk_id"] not in available_chunks]
    if unknown:
        raise GroundingError(
            "Citation references chunk(es) not present in available_chunks: "
            + ", ".join(unknown)
        )

    # 3. Page citations required -> each citation needs a valid 1-based page.
    if requirement.require_page_citations:
        bad_pages = [
            c["chunk_id"]
            for c in citations
            if c["page_number"] is None or c["page_number"] < 1
        ]
        if bad_pages:
            raise GroundingError(
                "Page citation required but missing/invalid page for chunk(es): "
                + ", ".join(bad_pages)
            )

    return True


def _extract_citations(parsed: dict) -> list[dict]:
    """Extract raw citation dicts from a parsed dict, if present."""
    citations: list[dict] = []
    for c in parsed.get("citations", []) or []:
        if not isinstance(c, dict):
            continue
        citations.append(
            {
                "chunk_id": str(c.get("chunk_id", "")),
                "page_number": c.get("page_number"),
                "quote": c.get("quote"),
            }
        )
    return citations
