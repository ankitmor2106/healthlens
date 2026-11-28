"""Standalone analysis worker process: ``python -m app.worker``.

Use this in production instead of the embedded worker so that OCR and embedding workloads never
block the API server.
"""

from __future__ import annotations

import signal
import threading

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.services.jobs import worker_loop


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    worker_loop(stop)


if __name__ == "__main__":
    main()
