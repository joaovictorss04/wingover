"""Logging setup: rotating local file + console, always passed through redaction."""

from __future__ import annotations

import logging
import logging.handlers
import time
from pathlib import Path

from wingover.core.config import data_dir
from wingover.security.redact import RedactingFilter


def setup_logging(level: str = "INFO", retention_days: int = 7, to_file: bool = True) -> Path | None:
    root = logging.getLogger()
    root.setLevel(level.upper())
    for h in list(root.handlers):
        root.removeHandler(h)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s", "%H:%M:%S")
    console = logging.StreamHandler()
    console.setFormatter(fmt)
    console.addFilter(RedactingFilter())
    console.setLevel(logging.WARNING)
    root.addHandler(console)
    if not to_file or retention_days <= 0:
        return None
    log_dir = data_dir() / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    cutoff = time.time() - retention_days * 86400
    for old in log_dir.glob("wingover*.log*"):
        if old.stat().st_mtime < cutoff:
            old.unlink(missing_ok=True)
    path = log_dir / "wingover.log"
    fh = logging.handlers.TimedRotatingFileHandler(
        path, when="midnight", backupCount=retention_days, encoding="utf-8"
    )
    fh.setFormatter(fmt)
    fh.addFilter(RedactingFilter())
    root.addHandler(fh)
    return path
