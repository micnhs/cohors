// Automatic ledger digest storage (Azure SQL -> Blob, container 'sqldbledgerdigests' with WORM policy).
// Deployed after the SQL server's system-assigned identity got 'Storage Blob Data Contributor' on the account.
param sqlServerName string
param sqlDatabaseName string
param digestStorageBlobEndpoint string

resource sqlServer 'Microsoft.Sql/servers@2023-08-01' existing = {
  name: sqlServerName
}

resource database 'Microsoft.Sql/servers/databases@2023-08-01' existing = {
  parent: sqlServer
  name: sqlDatabaseName
}

resource ledgerDigest 'Microsoft.Sql/servers/databases/ledgerDigestUploads@2023-08-01' = {
  parent: database
  name: 'current'
  properties: {
    digestStorageEndpoint: digestStorageBlobEndpoint
  }
}
