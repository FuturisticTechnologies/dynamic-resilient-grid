# On-call contacts

Fill in the named people before this process is used for real. The roles below are required, the names are not yet filled in.

| Role | Responsibility | Contact |
|---|---|---|
| Incident lead (on call) | Owns the incident until it is closed | `<name and phone>` |
| DevOps engineer | Infrastructure, deploys, rollback | `<name and phone>` |
| ML engineer | Model serving, pipeline and gate | `<name and phone>` |
| Analyst or planning lead | Business impact and communication to users | `<name and phone>` |
| Data Protection Officer (DPO) | Any possible licence breach or personal data issue | `<name and email>` |

## DPO escalation path

1. Any team member who suspects a licence breach or a personal data issue informs the incident lead straight away.
2. The incident lead raises a Sev1 and contacts the DPO within one hour.
3. The DPO decides whether the licence owner or the regulator must be told. Nobody else contacts them.
4. The incident is not closed until the DPO has recorded the decision.
