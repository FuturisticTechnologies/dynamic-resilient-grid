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


def acquire_run_lock(directory: Path) -> Path:
    """Create the lock file exclusively, so only one run can hold it."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / LOCK_NAME
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError as exc:
        raise RunLockHeld(f"{path} is held by another run") from exc
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump({"pid": os.getpid(), "started": time.time()}, fh)
    return path


def release_run_lock(directory: Path) -> None:
    (directory / LOCK_NAME).unlink(missing_ok=True)


def _is_stale(path: Path, stale_after_s: float) -> bool:
    return time.time() - path.stat().st_mtime > stale_after_s


def acquire_or_clear_stale(directory: Path, stale_after_s: float = STALE_AFTER_S) -> Path:
    """Take the lock, clearing it first when the holder died long ago."""
    lock = directory / LOCK_NAME
    if lock.exists() and _is_stale(lock, stale_after_s):
        lock.unlink(missing_ok=True)
    return acquire_run_lock(directory)


@contextmanager
def run_lock(directory: Path) -> Iterator[Path]:
    """Hold the run lock for the duration of a pipeline run."""
    lock = acquire_or_clear_stale(directory)
    try:
        yield lock
    finally:
        release_run_lock(directory)


def publish_file(src: Path, dst: Path) -> None:
    """Copy a finished file to its live path in one replace."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".tmp")
    with open(src, "rb") as fin, open(tmp, "wb") as fout:
        shutil.copyfileobj(fin, fout)
        fout.flush()
        os.fsync(fout.fileno())
    os.replace(tmp, dst)


def publish_directory(staging: Path, live: Path) -> None:
    """Swap a finished staging directory into the live path."""
    old = live.with_name(live.name + ".old")
    if old.exists():
        shutil.rmtree(old)
    if live.exists():
        os.replace(live, old)
    try:
        os.replace(staging, live)
    except OSError:
        if old.exists():
            os.replace(old, live)
        raise
    if old.exists():
        shutil.rmtree(old)
