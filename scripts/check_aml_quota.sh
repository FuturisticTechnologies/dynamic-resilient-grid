#!/usr/bin/env bash
# Weekly vCPU quota check for the AML training cluster (DRG-206).
# The cluster needs MAX_NODES x vCPUs-per-node of the DSv2 family free before a
# retraining run can scale up. Exits 1 when the headroom is too small.
#   usage: check_aml_quota.sh <location> [min-free-vcpus]
set -uo pipefail

LOC=${1:?usage: check_aml_quota.sh <location> [min-free-vcpus]}
MIN_FREE=${2:-8}          # 2 nodes x 4 vCPUs (Standard_DS3_v2)
FAMILY=standardDSv2Family

read -r used limit < <(az vm list-usage -l "$LOC" \
  --query "[?name.value=='$FAMILY'] | [0].[currentValue, limit]" -o tsv)
if [[ -z "${used:-}" || -z "${limit:-}" ]]; then
  echo "could not read the $FAMILY quota in $LOC" >&2
  exit 1
fi

free=$((limit - used))
echo "$FAMILY in $LOC: $used of $limit vCPUs used, $free free (need $MIN_FREE)"
if (( free < MIN_FREE )); then
  echo "FAIL: request a quota increase before the next retraining run" >&2
  exit 1
fi
echo "OK"
