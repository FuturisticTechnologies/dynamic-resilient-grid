# Runbook: end-of-project platform handover and decommissioning (DRG-212)

When the project ends, the platform takes one of two paths. Both need sign-off before
anything changes.

| Path | What happens | Ends with |
|---|---|---|
| **Handover** | ownership, access, credentials and runbooks move to a new owner | the new owner runs the platform |
| **Decommission** | reports are archived, licensed-derived data is handled as the licence requires, identities are removed and the resources are deleted | nothing left running and nothing left to pay for |

## Sign-off

Each path needs both sign-offs, recorded in the rehearsal or handover record:

- **Project sponsor**: agrees the path and the new owner (handover) or the date (decommission).
- **Data Protection Officer (DPO)**: agrees how licensed-derived data is handled and signs
  off the deletion. The DPO's decision is final for anything touching the licence
  (see `docs/incident/contacts.md`).

Nothing in the decommission path runs until both are recorded. The sign-off table is in
`docs/runbooks/handover-record-template.md`.

## Scope

In scope: the Azure resource group `rg-drg-<env>`, the GitHub repository's environments and
OIDC identities, the Entra groups from `access-control.md`, and the documentation set.

Out of scope: the licensed Low Carbon London extract itself. It stays where the licence
puts it and is handled under `licensed-data.md`.

## Order of work

1. Sponsor and DPO agree the path (this runbook's sign-off).
2. Handover: transfer the items in *Handover* below, then the new owner confirms each one.
3. Decommission: rehearse on dev first, then run on the target environment, in the order
   in *Decommission*.

## Handover

The new owner receives each item below. The previous owner keeps access until the new
owner has confirmed all of them in writing.

### Ownership

- GitHub: the repository admin role and the `CODEOWNERS` entries (`.github/CODEOWNERS`)
  move to the new owner. Branch protection (`docs/runbooks/branch-protection.md`) stays on.
- Azure: the resource group's owner role moves to the new owner's Entra group, not a person.
- Cost and alerts: the `DRG_ALERT_EMAIL` repository variable (the `alertEmail` parameter, which
  drives the budget and the job alerts) changes to the new owner before the old address is
  removed.

### Access and credentials

- Entra groups Ops, ML and Viewers (`access-control.md`): replace the members with the new
  owner's team. Nobody is assigned a role directly.
- OIDC: no client secrets exist, so nothing needs rotating. Confirm the federated
  credentials (`github-oidc.md`) point at the new owner's repository.
- Key Vault: the OpenWeatherMap key is copied to the new owner's vault or re-issued by them.
  The old value is revoked afterwards.
- Storage keys: rotate them once the old owner has left (`storage-key-rotation.md`).

### Runbooks and on-call

- Walk through `docs/runbooks/` with the new owner, one runbook at a time, and record each
  one as read.
- Move the incident contacts in `docs/incident/contacts.md` to the new owner, including the
  DPO escalation path.
- Confirm that alerts reach the new owner: send a test notification from the action group.

## Handover checklist

The new owner signs each line. An item that is not done blocks the handover.

| # | Item | Done by | Confirmed by (new owner) | Date |
|---|---|---|---|---|
| 1 | GitHub admin and CODEOWNERS moved | | | |
| 2 | Resource group owner is the new owner's Entra group | | | |
| 3 | Budget and alert contacts changed | | | |
| 4 | Ops, ML and Viewers groups hold the new owner's team only | | | |
| 5 | No direct user role assignments (`scripts/check_direct_assignments.sh`) | | | |
| 6 | OpenWeatherMap key re-issued or copied, old value revoked | | | |
| 7 | Storage keys rotated | | | |
| 8 | Runbooks walked through and read | | | |
| 9 | Incident contacts and DPO path moved | | | |
| 10 | Test alert received by the new owner | | | |

## Decommission

Decommission removes the platform for good. It runs in this order, and each stage ends
with a check that the previous stage is complete.

1. **Freeze.** Stop the nightly job and the scale schedule (`nonprod-scale.yml`), disable
   the availability tests, and announce the end date to the users of the dashboard.
2. **Archive the reports.** See *Archive* below.
3. **Handle licensed-derived data.** See *Licensed-derived data* below. The DPO signs off
   before anything is deleted.
4. **Remove identities.** Delete the Entra group memberships, the federated credentials and
   the managed identity (`github-oidc.md`). Revoke the OpenWeatherMap key.
5. **Delete the resources.** Delete the resource group and check it is gone. The deletion
   order and the guard are in `scripts/decommission.py`.
6. **Close.** Record the completion, with the date and the sign-offs, in the handover record.

Decommission on production happens only after the same steps have been rehearsed on dev
and the rehearsal record is signed.

### Archive

- Copy `artifacts/reports/` (run reports, metrics, the sensitivity grid and the SHAP
  summary) to a read-only archive container in the storage account, with a retention
  period the sponsor sets.
- Copy the project documentation set (`docs/`) and the exported backlog (`BACKLOG.md`,
  `WORKLOG.csv`) to the same archive.
- Record the archive location and its checksum in the handover record. Check the archive
  opens before step 4.

### Licensed-derived data

The DPO decides, in writing, which of these applies to each dataset. The default is the
strictest option.

| Dataset | Default | Notes |
|---|---|---|
| Licensed Low Carbon London extract | Not copied or stored by this platform; it stays where the licence puts it | `licensed-data.md` |
| Aggregates written from the licensed extract (`neighbourhood_demand`, reports) | Delete from the platform | the licence may require deletion on end of use |
| Synthetic data and models | Archive, then delete | nothing licensed inside |

The DPO records the decision and the date. A dataset with no decision is not deleted and
not archived until one is recorded.
