// GitHub Actions -> Azure federated credentials for the workload identity.
// CI exchanges its short-lived OIDC token for an Azure token, so no client
// secret is created, stored or rotated (NFR-10).
param identityName string

@description('GitHub OIDC subjects allowed to federate, e.g. repo:<owner>/<repo>:environment:dev')
param subjects array

resource identity 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  name: identityName
}

// Azure applies federated credential changes one at a time per identity.
@batchSize(1)
resource githubCredentials 'Microsoft.ManagedIdentity/userAssignedIdentities/federatedIdentityCredentials@2023-01-31' = [
  for subject in subjects: {
    parent: identity
    name: 'gh-${replace(replace(subject, ':', '-'), '/', '-')}'
    properties: {
      issuer: 'https://token.actions.githubusercontent.com'
      subject: subject
      audiences: [
        'api://AzureADTokenExchange'
      ]
    }
  }
]
