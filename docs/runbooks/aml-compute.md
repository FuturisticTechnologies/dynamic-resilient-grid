# Runbook: AML training compute guardrails

Retraining runs on Azure ML (`infra/aml/train-job.yml`) with three guardrails (DRG-206).

## Clusters

| Cluster | Priority | Used for |
|---|---|---|
| `cpu-lowpri` | low priority | default for every retraining run |
| `cpu-cluster` | dedicated | fallback after repeated preemptions |

Both clusters scale to zero nodes when idle (`minNodeCount: 0`, 10 minute idle timeout).
`scripts/verify_scale_to_zero.sh` checks this for both.

## Preemption and fallback

Low-priority nodes can be taken back by Azure. `scripts/submit_training.sh` submits the
job on `cpu-lowpri`. A preempted job is resubmitted on the same cluster. After
`MAX_PREEMPTIONS` (default 2) preemptions the job moves to `cpu-cluster`. A preemption on
dedicated nodes stops the script, because dedicated nodes are not preempted and the cause
needs a look.

The script recognises a preemption from the job's `status_detail` containing "preempt".
If Azure changes that wording, update the check in the script.

## Time limit

Every job has `limits.timeout: 7200` (2 hours). Azure cancels a job at the limit.
`alert-drg-aml-job-over-limit` (severity 2) fires when a job has started more than 2 hours
ago and has no completed, failed or cancelled event. That means the cancel did not happen,
so check the cluster and the job in the Azure ML studio.

The alert reads `AmlComputeJobEvent`. After the first deployment, run the query in the
workspace and fix any column name that differs, as `observability.md` describes.

## vCPU quota

`.github/workflows/aml-quota.yml` runs `scripts/check_aml_quota.sh` every Monday. It fails
when fewer than 8 DSv2 vCPUs are free (2 nodes of `Standard_DS3_v2`). When it fails, request
a quota increase in the Azure portal (Subscriptions > Usage + quotas) before the next run.
