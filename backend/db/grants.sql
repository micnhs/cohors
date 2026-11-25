-- PMS pilot – Azure SQL database permissions, run as the Entra SQL admin:
--   * private SQL (default): Container Apps job `python -m app.jobs.sql_setup` (backend/db/grants.sql, started by postdeploy hook)
--   * public SQL: postprovision hook via sqlcmd
-- Variables: APP_IDENTITY_NAME, APP_IDENTITY_SID (0x… = client id as varbinary; avoids Graph lookup by FROM EXTERNAL PROVIDER)
-- Idempotent.

-- 1) Application identity (backend API, deadline-watch job, eudamed-gateway) – Entra-only, no SQL logins
IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = N'$(APP_IDENTITY_NAME)')
    CREATE USER [$(APP_IDENTITY_NAME)] WITH SID = $(APP_IDENTITY_SID), TYPE = E;
GO
ALTER ROLE db_datareader ADD MEMBER [$(APP_IDENTITY_NAME)];
ALTER ROLE db_datawriter ADD MEMBER [$(APP_IDENTITY_NAME)];
-- Pilot: backend creates/migrates its schema incl. ledger tables (CREATE TABLE ... WITH (LEDGER = ON [, APPEND_ONLY = ON])).
-- Phase 2: separate migration identity, remove db_ddladmin from the runtime identity.
ALTER ROLE db_ddladmin ADD MEMBER [$(APP_IDENTITY_NAME)];
GO
GRANT EXECUTE TO [$(APP_IDENTITY_NAME)];
-- Ledger verification endpoint GET /api/audit/verify -> sys.sp_verify_database_ledger_from_digest_storage
GRANT VIEW LEDGER CONTENT TO [$(APP_IDENTITY_NAME)];
GRANT VIEW DATABASE STATE TO [$(APP_IDENTITY_NAME)];
GO

-- 2) Auditor read-only role (Entra group can be added later: ALTER ROLE pms_auditor ADD MEMBER [<group>])
IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = N'pms_auditor' AND type = 'R')
    CREATE ROLE pms_auditor;
GO
ALTER ROLE db_datareader ADD MEMBER pms_auditor;
GRANT VIEW LEDGER CONTENT TO pms_auditor;
GRANT VIEW DATABASE STATE TO pms_auditor;
GO

-- 3) Fabric mirroring (see fabric/mirroring/README) – uses the SQL server's system-assigned managed identity
--    for change feed; the Fabric connection user needs CONTROL (or db_owner) on the database.
--    Uncomment and set the Entra principal used by the Fabric connection:
-- CREATE USER [fabric-mirroring-sp] FROM EXTERNAL PROVIDER;
-- GRANT CONTROL TO [fabric-mirroring-sp];
-- GO
