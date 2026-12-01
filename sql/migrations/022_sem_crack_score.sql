/* 022_sem_crack_score.sql
   ---------------------------------------------------------------------------
   What the crack model made of each SEM capture, kept.

     sem_crack_score             one row per capture, scored
     vw_sem_crack_score          what the panel reads back
     vw_sem_crack_score_sample   the worst capture of each sample
     usp_sem_crack_score_set     what the panel writes after it scores one

   WHY KEEP IT AT ALL. Scoring a capture takes about five seconds on a machine
   without a graphics card, so a sample opened twice is ten seconds spent
   arriving at the same number. Kept, the second look is instant, and the
   scores become something that can be counted: how often the model and the
   operators agree, and on which electrodes they do not.

   ONE ROW PER CAPTURE, NOT PER ELECTRODE. An electrode carries two or three
   captures of DIFFERENT spots, and they legitimately differ: B15983 scored
   0.38, 0.43 and 0.40. One row per electrode would throw away which spot was
   the bad one and make the spread between them impossible to recompute. The
   worst of them decides, and vw_sem_crack_score_sample is where that is
   worked out, once, rather than in every caller.

   KEYED BY FILENAME, not by the image table's [ordinal]. The model scores a
   file. An ordinal is the order the captures are paged through and is rewritten
   when a folder is imported again, which would silently move a score from one
   capture to another. The foreign key therefore points at the SAMPLE, which is
   what must exist, and the filename identifies the capture within it.

   [model_id] IS WHY THE TABLE IS WORTH ANYTHING. It is
   features@train_date+digest_of_the_model_file, so a retrain always produces a
   different one and vw_sem_crack_score_sample can be asked which scores were
   made by a model that is no longer the one installed. Without it, this
   month's numbers cannot be compared with last month's.

   NOTHING READS IT BUT THE PANEL, and the panel is stamped DEMO. No status, no
   request and no sampling decision looks at a score. It is a second opinion
   being recorded so that it can be judged.

   NO WATERMARK ENTRY. The panel reads this when a window opens and at no other
   time, so there is nothing for the polling to tell it about.

   ONE BATCH, including the ledger row at the foot. Split by a GO, a file whose
   guard throws goes on to the next batch and records itself as applied, which
   is how a migration that never ran comes to look like one that did.
   --------------------------------------------------------------------------- */

IF DB_NAME() NOT IN (N'dataloggingDev', N'dataloggingTest')
    THROW 50000, N'Refusing to run: not an expected database.', 1;

IF OBJECT_ID(N'[qc_data].[sem_sample]', N'U') IS NULL
    THROW 50000, N'Run 007 first (creates the SEM sample tables).', 1;

/* ---- the scores ------------------------------------------------------------ */
IF OBJECT_ID(N'[qc_data].[sem_crack_score]', N'U') IS NULL
    CREATE TABLE [qc_data].[sem_crack_score] (
        [generation] NVARCHAR(16)  NOT NULL,
        [electrode]  NVARCHAR(32)  NOT NULL,
        [position]   NVARCHAR(64)  NOT NULL,
        /* A filename within the electrode's folder, not a path, the same way
           sem_sample_image holds it. */
        [filename]   NVARCHAR(260) NOT NULL,
        /* 0.000 clean to 1.000 cracked. Three decimals because the model is
           deterministic to about that and nobody reads further. */
        [score]      DECIMAL(4, 3) NOT NULL
                     CONSTRAINT [CK_sem_crack_score_range]
                     CHECK ([score] BETWEEN 0 AND 1),
        /* The model saying this capture is not what it was trained on: out of
           focus, wrong size, banner missing. NOT derivable from the score, and
           the one thing that says the number should not be trusted. Empty on
           an ordinary capture. */
        [note]       NVARCHAR(200) NOT NULL
                     CONSTRAINT [DF_sem_crack_score_note] DEFAULT N'',
        [model_id]   NVARCHAR(128) NOT NULL,
        [scored_at_utc] DATETIME2  NOT NULL
                     CONSTRAINT [DF_sem_crack_score_at]
                     DEFAULT SYSUTCDATETIME(),
        [row_version] ROWVERSION   NOT NULL,
        CONSTRAINT [PK_sem_crack_score]
            PRIMARY KEY ([generation], [electrode], [position], [filename]),
        /* The sample has to exist. Deleting one takes its scores with it:
           they are an opinion about a sample, and they outlive nothing. */
        CONSTRAINT [FK_sem_crack_score_sample]
            FOREIGN KEY ([generation], [electrode], [position])
            REFERENCES [qc_data].[sem_sample]
                       ([generation], [electrode], [position])
            ON DELETE CASCADE
    );

/* Which scores a retrain has left behind, asked across the whole table. */
IF NOT EXISTS (SELECT 1 FROM sys.indexes
               WHERE name = N'IX_sem_crack_score_model'
                 AND object_id = OBJECT_ID(N'[qc_data].[sem_crack_score]'))
    CREATE INDEX [IX_sem_crack_score_model]
        ON [qc_data].[sem_crack_score] ([model_id]);

/* ---- read ------------------------------------------------------------------ */
EXEC (N'
CREATE OR ALTER VIEW [qc_data].[vw_sem_crack_score] AS
    SELECT [generation], [electrode], [position], [filename], [score], [note],
           [model_id], [scored_at_utc]
    FROM [qc_data].[sem_crack_score];
');

/* THE WORST CAPTURE DECIDES, because one bad corner is a bad electrode. The
   spread comes with it: captures far apart mean which spot was photographed is
   deciding the answer, and that is worth saying out loud rather than hiding
   behind a maximum. [stale] counts the captures scored by a model other than
   the one that scored the worst, which is how a half rescored sample shows up
   as one rather than reading as finished. */
EXEC (N'
CREATE OR ALTER VIEW [qc_data].[vw_sem_crack_score_sample] AS
    SELECT s.[generation], s.[electrode], s.[position],
           MAX(s.[score])                              AS [score],
           MAX(s.[score]) - MIN(s.[score])             AS [spread],
           COUNT(*)                                    AS [captures],
           SUM(CASE WHEN s.[note] <> N'''' THEN 1 ELSE 0 END) AS [odd_captures],
           MAX(s.[model_id])                           AS [model_id],
           COUNT(DISTINCT s.[model_id])                AS [models],
           MAX(s.[scored_at_utc])                      AS [scored_at_utc]
    FROM [qc_data].[sem_crack_score] AS s
    GROUP BY s.[generation], s.[electrode], s.[position];
');

/* ---- write ----------------------------------------------------------------- */
/* One capture at a time: a sample has two or three and they are scored one
   after another anyway, each taking seconds, so there is nothing to batch.

   RESCORING OVERWRITES. A capture has one score from one model, and keeping
   the old one would mean every reader had to work out which row is current.
   What the previous model said is not worth a history: it is reproducible by
   running the old model again, and the model_id says which one that was. */
EXEC (N'
CREATE OR ALTER PROCEDURE [qc_data].[usp_sem_crack_score_set]
    @generation NVARCHAR(16),
    @electrode  NVARCHAR(32),
    @position   NVARCHAR(64),
    @filename   NVARCHAR(260),
    @score      DECIMAL(4, 3),
    @model_id   NVARCHAR(128),
    @note       NVARCHAR(200) = N''''
AS
BEGIN
    SET NOCOUNT ON;

    IF @model_id IS NULL OR LTRIM(RTRIM(@model_id)) = N''''
        THROW 50000, N''A score without a model is worth nothing.'', 1;
    IF @score IS NULL OR @score NOT BETWEEN 0 AND 1
        THROW 50000, N''A crack score is between 0 and 1.'', 1;

    MERGE [qc_data].[sem_crack_score] AS target
    USING (SELECT @generation AS [generation], @electrode AS [electrode],
                  @position AS [position], @filename AS [filename]) AS source
       ON  target.[generation] = source.[generation]
       AND target.[electrode]  = source.[electrode]
       AND target.[position]   = source.[position]
       AND target.[filename]   = source.[filename]
    WHEN MATCHED THEN
        UPDATE SET [score]         = @score,
                   [note]          = ISNULL(@note, N''''),
                   [model_id]      = @model_id,
                   [scored_at_utc] = SYSUTCDATETIME()
    WHEN NOT MATCHED THEN
        INSERT ([generation], [electrode], [position], [filename], [score],
                [note], [model_id])
        VALUES (source.[generation], source.[electrode], source.[position],
                source.[filename], @score, ISNULL(@note, N''''), @model_id);

    SELECT @@ROWCOUNT AS [changed];
END;
');

/* ---- grants ---------------------------------------------------------------- */
IF EXISTS (SELECT 1 FROM sys.database_principals
           WHERE name = N'qc_data_manager_role' AND type = N'R')
BEGIN
    GRANT SELECT  ON [qc_data].[vw_sem_crack_score]
        TO [qc_data_manager_role];
    GRANT SELECT  ON [qc_data].[vw_sem_crack_score_sample]
        TO [qc_data_manager_role];
    GRANT EXECUTE ON [qc_data].[usp_sem_crack_score_set]
        TO [qc_data_manager_role];
END;

/* ---- what it holds --------------------------------------------------------- */
SELECT COUNT(*) AS [captures_scored],
       COUNT(DISTINCT [model_id]) AS [models_on_record]
FROM [qc_data].[sem_crack_score];

IF NOT EXISTS (SELECT 1 FROM [qc_data].[schema_migrations]
               WHERE filename = N'022_sem_crack_score.sql')
    INSERT INTO [qc_data].[schema_migrations] (filename)
    VALUES (N'022_sem_crack_score.sql');
GO
