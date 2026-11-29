"""Coordinator and worker behavior; real models are intentionally out of scope."""

import asyncio
import json
import os
from collections.abc import Awaitable, Callable

from .models import Answer, Finding, Query, Role, WorkerResponse
from .store import lookup

ROLES: tuple[Role, ...] = ("classical", "pharmacopeia", "chemistry")


def worker_response(role: Role, query: Query) -> WorkerResponse:
    return WorkerResponse(role=role, findings=lookup(role, query.question))


def combine(results: list[WorkerResponse | None]) -> Answer:
    claims = [finding for result in results if result for finding in result.findings]
    missing = [role for role, result in zip(ROLES, results) if result is None]
    if not claims:
        return Answer(status="abstain", answer="No source-backed finding was retrieved.", claims=[], missing_roles=missing)
    status = "partial" if missing else "complete"
    summary = " ".join(finding.text for finding in claims)
    return Answer(status=status, answer=summary, claims=claims, missing_roles=missing)


async def fetch_workers(query: Query, fetch: Callable[[Role, Query], Awaitable[WorkerResponse]]) -> Answer:
    results = await asyncio.gather(*(fetch(role, query) for role in ROLES), return_exceptions=True)
    workers = [result if isinstance(result, WorkerResponse) else None for result in results]
    return combine(workers)


def cache_key(query: Query) -> str:
    return "answer:" + query.question.casefold().strip()


def read_cache(query: Query) -> Answer | None:
    try:
        import redis

        value = redis.Redis.from_url(os.environ["REDIS_URL"], decode_responses=True).get(cache_key(query))
        return Answer.model_validate_json(value).model_copy(update={"cache_hit": True}) if value else None
    except Exception:
        return None


def write_cache(query: Query, answer: Answer) -> None:
    try:
        import redis

        redis.Redis.from_url(os.environ["REDIS_URL"], decode_responses=True).setex(
            cache_key(query), int(os.getenv("CACHE_TTL_SECONDS", "60")), answer.model_dump_json())
    except Exception:
        pass  # ponytail: cache is disposable; run remains correct without it.


async def call_worker(role: Role, query: Query) -> WorkerResponse:
    import httpx

    url = os.environ[f"{role.upper()}_URL"] + "/lookup"
    async with httpx.AsyncClient(timeout=2.0) as client:
        response = await client.post(url, json=query.model_dump())
        response.raise_for_status()
    return WorkerResponse.model_validate(response.json())
