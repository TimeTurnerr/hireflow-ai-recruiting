"""Offline tests: per-run extra rubric rules get stable IDs and stay scoped to their thread."""
from hireflow.app.db import INLINE_RUBRIC_SOURCE, build_retrieval_filter, chunk_point_id


def test_chunk_ids_are_deterministic_and_scoped():
    a1 = chunk_point_id("job-1", INLINE_RUBRIC_SOURCE, "Must know Rust.", "thread-a")
    a2 = chunk_point_id("job-1", INLINE_RUBRIC_SOURCE, "  Must know Rust.  ", "thread-a")
    b = chunk_point_id("job-1", INLINE_RUBRIC_SOURCE, "Must know Rust.", "thread-b")
    other_job = chunk_point_id("job-2", INLINE_RUBRIC_SOURCE, "Must know Rust.", "thread-a")
    assert a1 == a2            # re-sending the same rule overwrites, never duplicates
    assert len({a1, b, other_job}) == 3  # different run or job -> separate points


def test_filter_hides_other_runs_rules_but_keeps_shared_docs():
    f = build_retrieval_filter("job-1", "thread-a").model_dump()
    assert f["must"][0]["key"] == "job_id"
    hidden = f["must_not"][0]
    assert hidden["must"][0]["match"]["value"] == INLINE_RUBRIC_SOURCE
    assert hidden["must_not"][0]["match"]["value"] == "thread-a"


def test_filter_without_thread_hides_all_inline_rules():
    f = build_retrieval_filter("job-1").model_dump()
    assert f["must_not"][0]["key"] == "source_name"
    assert f["must_not"][0]["match"]["value"] == INLINE_RUBRIC_SOURCE
