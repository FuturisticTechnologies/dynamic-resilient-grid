// Deploys the operations workbook (DRG-175) onto the Application Insights component.
param location string
param tags object
param appInsightsId string

resource workbook 'Microsoft.Insights/workbooks@2022-04-01' = {
  name: guid(appInsightsId, 'drg-operations')
  location: location
  tags: tags
  kind: 'shared'
  properties: {
    displayName: 'DRG operations'
    category: 'workbook'
    sourceId: appInsightsId
    serializedData: loadTextContent('workbook.json')
  }
}

output workbookId string = workbook.id
