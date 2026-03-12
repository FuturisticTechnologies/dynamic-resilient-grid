// Governance guardrails for rg-drg-<env> (DRG-194).
//
// Every policy is assigned in audit mode first (DoNotEnforce): non-compliant
// resources are reported in Azure Policy and nothing is blocked. Set
// enforce = true once compliance is clean, to deny them.

@description('Environment name, used to name the policy assignments.')
param environmentName string

@description('false = audit only (DoNotEnforce); true = deny non-compliant resources.')
param enforce bool = false

var enforcementMode = enforce ? 'Default' : 'DoNotEnforce'
var effect = enforce ? 'Deny' : 'Audit'
