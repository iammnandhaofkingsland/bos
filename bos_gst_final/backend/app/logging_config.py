"""JSON logs on Cloud Run (picked up by Cloud Logging with severity); plain logs locally."""
from __future__ import annotations

import json
import logging
import sys

from app.config import get_settings


class CloudJson(logging.Formatter):
    def format(self, r: logging.LogRecord) -> str:
        d = {"severity": r.levelname, "message": r.getMessage(), "logger": r.name}
        if r.exc_info:
            d["stack_trace"] = self.formatException(r.exc_info)
        return json.dumps(d, ensure_ascii=False)


def setup() -> None:
    s = get_settings()
    h = logging.StreamHandler(sys.stdout)
    h.setFormatter(CloudJson() if s.is_prod else logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.handlers[:] = [h]
    root.setLevel(s.log_level)
