#!/usr/bin/env bash
# Cost-control check (DRG-177). Confirms that idle capacity really is idle:
#   - the API Container App can scale to zero (minReplicas = 0)
#   - the Azure ML cpu-cluster and cpu-lowpri clusters idle at zero nodes (DRG-206)
#   - at most one blue/green deployment is left behind on drg-forecast
# usage: verify_scale_to_zero.sh <resource-group> <environment>
set -uo pipefail

RG=${1:?usage: verify_scale_to_zero.sh <resource-group> <environment>}
ENV=${2:?usage: verify_scale_to_zero.sh <resource-group> <environment>}
WS="mlw-drg-${ENV}"
fail=0

check() {  # check <label> <actual> <expected-or-max> <mode: eq|le>
  local label=$1 actual=$2 limit=$3 mode=$4
  if [[ "$mode" == "eq" && "$actual" == "$limit" ]] || [[ "$mode" == "le" && "$actual" -le "$limit" ]]; then
    echo "OK   $label = $actual"
  else
    echo "FAIL $label = $actual (needs $mode $limit)"
    fail=1
  fi
}

min=$(az containerapp show -n "ca-drg-${ENV}-api" -g "$RG" \
        --query properties.template.scale.minReplicas -o tsv)
check "API minReplicas" "$min" 0 eq

nodes=$(az ml compute show -n cpu-cluster -g "$RG" -w "$WS" \
          --query properties.properties.scaleSettings.minNodeCount -o tsv)
check "cpu-cluster minNodeCount" "$nodes" 0 eq

lowpri=$(az ml compute show -n cpu-lowpri -g "$RG" -w "$WS"            --query properties.properties.scaleSettings.minNodeCount -o tsv)
check "cpu-lowpri minNodeCount" "$lowpri" 0 eq

slots=$(az ml online-deployment list --endpoint-name drg-forecast -g "$RG" -w "$WS" \
          --query "length([])" -o tsv)
check "drg-forecast deployments" "$slots" 1 le

exit $fail
