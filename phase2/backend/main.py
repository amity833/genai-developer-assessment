"""FastAPI service. It keeps no user data between requests.

Run:  uvicorn backend.main:app --port 8000
"""
import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from backend import collection, config, qa
from backend.knowledge import KnowledgeBase
from backend.llm import LLMClient, LLMError
from backend.logging_setup import Metrics, log_event, log_exception, request_id_var, setup_logging
from backend.schemas import CollectRequest, CollectResponse, QARequest, QAResponse


def _error(status: int, code: str, message: str, **extra) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message, "request_id": request_id_var.get(), **extra}},
                        status_code=status)


def create_app(openai_client=None, settings: config.Settings | None = None) -> FastAPI:
    """Both arguments exist for tests; by default they come from the environment."""

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        active = settings or config.read_config()
        setup_logging(active.log_dir)
        client = openai_client or config.create_openai_client(active)
        app.state.settings = active
        app.state.metrics = Metrics()
        app.state.knowledge = KnowledgeBase.load(active.knowledge_dir)
        app.state.llm = LLMClient(client, app.state.metrics, active.max_concurrent_calls)
        log_event("startup", topics=len(app.state.knowledge.topics), records=len(app.state.knowledge.records))
        yield
        if openai_client is None:
            await client.close()
        log_event("shutdown")

    app = FastAPI(title="Medical services chatbot", lifespan=lifespan)

    @app.middleware("http")
    async def track_request(request: Request, call_next):
        request_id_var.set(uuid.uuid4().hex[:12])
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception as error:  # last resort: never leak details to the client or the log
            log_exception("unhandled_error", error)
            response = _error(500, "internal_error", "Something went wrong on the server.")
        seconds = time.perf_counter() - started
        # Unknown paths are grouped so that clients cannot grow the metrics or write into the log.
        known = {route.path for route in request.app.routes}
        path = request.url.path if request.url.path in known else "other"
        request.app.state.metrics.record_request(path, response.status_code, seconds)
        log_event("request", path=path, status=response.status_code, latency_seconds=round(seconds, 2))
        response.headers["X-Request-ID"] = request_id_var.get()
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, error: RequestValidationError):
        # FastAPI's default response echoes the input, which holds personal data.
        details = [{"field": ".".join(str(p) for p in e["loc"][1:]), "problem": e["msg"]} for e in error.errors()]
        log_event("validation_failed", logging.WARNING, path=request.url.path,
                  problems=[e["type"] for e in error.errors()])
        return _error(422, "invalid_request", "The request is not valid.", details=details)

    @app.exception_handler(LLMError)
    async def model_failure(request: Request, error: LLMError):
        return _error(error.status, error.code, error.message)

    @app.post("/chat/collect", response_model=CollectResponse)
    async def chat_collect(body: CollectRequest, request: Request):
        state = request.app.state
        return await collection.collect(body, state.llm, state.metrics, state.settings.collection_deployment)

    @app.post("/chat/qa", response_model=QAResponse)
    async def chat_qa(body: QARequest, request: Request):
        state = request.app.state
        return await qa.answer(body, state.knowledge, state.llm, state.settings.qa_deployment)

    @app.get("/health")
    async def health(request: Request):
        knowledge = request.app.state.knowledge
        return {"status": "ok", "knowledge_base": {"topics": len(knowledge.topics),
                                                   "records": len(knowledge.records)}}

    @app.get("/metrics")
    async def metrics(request: Request):
        return request.app.state.metrics.snapshot()

    return app


app = create_app()
