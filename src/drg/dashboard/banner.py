"""Text for the dashboard's data-status banner (DRG-211).

Every banner carries an icon and words, so the meaning does not depend on colour.
The level only picks the Streamlit box (info or warning).
"""

from __future__ import annotations

from drg.status import DataStatus


def _when(status: DataStatus) -> str:
    return status.last_successful_refresh or "an unknown time"


def banner_for(status: DataStatus | None) -> tuple[str, str, str]:
    """(level, icon, text) for the current data state."""
    if status is None:
        return ("warning", "❔", "Data status is unknown. The figures below may be out of date.")
    if status.state == "ok":
        return ("info", "🕒", f"Data last refreshed {_when(status)} (UTC).")
    if status.state == "refreshing":
        return ("info", "🔄", f"A refresh is running. The figures show data from {_when(status)} (UTC).")
    if status.state == "failed":
        return ("warning", "⚠️", f"The last refresh failed. The figures show data from {_when(status)} (UTC).")
    if status.state == "maintenance":
        note = f": {status.message}" if status.message else ""
        return ("warning", "🛠️", f"Planned maintenance{note}. The figures show data from {_when(status)} (UTC).")
    return ("warning", "❔", "Data status is unknown. The figures below may be out of date.")
