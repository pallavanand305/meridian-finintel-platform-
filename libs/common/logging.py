"""Structured JSON logging with tenant and request context propagation."""

from __future__ import annotations

import logging
import sys
from typing import Any

import structlog

from libs.common.config import get_settings


def configure_logging(service_name: str | None = None, level: str | None = None) -> None:
    settings = get_settings()
    log_level = (level or settings.log_level).upper()
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=getattr(logging, log_level, logging.INFO),
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, log_level, logging.INFO)
        ),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )
    structlog.contextvars.bind_contextvars(service=service_name or settings.service_name)


def get_logger(name: str | None = None) -> Any:
    return structlog.get_logger(name)


def bind_request_context(**kwargs: Any) -> None:
    """Bind request/tenant context to every subsequent log line in this task."""
    structlog.contextvars.bind_contextvars(**{k: v for k, v in kwargs.items() if v is not None})
