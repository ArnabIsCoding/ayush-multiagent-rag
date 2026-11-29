import asyncio

from ayush_rag.models import Citation, Finding, Query, WorkerResponse
from ayush_rag.service import ROLES, combine, fetch_workers
from ayush_rag.store import search_terms


def finding(role):
    return Finding(role=role, text=f"{role} evidence", citation=Citation(
        source_name="fixture", edition="1", locator=role, excerpt="fixture evidence"))


def test_all_workers_produce_a_complete_cited_answer():
    answer = combine([WorkerResponse(role=role, findings=[finding(role)]) for role in ROLES])
    assert answer.status == "complete"
    assert [claim.role for claim in answer.claims] == list(ROLES)
    assert not answer.missing_roles


def test_worker_failure_is_partial_and_empty_evidence_abstains():
    answer = combine([WorkerResponse(role="classical", findings=[finding("classical")]), None, None])
    assert answer.status == "partial"
    assert answer.missing_roles == ["pharmacopeia", "chemistry"]
    assert combine([WorkerResponse(role=role, findings=[]) for role in ROLES]).status == "abstain"


def test_fanout_waits_for_all_roles_and_keeps_failures_partial():
    calls = []

    async def fetch(role, _query):
        calls.append(role)
        if role == "chemistry":
            raise RuntimeError("fixture failure")
        return WorkerResponse(role=role, findings=[finding(role)])

    answer = asyncio.run(fetch_workers(Query(question="Tulsi"), fetch))
    assert set(calls) == set(ROLES)
    assert answer.status == "partial"
    assert answer.missing_roles == ["chemistry"]


def test_lookup_terms_allow_a_question_about_a_fixture_entity():
    assert search_terms("What does the fixture say about Tulsi?") == ["fixture", "say", "tulsi"]
    assert search_terms("a to") == []
