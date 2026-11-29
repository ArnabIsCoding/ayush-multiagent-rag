import os

from fastapi import FastAPI, HTTPException

from .models import Answer, Query, WorkerResponse
from .service import call_worker, fetch_workers, read_cache, worker_response, write_cache
from .store import ensure_ready, healthcheck


def create_app() -> FastAPI:
    app = FastAPI(title="AYUSH RAG proof of concept")
    role = os.getenv("ROLE", "coordinator")

    @app.on_event("startup")
    def startup():
        ensure_ready()

    @app.get("/healthz")
    def health():
        try:
            healthcheck()
        except Exception as error:
            raise HTTPException(status_code=503, detail="database unavailable") from error
        return {"service": "ayush-rag", "status": "ready", "role": role}

    @app.post("/lookup", response_model=WorkerResponse)
    def lookup_endpoint(query: Query):
        if role not in ("classical", "pharmacopeia", "chemistry"):
            raise HTTPException(status_code=404, detail="coordinator has no lookup role")
        return worker_response(role, query)

    @app.post("/answer", response_model=Answer)
    async def answer(query: Query):
        if role != "coordinator":
            raise HTTPException(status_code=404, detail="worker has no answer endpoint")
        cached = read_cache(query)
        if cached:
            return cached
        result = await fetch_workers(query, call_worker)
        if result.status != "abstain":
            write_cache(query, result)
        return result

    return app
