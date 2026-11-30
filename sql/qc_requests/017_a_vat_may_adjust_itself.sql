/* 017_a_vat_may_adjust_itself.sql
   ---------------------------------------------------------------------------
   Whether the adaptive method is allowed to move one vat's interval by itself.

     vat_sampling_interval       gains [adjusts_automatically]
     vw_vat_sampling_interval    carries it to the tab
     usp_vat_auto_set            throws it, for one vat

   WHY IT IS IN THE DATABASE and not in the application. Two QC machines can be
   open at once, and both run the same rule over the same recorded verdicts. If
   one of them had this switch on and the other did not, the rate would move
   for the whole line whenever the first one happened to be running, and nobody
   looking at the second one would know why. Whether a vat adjusts itself is a
   fact about the vat, like its interval, and it belongs beside it.

   ON THE INTERVAL TABLE, not in a table of its own: same key, same lifetime,
   and a vat without an interval has nothing to adjust. It also means the
   watermark from 010 already notices a flip, so the machine next door catches
   up on its next poll with nothing further written.

   ITS OWN PROCEDURE rather than a parameter on usp_vat_interval_set. The two
   are different acts: the interval is written by the rule, over and over, and
   this is thrown by a person, rarely. The other application knows the interval
   procedure's shape, and this leaves it exactly as it was.

   SEEDED OFF for every existing vat, which is the safe end: the method still
   works out what it would set and offers it beside an Apply button, and a
   person decides. Nothing starts moving because a migration ran.

   ONE BATCH, so the guards below abort the file rather than the statement.
   The view and the procedure are therefore created through EXEC, as 002 does:
   both mention a column that does not exist until this file has run, and a
   batch is compiled before any of it executes.
   --------------------------------------------------------------------------- */

IF DB_NAME() NOT IN (N'dataloggingDev', N'dataloggingTest')
    THROW 50000, N'Refusing to run: not an expected database.', 1;

IF NOT EXISTS (SELECT 1 FROM [qc_requests].[schema_migrations]
               WHERE filename = N'016_the_sampling_switch.sql')
    THROW 50000, N'Run qc_requests 016 first.', 1;

/* ---- the flag -------------------------------------------------------------- */
/* NOT NULL with a default, for the reason 016 gives about [due_next]: there is
   a true answer for every row that already exists, which is no. */
IF COL_LENGTH(N'[qc_requests].[vat_sampling_interval]', N'adjusts_automatically') IS NULL
    ALTER TABLE [qc_requests].[vat_sampling_interval]
        ADD [adjusts_automatically] BIT NOT NULL
            CONSTRAINT [DF_vat_sampling_interval_adjusts] DEFAULT 0;

/* ---- read ------------------------------------------------------------------ */
/* The columns 002 published, plus this one. The anchors 016 added are the
   rule's working and stay out of the view, as they were before. */
EXEC (N'
CREATE OR ALTER VIEW [qc_requests].[vw_vat_sampling_interval] AS
    SELECT [vat], [electrodes_between], [adjusts_automatically],
           [updated_at_utc], [row_version]
    FROM [qc_requests].[vat_sampling_interval];
');

/* ---- write ----------------------------------------------------------------- */
/* A vat with no row is not sampled at all (002), so this refuses to invent one
   rather than quietly creating a vat at an interval nobody chose. Somebody has
   to set an interval before a vat can be told to adjust it.

   [updated_at_utc] is deliberately NOT touched: it says when the INTERVAL last
   moved, which is what the tab shows beside the figure, and throwing a switch
   did not move it. */
EXEC (N'
CREATE OR ALTER PROCEDURE [qc_requests].[usp_vat_auto_set]
    @vat  NVARCHAR(32),
    @on   BIT
AS
BEGIN
    SET NOCOUNT ON;

    IF @vat IS NULL OR LTRIM(RTRIM(@vat)) = N''''
        THROW 50000, N''A vat is needed.'', 1;
    IF @on IS NULL
        THROW 50000, N''On or off is needed.'', 1;

    DECLARE @name NVARCHAR(32) = LTRIM(RTRIM(@vat));

    IF NOT EXISTS (SELECT 1 FROM [qc_requests].[vat_sampling_interval]
                    WHERE [vat] = @name)
        THROW 50000, N''That vat has no sampling interval to adjust.'', 1;

    UPDATE [qc_requests].[vat_sampling_interval]
       SET [adjusts_automatically] = @on
     WHERE [vat] = @name
       AND [adjusts_automatically] <> @on;

    SELECT @@ROWCOUNT AS [changed];
END;
');

/* ---- grants ---------------------------------------------------------------- */
/* Named objects, not the schema, as everywhere else in here: two applications
   can reach this schema and a grant on it would hand each of them whatever is
   added next without anybody deciding to. The view is already granted by 002
   and keeps its grant through CREATE OR ALTER. */
GRANT EXECUTE ON OBJECT::[qc_requests].[usp_vat_auto_set] TO [qc_data_manager_role];

IF NOT EXISTS (SELECT 1 FROM [qc_requests].[schema_migrations]
               WHERE filename = N'017_a_vat_may_adjust_itself.sql')
    INSERT INTO [qc_requests].[schema_migrations] (filename)
    VALUES (N'017_a_vat_may_adjust_itself.sql');
GO
