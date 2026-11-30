/* 020_when_the_rate_is_known_from.sql
   ---------------------------------------------------------------------------
   The seed rows 019 wrote get the date we actually start claiming to know
   what the sampling interval was.

     vat_sampling_interval_log   the seed rows' [changed_at_utc]

   WHY 019 COULD NOT GET IT RIGHT. The only date it had to go on was
   [updated_at_utc] on the setting, which says when the interval was last
   CHANGED, not how long it has been what it is. On all three vats that date is
   more recent than the whole stretch the tab draws, so the line would have
   started off the right hand edge of the chart and nothing would be drawn at
   all. 019 therefore put the seed at the left hand end instead, which has the
   opposite fault: it draws one in 25 back across months nobody recorded
   anything for.

   A SEED IS NOT A CHANGE, and its date does not mean the same thing. On a row
   with [set_by] = 'seed' the date reads as "known to have been this from". The
   line begins there and there is nothing to its left, which is the truth: no
   record of the rate was kept before this table existed, and the only honest
   way to draw a stretch nobody wrote down is not to draw it.

   THE DATE IS A JUDGEMENT, so it is declared on its own line below and is
   meant to be edited before this file is run. It should be the point from
   which the plant is confident the interval was what it is today. September
   is the agreed answer: the process changed in July 2026 and the figure has
   not moved since the summer.

   ONLY EVER EARLIER. The guard refuses to move a seed date forwards, so a
   re-run cannot shorten a line, and a seed that somebody has already dated
   better than this is left alone.

   THE ONE WRITE INTO AN APPEND ONLY TABLE. A change is a fact and is never
   touched; a seed is this file's own statement about the past, and correcting
   it once is what 019 would have written had it known. Nothing else in here
   is ever updated.
   --------------------------------------------------------------------------- */

IF DB_NAME() NOT IN (N'dataloggingDev', N'dataloggingTest')
    THROW 50000, N'Refusing to run: not an expected database.', 1;

IF NOT EXISTS (SELECT 1 FROM [qc_requests].[schema_migrations]
               WHERE filename = N'019_the_interval_has_a_history.sql')
    THROW 50000, N'Run qc_requests 019 first.', 1;

/* ---- the date ---------------------------------------------------------------
   Edit this and nothing else. UTC, like every other stamp in this schema. */
DECLARE @known_from DATETIME2 = N'2026-09-01T00:00:00';

UPDATE [qc_requests].[vat_sampling_interval_log]
   SET [changed_at_utc] = @known_from
 WHERE [set_by] = N'seed'
   AND [changed_at_utc] > @known_from;

IF NOT EXISTS (SELECT 1 FROM [qc_requests].[schema_migrations]
               WHERE filename = N'020_when_the_rate_is_known_from.sql')
    INSERT INTO [qc_requests].[schema_migrations] (filename)
    VALUES (N'020_when_the_rate_is_known_from.sql');
GO
