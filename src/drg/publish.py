"""Atomic publishing and a run lock for the shared artifact volume (DRG-196).

Pipeline outputs are written to a staging directory and swapped into place in
one rename, so a reader never sees a half-written file. A run lock stops two
pipeline runs writing the same artifacts at once.

from __future__ import annotations

import json
import os
import shutil
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

LOCK_NAME = "run.lock"
STALE_AFTER_S = 6 * 3600


class RunLockHeld(RuntimeError):
    """Another pipeline run holds the lock on this artifact directory."""
