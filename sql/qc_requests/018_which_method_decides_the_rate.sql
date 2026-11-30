/* 018_which_method_decides_the_rate.sql
   ---------------------------------------------------------------------------
   Which of the two methods decides the sampling interval.

     sampling_method            one row, for the whole line
     vw_sampling_method         what the QC Sampling tab reads
     usp_sampling_method_set    what it writes

   TWO METHODS, ONE INTERVAL. The statistical method answers what rate pays on
   average over a quarter and a person types the figure in; the adaptive one
   works it out from the verdicts since the vat was dumped. Both write the same
   column, so exactly one of them is in charge at a time and the other is left
   as an analysis: it still shows its figures and still says what it would do,
   and nothing on it can act. This row is the only thing that says which.

   ONE FOR THE LINE, not one per vat, for the same reason 016 gives about the
   sampling switch: which method QC trusts is a question about QC. The per vat
   switch 017 adds is a consequence of this one, not a rival to it.

   WHY IT IS NOT IN config.json. It was, in effect: held in the application and
   lost at every restart. A config file would be worse, because it is replaced
   by the installer, so the plant's choice would be quietly undone by the next
   release. The database is the only place a decision survives both.

   SEEDED TO ADAPTIVE, once, which makes this the second migration here that
   changes behaviour by running. It is deliberate and it is what the plant
   asked for: the adaptive method takes charge at this release. It is safe
   because 017 seeds every vat's own switch OFF, so the method is in charge of
   nothing until somebody turns a vat on: until then it shows its figure beside
   an Apply button and waits for a person.

   A SECOND RUN CHANGES NOTHING. Like 002's seeding and 016's, the insert only
   fires on an empty table, so a re-run never undoes a choice made since. Later
   releases keep whatever the plant has settled on.

   ONE BATCH, so the guards below abort the file rather than the statement, and
   the view and the procedure are created through EXEC: CREATE VIEW has to be
   the first statement in its batch.
   --------------------------------------------------------------------------- */

IF DB_NAME() NOT IN (N'dataloggingDev', N'dataloggingTest')
    THROW 50000, N'Refusing to run: not an expected database.', 1;

IF NOT EXISTS (SELECT 1 FROM [qc_requests].[schema_migrations]
               WHERE filename = N'017_a_vat_may_adjust_itself.sql')
    THROW 50000, N'Run qc_requests 017 first.', 1;

/* ---- the choice ------------------------------------------------------------ */
/* One row, forced by the check on the key, as the switch in 016 is. The method
   is stored as its name rather than as a flag: there are two today and a third
   would be a row of values, not a second boolean nobody can read. */
IF OBJECT_ID(N'[qc_requests].[sampling_method]', N'U') IS NULL
    CREATE TABLE [qc_requests].[sampling_method] (
        [id]             TINYINT NOT NULL
                         CONSTRAINT [PK_sampling_method] PRIMARY KEY
                         CONSTRAINT [CK_sampling_method_one_row]
                         CHECK ([id] = 1),
        [method]         NVARCHAR(16) NOT NULL
                         CONSTRAINT [CK_sampling_method_known]
                         CHECK ([method] IN (N'adaptive', N'statistical')),
        [updated_at_utc] DATETIME2 NOT NULL
                         CONSTRAINT [DF_sampling_method_at]
                         DEFAULT SYSUTCDATETIME(),
        [row_version]    ROWVERSION NOT NULL
    );

IF NOT EXISTS (SELECT 1 FROM [qc_requests].[sampling_method])
    INSERT INTO [qc_requests].[sampling_method] ([id], [method])
    VALUES (1, N'adaptive');

/* ---- read ------------------------------------------------------------------ */
EXEC (N'
CREATE OR ALTER VIEW [qc_requests].[vw_sampling_method] AS
    SELECT [method], [updated_at_utc], [row_version]
    FROM [qc_requests].[sampling_method];
');

/* ---- write ----------------------------------------------------------------- */
EXEC (N'
CREATE OR ALTER PROCEDURE [qc_requests].[usp_sampling_method_set]
    @method NVARCHAR(16)
AS
BEGIN
    SET NOCOUNT ON;

    DECLARE @chosen NVARCHAR(16) = LOWER(LTRIM(RTRIM(@method)));

    IF @chosen NOT IN (N''adaptive'', N''statistical'')
        THROW 50000, N''That is not one of the sampling methods.'', 1;

    UPDATE [qc_requests].[sampling_method]
       SET [method]         = @chosen,
           [updated_at_utc] = SYSUTCDATETIME()
     WHERE [id] = 1
       AND [method] <> @chosen;

    SELECT @@ROWCOUNT AS [changed];
END;
');

/* ---- grants ---------------------------------------------------------------- */
/* Named objects, not the schema, as everywhere else in here: this schema is
   reachable by two applications. */
GRANT SELECT  ON OBJECT::[qc_requests].[vw_sampling_method]      TO [qc_data_manager_role];
GRANT EXECUTE ON OBJECT::[qc_requests].[usp_sampling_method_set] TO [qc_data_manager_role];

IF NOT EXISTS (SELECT 1 FROM [qc_requests].[schema_migrations]
               WHERE filename = N'018_which_method_decides_the_rate.sql')
    INSERT INTO [qc_requests].[schema_migrations] (filename)
    VALUES (N'018_which_method_decides_the_rate.sql');
GO
