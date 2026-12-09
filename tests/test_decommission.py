"""Decommission guards (DRG-212): prod is never deleted by the script, and nothing runs
without every guard."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "decommission.py"


def _load():
    spec = importlib.util.spec_from_file_location("decommission", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_prod_is_refused_even_with_every_guard_given():
    decom = _load()

    with pytest.raises(decom.GuardError):
        decom.check_guards("prod", "rg-drg-prod", rehearsal_signed=True, archive_checked=True)


def test_dev_needs_the_group_name_the_rehearsal_and_the_archive_check():
    decom = _load()

    decom.check_guards("dev", "rg-drg-dev", rehearsal_signed=True, archive_checked=True)  # all given: ok
    with pytest.raises(decom.GuardError):
        decom.check_guards("dev", "rg-drg-test", rehearsal_signed=True, archive_checked=True)
    with pytest.raises(decom.GuardError):
        decom.check_guards("dev", "rg-drg-dev", rehearsal_signed=False, archive_checked=True)
    with pytest.raises(decom.GuardError):
        decom.check_guards("dev", "rg-drg-dev", rehearsal_signed=True, archive_checked=False)


def test_the_resource_group_is_deleted_last_after_the_checks():
    decom = _load()

    labels = [step.label for step in decom.plan("dev")]

    assert labels[-2:] == ["delete the resource group", "confirm the group is gone"]
    assert labels[0].startswith("freeze")
