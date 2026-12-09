# Handover and decommission record (template)

Copy this file to `docs/handover/<env>-<YYYY-MM-DD>.md` for each rehearsal, handover or
decommission. The rehearsal of the decommission path on dev is recorded the same way, and
the real decommission cannot start until its rehearsal record is signed (DRG-212).

## 1. Path and scope

| Field | Value |
|---|---|
| Path | Handover / Decommission / Rehearsal (dev) |
| Environment | dev / test / prod |
| Resource group | |
| Date of the run | |
| Runbook version | `docs/runbooks/handover-and-decommission.md` at commit |

## 2. Sign-off

| Role | Name | Decision | Date |
|---|---|---|---|
| Project sponsor | | agree / refuse | |
| Data Protection Officer | | agree / refuse, with conditions | |

Conditions recorded by the DPO:

-

## 3. Licensed-derived data decisions

| Dataset | Decision (archive / delete / not held) | DPO reference | Date |
|---|---|---|---|
| | | | |

## 4. Archive

| Item | Location | Checksum | Opened and checked by | Date |
|---|---|---|---|---|
| Reports (`artifacts/reports/`) | | | | |
| Documentation and backlog exports | | | | |

## 5. Steps run

| # | Step (from the runbook or `scripts/decommission.py --env <env>`) | Result | Time |
|---|---|---|---|
| 1 | Freeze | | |
| 2 | Archive | | |
| 3 | Licensed-derived data | | |
| 4 | Identities | | |
| 5 | Delete the resource group | | |
| 6 | Close | | |

Anything that did not go to plan, and what was done about it:

-

## 6. Closure

- Handover: every line of the checklist in the runbook is signed by the new owner.
- Decommission: the resource group is gone (`az group exists -n <rg>` returns `false`)
  and the Entra groups and federated credentials have been removed.

Closed by (name, date):
