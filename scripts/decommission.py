"""Plan (and, when asked, run) the decommission of one DRG environment (DRG-212).

Dry run by default. The plan prints the steps in the order the runbook gives them.
``--execute`` runs them, and only when every guard passes:

  * the environment is not prod (prod is decommissioned by hand, after a rehearsal);
  * ``--confirm`` repeats the resource group name, so a typo cannot delete the wrong group;
  * ``--rehearsal-signed`` is given, which means the dev rehearsal and its sign-off exist;
  * ``--archive-checked`` is given, which means the archive opened and its checksum matched.

    python scripts/decommission.py --env dev
    python scripts/decommission.py --env dev --execute --confirm rg-drg-dev \
        --rehearsal-signed --archive-checked
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from dataclasses import dataclass


class GuardError(RuntimeError):
    """A decommission guard failed; nothing was run."""


@dataclass(frozen=True)
class Step:
    label: str
    command: str


def resource_group(env: str) -> str:
    return f"rg-drg-{env}"


def plan(env: str) -> list[Step]:
    """The steps in runbook order. Deletion is the last step, after the checks."""
    rg = resource_group(env)
    return [
        Step("freeze: stop the nightly job", f"az containerapp job stop -g {rg} -n cj-drg-{env}-pipeline"),
        Step("identities: no direct user roles left", f"bash scripts/check_direct_assignments.sh {rg}"),
        Step("delete the resource group", f"az group delete -n {rg} --yes --no-wait"),
        Step("confirm the group is gone", f"az group wait -n {rg} --deleted"),
    ]


def check_guards(
    env: str,
    confirm: str | None,
    rehearsal_signed: bool,
    archive_checked: bool,
) -> None:
    """Raise GuardError unless the environment may be decommissioned now."""
    if env == "prod":
        raise GuardError("prod is decommissioned by hand after a rehearsal, not by this script")
    if confirm != resource_group(env):
        raise GuardError(f"--confirm must be {resource_group(env)!r}")
    if not rehearsal_signed:
        raise GuardError("the dev rehearsal and its sign-off must exist (--rehearsal-signed)")
    if not archive_checked:
        raise GuardError("the archive must be checked before deletion (--archive-checked)")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--env", required=True, choices=["dev", "test", "prod"])
    parser.add_argument("--execute", action="store_true", help="run the steps (default: print the plan)")
    parser.add_argument("--confirm", help="the resource group name, repeated")
    parser.add_argument("--rehearsal-signed", action="store_true")
    parser.add_argument("--archive-checked", action="store_true")
    args = parser.parse_args()

    steps = plan(args.env)
    for i, step in enumerate(steps, 1):
        print(f"{i}. {step.label}\n   $ {step.command}")

    if not args.execute:
        print("\ndry run: nothing was changed. Add --execute with the guards to run the plan.")
        return 0

    try:
        check_guards(args.env, args.confirm, args.rehearsal_signed, args.archive_checked)
    except GuardError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2

    for step in steps:
        print(f"running: {step.label}")
        result = subprocess.run(step.command, shell=True, check=False)
        if result.returncode != 0:
            print(f"stopped at: {step.label}", file=sys.stderr)
            return result.returncode
    return 0


if __name__ == "__main__":
    sys.exit(main())
