"""Offline tests for output-grounding guards: citations, GitHub highlights, invite placeholders."""
from hireflow.app.evaluator import citation_is_grounded, citations_are_grounded
from hireflow.app.graph import ground_github_highlights, strip_placeholders

CHUNKS = [
    {"chunk_id": "a", "content": "## Messaging\n- **Mandatory Requirement:** Hands-on production experience "
                                 "with at least one message broker: Apache Kafka, RabbitMQ, IBM MQ."},
    {"chunk_id": "b", "content": "## Experience\n- **Minimum Experience:** At least 4+ years of production "
                                 "backend engineering experience."},
]
BY_ID = {c["chunk_id"]: c for c in CHUNKS}


def test_verbatim_quote_from_same_chunk_passes():
    cit = {"chunk_id": "b", "quote": "Minimum Experience: At least 4+ years of production backend engineering experience."}
    assert citation_is_grounded(cit, BY_ID)


def test_quote_from_a_different_chunk_fails():
    cit = {"chunk_id": "a", "quote": "Minimum Experience: At least 4+ years of production backend engineering"}
    assert not citation_is_grounded(cit, BY_ID)


def test_unknown_chunk_and_paraphrase_fail():
    assert not citation_is_grounded({"chunk_id": "zzz", "quote": "Apache Kafka, RabbitMQ, IBM MQ"}, BY_ID)
    assert not citation_is_grounded({"chunk_id": "a", "quote": "Candidates need Kafka or similar brokers"}, BY_ID)


def test_ellipsis_joined_fragments_and_empty_list():
    cit = {"chunk_id": "a", "quote": "Hands-on production experience ... Apache Kafka, RabbitMQ"}
    assert citation_is_grounded(cit, BY_ID)
    assert not citations_are_grounded([], CHUNKS)


def test_github_highlights_must_name_fetched_repo():
    gh = {"repos": [{"name": "linux", "language": "C", "description": "Linux kernel", "stars": 1}]}
    packet = {"github_highlights": ["Built Spring Boot + Kafka services", "Maintains the linux kernel tree"]}
    assert ground_github_highlights(packet, gh)["github_highlights"] == ["Maintains the linux kernel tree"]
    fallback = ground_github_highlights({"github_highlights": ["Invented claim"]}, gh)["github_highlights"]
    assert fallback == ["linux (C, 1 stars): Linux kernel"]
    assert "No public GitHub data" in ground_github_highlights(packet, {"repos": []})["github_highlights"][0]


def test_placeholders_are_removed_and_signature_added():
    body = "Dear Aarav,\n\nSee you Monday.\n\nBest regards,\n\n[Your Name]\n[Your Position]\n[Your Company]"
    out = strip_placeholders({"email_body": body})["email_body"]
    assert "[" not in out and "HireFlow Recruiting Team" in out


def test_bullet_markers_and_trailing_period_are_tolerated():
    chunk = {"chunk_id": "c", "content": "- **0–49 (`no` — Disqualifier):**\n  - Frontend-only profiles with no backend (`maybe` unless)"}
    cit = {"chunk_id": "c", "quote": "0-49 (no - Disqualifier): Frontend-only profiles with no backend."}
    assert citation_is_grounded(cit, {"c": chunk})


def test_ground_citations_repairs_labels_and_drops_unsupported():
    from hireflow.app.evaluator import ground_citations
    cits = [
        {"chunk_id": "b", "source_name": "x", "quote": "At least 4+ years of production backend engineering experience"},
        {"chunk_id": "b", "source_name": "x", "quote": "Apache Kafka, RabbitMQ, IBM MQ"},  # really from chunk "a"
        {"chunk_id": "a", "source_name": "x", "quote": "Candidates must love microservices deeply"},  # nowhere
    ]
    chunks = [{**c, "source_name": f"doc_{c['chunk_id']}.md"} for c in CHUNKS]
    repaired, audit = ground_citations(cits, chunks)
    assert audit == {"total": 3, "verbatim": 1, "reattributed": 1, "unsupported": 1,
                     "unsupported_quotes": ["Candidates must love microservices deeply"]}
    assert repaired[1]["chunk_id"] == "a" and repaired[1]["source_name"] == "doc_a.md"
    assert len(repaired) == 2
