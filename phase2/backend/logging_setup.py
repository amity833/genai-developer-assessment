"""Structured logging, request IDs and in-process metrics.

Names, ID numbers, card numbers and message text must never be passed to log_event.
"""
import json
import logging
import traceback
from collections import Counter
from contextvars import ContextVar
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")
logger = logging.getLogger("chatbot")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry = {
            "time": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "request_id": request_id_var.get(),
            "event": record.getMessage(),
            **getattr(record, "fields", {}),
        }
        return json.dumps(entry, ensure_ascii=False, default=str)


def setup_logging(log_dir: Path | None = None) -> None:
    formatter = JsonFormatter()
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    if log_dir:
        log_dir.mkdir(parents=True, exist_ok=True)
        handlers.append(RotatingFileHandler(log_dir / "backend.log", maxBytes=5_000_000, backupCount=3,
                                            encoding="utf-8"))
    for handler in logger.handlers[:]:
        logger.removeHandler(handler)
        handler.close()
    for handler in handlers:
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def log_event(event: str, level: int = logging.INFO, **fields) -> None:
    logger.log(level, event, extra={"fields": fields})


def log_exception(event: str, error: BaseException) -> None:
    """Log where an error happened without its message, which could quote user data."""
    frames = [f"{Path(f.filename).name}:{f.lineno}:{f.name}" for f in traceback.extract_tb(error.__traceback__)]
    log_event(event, logging.ERROR, error_type=type(error).__name__, trace=frames[-8:])


class Metrics:
    """Counters held per process: they reset on restart and differ between workers."""

    def __init__(self):
        self.requests = Counter()
        self.errors = Counter()
        self.events = Counter()
        self.tokens = Counter()
        self._latency_total = Counter()
        self._latency_max: dict[str, float] = {}

    def record_request(self, route: str, status: int, seconds: float) -> None:
        self.requests[route] += 1
        self._latency_total[route] += seconds
        self._latency_max[route] = max(seconds, self._latency_max.get(route, 0.0))
        if status >= 400:
            self.errors[f"http_{status}"] += 1

    def snapshot(self) -> dict:
        return {
            "requests": dict(self.requests),
            "errors": dict(self.errors),
            "events": dict(self.events),
            "tokens": dict(self.tokens),
            "latency_seconds": {
                route: {"average": round(self._latency_total[route] / count, 3),
                        "max": round(self._latency_max[route], 3)}
                for route, count in self.requests.items()
            },
        }
