/* 019_the_interval_has_a_history.sql
   ---------------------------------------------------------------------------
   What the sampling interval has been, not only what it is.

     vat_sampling_interval_log     one row per change, append only
     vw_vat_sampling_interval_log  what the QC Sampling tab draws
     usp_vat_interval_set          records the change it has just made

   WHY A SECOND TABLE. vat_sampling_interval answers "what is the rate right
   now", with [vat] as its primary key, and that question is asked every 60
   seconds by usp_raise_due_requests, which both applications call, and again
   by vw_vat_count_origin and vw_vat_sampling_status. Turning that table into a
   log would take its key away, so nothing would guarantee one rate per vat any
   more, every one of those readers would have to find the newest row instead
   of reading a row, and a duplicate or mistyped log row could change what the
   plant is actually sampled at. The setting and the record of it are two
   different things with two different keys and two different lifetimes.

   NOTHING ELSE CHANGES. The setting table keeps its shape, so every shared
   object goes on reading it exactly as before and Production Data Manager
   needs no new release: it is not granted this log and has no use for it.

   WHY IT IS NEEDED AT ALL. Until now nothing recorded what the interval was
   last month, so the tab's rate line was MEASURED, reconstructed from how far
   apart the tests happened to fall. That is not the rate anybody set: around
   half of QC's tests are the +-3 walk out of a failure, which dragged the line
   to one in three on a vat set to one in 25. A recorded rate is the only
   honest version of that chart.

   WHERE EACH CHANGE HAPPENED. The time alone cannot be drawn against a row of
   electrodes, so each row also carries the newest electrode in that vat at the
   moment of the change. The chart steps there. It is NULL where the electrode
   list is out of reach, which costs the row its place on the strip and not the
   row itself.

   SEEDED WITH WHAT IS KNOWN. One row per vat from the setting it holds today
   and the date it was last changed, so each vat's line starts somewhere real.
   There is nothing before that anywhere: those three dates are the only
   history that has ever been kept.

   ONE BATCH, so the guards abort the file. The view and the procedure are
   created through EXEC, as 002 and 017 do.
   --------------------------------------------------------------------------- */

IF DB_NAME() NOT IN (N'dataloggingDev', N'dataloggingTest')
    THROW 50000, N'Refusing to run: not an expected database.', 1;

IF NOT EXISTS (SELECT 1 FROM [qc_requests].[schema_migrations]
               WHERE filename = N'018_which_method_decides_the_rate.sql')
    THROW 50000, N'Run qc_requests 018 first.', 1;

/* ---- the record ------------------------------------------------------------ */
/* APPEND ONLY. Nothing updates or deletes a row here, which is what makes it
   worth reading: a record that can be edited answers "what did we do" with
   "whatever somebody last said we did". */
IF OBJECT_ID(N'[qc_requests].[vat_sampling_interval_log]', N'U') IS NULL
    CREATE TABLE [qc_requests].[vat_sampling_interval_log] (
        [id]                 INT IDENTITY(1, 1) NOT NULL
                             CONSTRAINT [PK_vat_sampling_interval_log]
                             PRIMARY KEY,
        [vat]                NVARCHAR(32) NOT NULL,
        /* The same range the setting allows, so the record cannot hold a rate
           the plant could not have been sampled at. */
        [electrodes_between] INT NOT NULL
                             CONSTRAINT [CK_vat_sampling_log_range]
                             CHECK ([electrodes_between] BETWEEN 1 AND 1000),
        [changed_at_utc]     DATETIME2 NOT NULL
                             CONSTRAINT [DF_vat_sampling_log_at]
                             DEFAULT SYSUTCDATETIME(),
        /* Who moved it. The first question anybody asks of a rate that
           changed is whether a person did it or the rule did. */
        [set_by]             NVARCHAR(16) NOT NULL
                             CONSTRAINT [DF_vat_sampling_log_by]
                             DEFAULT N'person'
                             CONSTRAINT [CK_vat_sampling_log_by]
                             CHECK ([set_by] IN (N'person', N'rule', N'seed')),
        /* The newest electrode in that vat when the change was made, so the
           chart can step at the right place. NULL where it was not to be had.
           The marking is what the chart reads; the position is for whoever is
           reading the table by hand. */
        [at_electrode]       NVARCHAR(32) NULL,
        [at_position]        INT NULL,
        [row_version]        ROWVERSION NOT NULL
    );

/* Read one vat at a time, newest first, which is the only way anything asks. */
IF NOT EXISTS (SELECT 1 FROM sys.indexes
               WHERE name = N'IX_vat_sampling_log_vat'
                 AND object_id = OBJECT_ID(N'[qc_requests].[vat_sampling_interval_log]'))
    CREATE INDEX [IX_vat_sampling_log_vat]
        ON [qc_requests].[vat_sampling_interval_log] ([vat], [id]);

/* ---- what is known of the past --------------------------------------------- */
/* Per vat, and only where the log has nothing for it, so a re-run adds a vat
   that was missing and never puts a seed row in front of a real change. */
INSERT INTO [qc_requests].[vat_sampling_interval_log]
    ([vat], [electrodes_between], [changed_at_utc], [set_by])
SELECT i.[vat], i.[electrodes_between], i.[updated_at_utc], N'seed'
  FROM [qc_requests].[vat_sampling_interval] AS i
 WHERE NOT EXISTS (SELECT 1 FROM [qc_requests].[vat_sampling_interval_log] AS l
                    WHERE l.[vat] = i.[vat]);

/* ---- read ------------------------------------------------------------------ */
EXEC (N'
CREATE OR ALTER VIEW [qc_requests].[vw_vat_sampling_interval_log] AS
    SELECT [id], [vat], [electrodes_between], [changed_at_utc], [set_by],
           [at_electrode], [at_position], [row_version]
    FROM [qc_requests].[vat_sampling_interval_log];
');

/* ---- write ----------------------------------------------------------------- */
/* The same procedure, so there is no way to change the interval without the
   change being recorded. Every caller it already has goes on working: @set_by
   has a default, and the result shape is untouched.

   ONLY A REAL CHANGE IS A ROW. The MERGE only updates when the figure differs,
   so @@ROWCOUNT is the test for whether anything happened. The adaptive rule
   recomputes its figure constantly and writes the same number again and again;
   every one of those would otherwise be a row saying nothing.

   THE SETTING COMES FIRST. Working out where the vat stood is a read of the
   electrode list, which can be slow, out of reach, or simply empty on a
   database that only holds a snapshot. It is wrapped so that a failure there
   costs the row its place on the strip rather than costing the plant its
   sampling interval. */
EXEC (N'
CREATE OR ALTER PROCEDURE [qc_requests].[usp_vat_interval_set]
    @vat                 NVARCHAR(32),
    @electrodes_between  INT,
    @set_by              NVARCHAR(16) = N''person''
AS
BEGIN
    SET NOCOUNT ON;

    IF @vat IS NULL OR LTRIM(RTRIM(@vat)) = N''''
        THROW 50000, N''A vat is needed.'', 1;
    IF @electrodes_between IS NULL OR @electrodes_between NOT BETWEEN 1 AND 1000
        THROW 50000, N''An interval has to be between 1 and 1000.'', 1;

    DECLARE @name NVARCHAR(32) = LTRIM(RTRIM(@vat));
    DECLARE @who  NVARCHAR(16) =
        CASE WHEN @set_by IN (N''person'', N''rule'') THEN @set_by
             ELSE N''person'' END;

    MERGE [qc_requests].[vat_sampling_interval] AS target
    USING (SELECT @name AS [vat],
                  @electrodes_between AS [electrodes_between]) AS source
       ON target.[vat] = source.[vat]
    WHEN MATCHED AND target.[electrodes_between] <> source.[electrodes_between]
        THEN UPDATE SET [electrodes_between] = source.[electrodes_between],
                        [updated_at_utc]     = SYSUTCDATETIME()
    WHEN NOT MATCHED
        THEN INSERT ([vat], [electrodes_between])
             VALUES (source.[vat], source.[electrodes_between]);

    DECLARE @changed INT = @@ROWCOUNT;

    IF @changed > 0
    BEGIN
        DECLARE @electrode NVARCHAR(32) = NULL;
        DECLARE @position  INT          = NULL;

        BEGIN TRY
            SELECT TOP (1) @electrode = p.[electrode], @position = p.[position]
              FROM [qc_requests].[vw_sampling_position] AS p
             WHERE p.[vat] = @name
             ORDER BY p.[position] DESC;
        END TRY
        BEGIN CATCH
            SET @electrode = NULL;
            SET @position  = NULL;
        END CATCH

        INSERT INTO [qc_requests].[vat_sampling_interval_log]
            ([vat], [electrodes_between], [set_by], [at_electrode], [at_position])
        VALUES (@name, @electrodes_between, @who, @electrode, @position);
    END

    SELECT @changed AS [changed];
END;
');

/* ---- grants ---------------------------------------------------------------- */
/* This application only. Production Data Manager is not granted the log: it
   has never been able to read the setting either, and a record of what QC
   chose is no business of the production side. */
GRANT SELECT ON OBJECT::[qc_requests].[vw_vat_sampling_interval_log] TO [qc_data_manager_role];

IF NOT EXISTS (SELECT 1 FROM [qc_requests].[schema_migrations]
               WHERE filename = N'019_the_interval_has_a_history.sql')
    INSERT INTO [qc_requests].[schema_migrations] (filename)
    VALUES (N'019_the_interval_has_a_history.sql');
GO
