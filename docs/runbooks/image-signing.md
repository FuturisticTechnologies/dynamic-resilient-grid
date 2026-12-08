# Image signing and verification (DRG-200)

The deploy workflow signs `drg-api`, `drg-dashboard` and `drg-pipeline` by digest with cosign, keyless, using the workflow's GitHub OIDC identity. Build provenance is attached as an SLSA attestation.

Before the rollout, the workflow:

1. verifies each image signature against this repository's workflow identity
2. verifies the provenance attestation
3. stops the deploy if either check fails, or if no digests were resolved

To check an image by hand:

```bash
cosign verify --certificate-identity-regexp "^https://github.com/FuturisticTechnologies/dynamic-resilient-grid/" \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com <registry>/drg-api@<digest>
```
