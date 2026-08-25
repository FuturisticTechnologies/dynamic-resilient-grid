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
