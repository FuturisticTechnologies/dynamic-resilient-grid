# Outbound allow-list (DRG-238)

DRG containers and AML jobs may reach only the external services listed in
`infra/azure/egress-allowlist.json`. Azure Firewall denies everything else and logs
it. This runbook covers how the allow-list is built, how to change it, how to test
that it blocks, and what to do when the blocked-request alert fires.

## What enforces it

| Piece | Where | What it does |
|---|---|---|
| Allow-list | `infra/azure/egress-allowlist.json` | The single source of truth. Version-controlled, reviewed by DevOps (`/infra/` in CODEOWNERS). |
| Firewall | `infra/azure/modules/firewall.bicep` | Azure Firewall Standard with one application rule built from the JSON, HTTPS on 443 only, from the Container Apps subnet. Logs to the workspace. |
| Routing | `infra/azure/modules/network.bicep` | Route table with `0.0.0.0/0` pointing at the firewall (`10.40.3.4`), attached to `snet-aca`. |
| Alert | `infra/azure/modules/egress-alerts.bicep` | Fires when any request is denied in a 15-minute window. Threshold is a parameter, default 0. |
| Drift check | `scripts/check_egress_allowlist.py`, `.github/workflows/egress-allowlist.yml` | Fails a PR that adds an external host to `src/` or `configs/` without an allow-list entry. |

All of it is deployed only when `networkIsolation` is `true`. Without it the apps
have no firewall in the path, and the allow-list does nothing.

## Entry types

Each entry has a `source`, which says why it is there:

- `app`: called by DRG code or config. The drift check verifies this.
- `platform`: needed by Azure services the apps run on (registry, storage, Key Vault, monitoring, Container Apps images). Not called from `src/`.
- `build`: needed at image build time (PyPI).

`ignored_hosts` lists hosts that appear in code as documentation links, not as request targets.

## Adding an external source

1. Add an `app` entry to `infra/azure/egress-allowlist.json` with the exact host and the ticket that needs it. Wildcards (`*.example.com`) cover subdomains only, not the bare domain.
2. Run the drift check locally: `python scripts/check_egress_allowlist.py`.
3. Put both changes in the same pull request, so the reviewer sees the source and its allow-list entry together.
4. The DevOps team reviews the change (CODEOWNERS). Do not merge an allow-list change that only widens access without a named source.

## Removing an entry

Remove the entry in the same change that removes the code that calls it. The drift check warns about `app` entries that nothing calls.

## Testing that a blocked call is blocked and logged

Run from a running container in the Container Apps environment. A shell in the app's
container works, or use a one-off job.

```bash
# Allowed host: should succeed
curl -sS -m 10 -o /dev/null -w '%{http_code}\n' https://api.open-meteo.com/v1/forecast

# Host not on the list: should fail with a connection error or timeout
curl -sS -m 10 https://example.com
```

Then check the firewall logged the denial in the workspace. Give it a few minutes to ingest:

```kusto
AZFWApplicationRule
| where TimeGenerated > ago(30m)
| where Action == "Deny"
| project TimeGenerated, Fqdn, Action, SourceIp
| order by TimeGenerated desc
```

The blocked-request alert (`alert-drg-egress-denied`) should also fire within about
five minutes. Its default threshold is any denial.

## Running the drift check and its tests

Run both before opening a PR that touches `src/`, `configs/` or the allow-list:

```
python scripts/check_egress_allowlist.py
python -m pytest tests/test_check_egress_allowlist.py -q
```

The first fails if code calls an https host that the allow-list does not cover. The second covers the matching rule (exact and wildcard, including lookalike hosts) and the pass and fail paths of the check, on a temporary tree, so it never reads the real allow-list.

## Responding to the alert

1. Open the denial in the query above and read the `Fqdn` and `SourceIp`.
2. If it is a legitimate source that is missing: add the entry through the process above. Do not turn the firewall off.
3. If it is unexpected, treat it as a possible data-exfiltration attempt, or a bug that sends data to an unknown host. Raise it with the on-call DevOps engineer and the data owner before changing anything.
4. Record the outcome in the incident log (`docs/incident/`).

## Known limits

- **Not yet validated in Azure.** The Bicep has not been deployed or what-if'd against a real subscription. The first real check is `infra-whatif.yml` on a pull request, then a deploy to a non-production environment.
- **Container Apps platform traffic.** Routing a Container Apps subnet through a firewall can require more platform endpoints than the list above. Check Microsoft's current Container Apps egress requirements before the first deploy, and add any missing `platform` entries.
- **Cost.** Azure Firewall Standard has a fixed hourly charge plus data processing. It is the largest new cost in this change and should be included in the cost review (`docs/runbooks/cost-controls.md`).
- **Single firewall, fixed private IP.** The route assumes the firewall is at `10.40.3.4`. If the firewall subnet changes, change `firewallPrivateIp` in `network.bicep` too.
- **AML managed network isolation** is not covered. This change routes the Container Apps subnet only. AML compute needs its own egress control, which the ticket allows as an alternative.
