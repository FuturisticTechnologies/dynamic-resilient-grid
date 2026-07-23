# Runbook: access to DRG logs and monitoring

Logs and monitoring data are reached through three Entra groups only (DRG-208). No person
is assigned a role directly on the workspace or the resource group.

## Groups and roles

| Group | Role | Scope | What it can do |
|---|---|---|---|
| Ops (`DRG_OPS_GROUP_ID`) | Log Analytics Reader | log workspace | query the log tables |
| ML (`DRG_ML_GROUP_ID`) | Log Analytics Reader | log workspace | query the log tables for training runs |
| Viewers (`DRG_VIEWERS_GROUP_ID`) | Workbook Reader, Monitoring Reader | resource group | open the workbooks and see the resources in them |

Viewers cannot query the log tables. The workbooks show the figures they need.

The roles are assigned by `infra/azure/modules/access.bicep`. The group object ids are
passed as parameters to `infra/azure/main.bicep`. An empty id skips that assignment.

## Adding or removing someone

1. Add or remove them in the Entra group, not in Azure role assignments.
2. Confirm with `scripts/check_direct_assignments.sh <resource-group>`. It must report no
   direct user assignments.

## Quarterly review

`.github/workflows/rbac-review.yml` runs on the first day of each quarter. It:

- fails if any person holds a role on the resource group directly, and lists them;
- saves the membership of the three groups as an artifact (`access-review`, kept 400 days).

The reviewer checks each name against the current team, removes anyone who has left or
changed role, and records the sign-off with the artifact. A failed run is the signal to
fix the direct assignment before the review is signed.

## Break-glass

Owner access on the subscription is held outside this repository and is not used for
routine work. Any use of it is recorded in the incident log (`docs/incident/`).
