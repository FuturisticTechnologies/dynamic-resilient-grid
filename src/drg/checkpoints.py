"""Stage checkpoints for the nightly pipeline (DRG-202).

Each finished stage result is pickled under ``<report_dir>/checkpoints`` and
the manifest records which stages finished, and the fingerprint of the
configuration they ran with. A retry with ``resume=True`` reuses the stages
that finished under the same configuration and re-runs the rest. Once a stage
re-runs, every later stage re-runs too, because its inputs may have changed.

Only point ``resume`` at a checkpoint directory this pipeline wrote itself.

from __future__ import annotations

import hashlib
import json
import pickle
from collections.abc import Callable
from pathlib import Path
from typing import Any, TypeVar

from drg.utils.logging_utils import get_logger

log = get_logger(__name__)

T = TypeVar("T")
MANIFEST = "manifest.json"


def config_fingerprint(raw: dict[str, Any], equipment: dict[str, Any] | None) -> str:
    """Stable hash of the settings that every stage result depends on."""
    payload = json.dumps({"raw": raw, "equipment": equipment}, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class StageCheckpoints:
    """Runs pipeline stages and keeps their results on disk for a retry."""

    def __init__(self, directory: Path, fingerprint: str, *, resume: bool) -> None:
        self.dir = directory
        self.fingerprint = fingerprint
        self.resume = resume
        self.reused: list[str] = []
        self.rerun: list[str] = []
        self._completed: list[str] = self._read_completed() if resume else []

    def _read_completed(self) -> list[str]:
        path = self.dir / MANIFEST
        if not path.exists():
            return []
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if manifest.get("fingerprint") != self.fingerprint:
            log.info("configuration changed since the last run; re-running every stage")
            return []
        return list(manifest.get("completed", []))

    def run(self, name: str, fn: Callable[[], T]) -> T:
        """Return the stage result, from its checkpoint when it can be reused."""
        path = self.dir / f"{name}.pkl"
        if self.resume and name in self._completed and path.exists():
            with path.open("rb") as fh:
                value: T = pickle.load(fh)
            self.reused.append(name)
            log.info("stage %s: reusing the checkpoint from the previous run", name)
            return value

        # a re-run stage makes every later checkpoint stale: drop them before running
        if name in self._completed:
            self._completed = self._completed[: self._completed.index(name)]
            self._write_manifest()
        value = fn()
        self.rerun.append(name)
        self.dir.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as fh:
            pickle.dump(value, fh, protocol=pickle.HIGHEST_PROTOCOL)
        if name not in self._completed:
            self._completed.append(name)
        self._write_manifest()
        return value

    def _write_manifest(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        manifest = {"fingerprint": self.fingerprint, "completed": self._completed}
        (self.dir / MANIFEST).write_text(json.dumps(manifest, indent=2), encoding="utf-8")
