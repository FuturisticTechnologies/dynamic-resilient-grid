// Governance guardrails for rg-drg-<env> (DRG-194).
//
// Every policy is assigned in audit mode first (DoNotEnforce): non-compliant
// resources are reported in Azure Policy and nothing is blocked. Set
// enforce = true once compliance is clean, to deny them.
