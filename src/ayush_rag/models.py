from typing import Literal

from pydantic import BaseModel, Field


Role = Literal["classical", "pharmacopeia", "chemistry"]


class Query(BaseModel):
    question: str = Field(min_length=3, max_length=500)


class Citation(BaseModel):
    source_name: str
    edition: str
    locator: str
    excerpt: str


class Finding(BaseModel):
    role: Role
    text: str
    citation: Citation


class WorkerResponse(BaseModel):
    role: Role
    findings: list[Finding]


class Answer(BaseModel):
    status: Literal["complete", "partial", "abstain"]
    answer: str
    claims: list[Finding]
    missing_roles: list[Role]
    cache_hit: bool = False
