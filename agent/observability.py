import json
import logging
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path
from threading import Lock


_CONFIG_LOCK = Lock()


class EventLog:
    def __init__(self, path: Path):
        path = path.resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        with _CONFIG_LOCK:
            self._logger = logging.getLogger(f"data_agent.events.{path}")
            self._logger.propagate = False
            self._logger.setLevel(logging.INFO)
            if not self._logger.handlers:
                self._logger.addHandler(
                    RotatingFileHandler(path, maxBytes=2_000_000, backupCount=3, encoding="utf-8")
                )

    def write(self, event: str, request_id: str, **fields: object) -> None:
        record = {"timestamp": datetime.now(timezone.utc).isoformat(), "event": event,
                  "request_id": request_id, **fields}
        self._logger.info(json.dumps(record, ensure_ascii=False))
