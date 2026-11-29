"""Postgres storage for the small, synthetic proof-of-concept corpus."""

import os
import time

from .models import Citation, Finding, Role


SCHEMA = """
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS passages (
    id INTEGER PRIMARY KEY,
    role TEXT NOT NULL CHECK (role IN ('classical', 'pharmacopeia', 'chemistry')),
    source_name TEXT NOT NULL,
    edition TEXT NOT NULL,
    locator TEXT NOT NULL,
    excerpt TEXT NOT NULL,
    embedding vector(3) NOT NULL,
    UNIQUE (role, locator)
);
"""

FIXTURES = (
    (1, "classical", "Synthetic classical fixture", "Fixture edition 1", "Chapter 1, verse 1",
     "Tulsi is recorded in this synthetic classical passage.", "[0.1,0.2,0.3]"),
    (2, "pharmacopeia", "Synthetic pharmacopeia fixture", "Fixture edition 1", "Entry: Tulsi",
     "Tulsi is listed in this synthetic pharmacopeia entry.", "[0.2,0.3,0.4]"),
    (3, "chemistry", "Synthetic chemistry fixture", "Fixture edition 1", "Record: Tulsi",
     "Tulsi is linked to this synthetic chemistry/taxonomy record.", "[0.3,0.4,0.5]"),
)

STOP_WORDS = {"about", "does", "from", "have", "into", "that", "the", "this", "what", "with"}


def connect():
    import psycopg

    return psycopg.connect(os.environ["DATABASE_URL"])


def ensure_ready(retries=30):
    """Create a tiny idempotent fixture corpus once Postgres accepts connections."""
    last_error = None
    for _ in range(retries):
        try:
            with connect() as connection, connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_lock(517288)")
                cursor.execute(SCHEMA)
                cursor.executemany(
                    """INSERT INTO passages
                    (id, role, source_name, edition, locator, excerpt, embedding)
                    VALUES (%s, %s, %s, %s, %s, %s, %s::vector)
                    ON CONFLICT (id) DO NOTHING""",
                    FIXTURES,
                )
                cursor.execute("SELECT pg_advisory_unlock(517288)")
            return
        except Exception as error:  # connection errors differ by platform/driver
            last_error = error
            time.sleep(1)
    raise RuntimeError("Postgres did not become ready") from last_error


def healthcheck():
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute("SELECT 1")


def search_terms(question: str) -> list[str]:
    words = (word.strip(".,?!:;()[]{}\"'").casefold() for word in question.split())
    return [word for word in words if len(word) >= 3 and word not in STOP_WORDS][:5]


def lookup(role: Role, question: str) -> list[Finding]:
    terms = search_terms(question)
    if not terms:
        return []
    clauses = " OR ".join("excerpt ILIKE %s" for _ in terms)
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute(
            f"""SELECT source_name, edition, locator, excerpt
                FROM passages
                WHERE role = %s AND ({clauses})
                ORDER BY embedding <-> '[0,0,0]'::vector, id LIMIT 2""",
            (role, *(f"%{term}%" for term in terms)),
        )
        rows = cursor.fetchall()
    return [Finding(role=role, text=row[3], citation=Citation(
        source_name=row[0], edition=row[1], locator=row[2], excerpt=row[3])) for row in rows]
