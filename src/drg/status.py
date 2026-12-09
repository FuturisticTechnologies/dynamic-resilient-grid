"""Data freshness and maintenance status (DRG-211).

The pipeline and the release workflows write one small JSON file. The dashboard shows
a banner from it, and /health reports the freshness. Writes are atomic, so a reader
never sees a half-written file.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timezone
from pathlib import Path

STATES = ("ok", "refreshing", "failed", "maintenance")
STATUS_FILE = "status.json"


@dataclass(frozen=True)
class DataStatus:
    state: str = "ok"
    message: str = ""
    # when this state was written, UTC ISO 8601
    updated_at: str = ""
    # UTC ISO 8601 of the last refresh that finished successfully
    last_successful_refresh: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_status(path: Path) -> DataStatus | None:
    """The stored status, or None when the file is missing or unreadable."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    known = {f.name for f in fields(DataStatus)}
    return DataStatus(**{k: v for k, v in data.items() if k in known})


def write_status(path: Path, state: str, message: str = "") -> DataStatus:
    """Record a state. ``ok`` also stamps the time of the last successful refresh.

    Other states keep the previous successful-refresh time, so a failed run still
    tells readers when the data was last good.
    """
    if state not in STATES:
        raise ValueError(f"unknown status state {state!r}; expected one of {STATES}")
    path = Path(path)
    previous = read_status(path)
    last_ok = previous.last_successful_refresh if previous else None
    now = utc_now()
    if state == "ok":
        last_ok = now
    status = DataStatus(state=state, message=message, updated_at=now, last_successful_refresh=last_ok)

    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".status-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(status.to_dict(), fh, indent=2)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    return status
