#!/usr/bin/env bash
# Submit the DRG training job on low-priority nodes (DRG-206).
#
# Low-priority nodes are cheaper but Azure can take them back at any time. A job that
# is preempted is resubmitted on the same cluster. After MAX_PREEMPTIONS preemptions it
# moves to the dedicated cluster, where it runs to completion.
#
#   usage: submit_training.sh <resource-group> <workspace>
#   env:   MAX_PREEMPTIONS (default 2)
set -uo pipefail

RG=${1:?usage: submit_training.sh <resource-group> <workspace>}
WS=${2:?usage: submit_training.sh <resource-group> <workspace>}
MAX_PREEMPTIONS=${MAX_PREEMPTIONS:-2}
LOW_PRIORITY=cpu-lowpri
DEDICATED=cpu-cluster
JOB_FILE=infra/aml/train-job.yml

compute=$LOW_PRIORITY
preemptions=0

while true; do
  job=$(az ml job create -f "$JOB_FILE" -g "$RG" -w "$WS" \
          --set "compute=azureml:$compute" --query name -o tsv) || exit 1
  echo "submitted $job on $compute (preemptions so far: $preemptions)"

  az ml job stream -n "$job" -g "$RG" -w "$WS" >/dev/null 2>&1
  status=$(az ml job show -n "$job" -g "$RG" -w "$WS" --query status -o tsv)
  detail=$(az ml job show -n "$job" -g "$RG" -w "$WS" \
             --query "properties.status_detail" -o tsv 2>/dev/null || true)

  if [[ "$status" == "Completed" ]]; then
    echo "$job completed"
    exit 0
  fi

  if [[ "$detail" != *[Pp]reempt* ]]; then
    echo "$job ended with status $status (not a preemption): $detail" >&2
    exit 1
  fi

  # dedicated nodes are not preempted, so a preemption there means something else is wrong
  if [[ "$compute" == "$DEDICATED" ]]; then
    echo "$job was preempted on dedicated nodes; stopping" >&2
    exit 1
  fi

  preemptions=$((preemptions + 1))
  if (( preemptions >= MAX_PREEMPTIONS )); then
    echo "$preemptions preemptions: moving to dedicated nodes ($DEDICATED)" >&2
    compute=$DEDICATED
  fi
done
