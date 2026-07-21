#!/usr/bin/env bash
# Fails when a person holds a role on the DRG resource group directly (DRG-208).
# Access to logs and monitoring is meant to come through the Ops, ML and Viewers
# groups only, so any direct user assignment is listed and the check fails.
#   usage: check_direct_assignments.sh <resource-group>
set -uo pipefail

RG=${1:?usage: check_direct_assignments.sh <resource-group>}

direct=$(az role assignment list --resource-group "$RG" --all \
           --query "[?principalType=='User'].{role:roleDefinitionName, user:principalName, scope:scope}" \
           -o tsv)

if [[ -n "$direct" ]]; then
  echo "direct user assignments in $RG (remove them and add the person to a group):"
  echo "$direct"
  exit 1
fi
echo "OK: no direct user assignments in $RG"
