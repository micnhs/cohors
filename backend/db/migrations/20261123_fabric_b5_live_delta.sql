-- PMS pilot - idempotent additive DDL for an existing database (generated, do not edit by hand):
-- python -m app.db_schema --guarded mirror_heartbeat device_master.change_count lot.change_count lot_exposure.change_count pms_plan_indicator.change_count signal.change_count case.change_count regulatory_report.change_count submission.change_count
-- Every statement is guarded (OBJECT_ID / sys.columns) and safe to rerun. It is the same DDL the backend's startup
-- migration (app.db_schema.migration_statements) emits for these objects, so a later deploy has nothing left to add.

IF OBJECT_ID(N'[pms].[mirror_heartbeat]', N'U') IS NULL
BEGIN
CREATE TABLE pms.mirror_heartbeat (
	heartbeat_id INTEGER NOT NULL, 
	beat_at DATETIME2 NOT NULL, 
	interval_seconds INTEGER NOT NULL, 
	stale_after_seconds INTEGER NOT NULL, 
	writer NVARCHAR(120) NULL, 
	PRIMARY KEY (heartbeat_id)
);
END
GO

IF NOT EXISTS (SELECT 1 FROM sys.columns WHERE object_id = OBJECT_ID(N'[pms].[device_master]') AND name = N'change_count')
    ALTER TABLE [pms].[device_master] ADD [change_count] INTEGER NULL
GO

IF NOT EXISTS (SELECT 1 FROM sys.columns WHERE object_id = OBJECT_ID(N'[pms].[lot]') AND name = N'change_count')
    ALTER TABLE [pms].[lot] ADD [change_count] INTEGER NULL
GO

IF NOT EXISTS (SELECT 1 FROM sys.columns WHERE object_id = OBJECT_ID(N'[pms].[lot_exposure]') AND name = N'change_count')
    ALTER TABLE [pms].[lot_exposure] ADD [change_count] INTEGER NULL
GO

IF NOT EXISTS (SELECT 1 FROM sys.columns WHERE object_id = OBJECT_ID(N'[pms].[pms_plan_indicator]') AND name = N'change_count')
    ALTER TABLE [pms].[pms_plan_indicator] ADD [change_count] INTEGER NULL
GO

IF NOT EXISTS (SELECT 1 FROM sys.columns WHERE object_id = OBJECT_ID(N'[pms].[signal]') AND name = N'change_count')
    ALTER TABLE [pms].[signal] ADD [change_count] INTEGER NULL
GO

IF NOT EXISTS (SELECT 1 FROM sys.columns WHERE object_id = OBJECT_ID(N'[pms].[case]') AND name = N'change_count')
    ALTER TABLE [pms].[case] ADD [change_count] INTEGER NULL
GO

IF NOT EXISTS (SELECT 1 FROM sys.columns WHERE object_id = OBJECT_ID(N'[pms].[regulatory_report]') AND name = N'change_count')
    ALTER TABLE [pms].[regulatory_report] ADD [change_count] INTEGER NULL
GO

IF NOT EXISTS (SELECT 1 FROM sys.columns WHERE object_id = OBJECT_ID(N'[pms].[submission]') AND name = N'change_count')
    ALTER TABLE [pms].[submission] ADD [change_count] INTEGER NULL
GO
