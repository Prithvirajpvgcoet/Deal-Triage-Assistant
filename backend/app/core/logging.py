"""Structured logging with scan_id and deal_id context."""

from __future__ import annotations

import contextvars
import logging

scan_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("scan_id", default="-")
deal_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("deal_id", default="-")


class ContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.scan_id = scan_id_var.get()
        record.deal_id = deal_id_var.get()
        return True


def configure_logging(level: int = logging.INFO) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s %(levelname)s [scan=%(scan_id)s deal=%(deal_id)s] %(name)s: %(message)s"
        )
    )
    handler.addFilter(ContextFilter())
    root = logging.getLogger()
    if not any(isinstance(f, ContextFilter) for h in root.handlers for f in h.filters):
        root.handlers.clear()
        root.addHandler(handler)
    root.setLevel(level)
