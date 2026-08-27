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
- Cost: the budget alert contacts (`alertEmail` in `infra/azure/parameters/dev.json`) change
  to the new owner before the old contacts are removed.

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
