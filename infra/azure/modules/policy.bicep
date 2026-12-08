// Azure Policy guardrail: resources in this resource group may only be created
// in the approved regions. It uses the built-in "Allowed locations" definition,
// so nothing outside UK South can be deployed by mistake (DRG-174).
@description('Regions that resources in this resource group may use.')
param allowedLocations array = [
  'uksouth'
]

var allowedLocationsDefinition = '/providers/Microsoft.Authorization/policyDefinitions/e56962a6-4747-49cd-b67b-bf8b01975c4c'

resource regionPolicy 'Microsoft.Authorization/policyAssignments@2022-06-01' = {
  name: 'drg-uk-region-only'
  properties: {
    displayName: 'DRG resources in UK South only'
    description: 'Blocks resources outside the approved regions (data residency).'
    policyDefinitionId: allowedLocationsDefinition
    enforcementMode: 'Default'
    parameters: {
      listOfAllowedLocations: {
        value: allowedLocations
      }
    }
  }
}
