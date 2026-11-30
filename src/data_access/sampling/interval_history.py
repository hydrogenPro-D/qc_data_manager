"""The rate a vat was tested at, over the stretch the strip shows.

    the recorded changes ──► one interval per electrode on the strip

RECORDED, NOT MEASURED. This replaces a line that was reconstructed from how
far apart the tests happened to fall. That reconstruction was not the rate
anybody set: around half of QC's tests are the +-3 walk out of a failure, and
those clusters dragged the line to one in three on a vat set to one in 25. What
is drawn now is what was actually chosen, from
``qc_requests.vat_sampling_interval_log``.

WHERE A CHANGE SITS ON THE STRIP. Each recorded change carries the newest
electrode in its vat at the moment it was made, so it steps exactly there. A
change with no electrode on it falls back to its timestamp.

A SEED ROW IS NOT A CHANGE. It is the migration saying what the interval
already was, and its timestamp means "known to have been this from", not
"changed at this moment". So it is placed by that date like anything else, and
the line simply begins there: before it nobody wrote the rate down, and drawing
it back to the start of the strip would be claiming to know something that was
never recorded. See qc_requests 020, which is where that date is set.

NOTHING IS DRAWN where nothing is known. Before the first recorded change the
series is nought, which the chart draws as a gap rather than as a rate of
nothing. That is most of the chart on the day this lands, and it fills in from
the right as the rate moves.

Pure. No Qt, no database.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from src.data_access.sampling.run_lengths import parse_marking

# What the log calls a row that states the interval rather than changing it.
SEED = "seed"
BY_RULE, BY_PERSON = "rule", "person"


@dataclass(frozen=True)
class IntervalChange:
    """One recorded move of a vat's sampling interval."""

    vat: str
    interval: int
    changed_at: str = ""
    set_by: str = BY_PERSON
    # The newest electrode in the vat when it was made. Empty where the
    # electrode list was out of reach, which costs the row its place and not
    # the row itself.
    electrode: str = ""

    @property
    def is_seed(self) -> bool:
        """Whether this says what the interval was, rather than that it moved.

        Its ``changed_at`` reads as "known to have been this from", so it is
        the left hand end of what anybody can say about the rate.
        """
        return self.set_by == SEED


def utc_moment(value):
    """One timestamp as a naive UTC datetime, or None if it cannot be read.

    The log is written in UTC and an electrode's stamp carries its own offset,
    so the offset is converted rather than dropped. A stamp without one is
    taken as UTC already, which is what every column this compares was written
    in.
    """
    text = str(value or "").strip().replace("T", " ")
    if not text:
        return None
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    if moment.tzinfo is None:
        return moment
    return moment.astimezone(timezone.utc).replace(tzinfo=None)


def _at_electrode(rows, marking: str) -> int:
    """Where on the strip an electrode sits, or where it would have sat.

    The recorded electrode is the newest one in the vat at the time, so the new
    interval applies from it onwards. One older than the strip starts at its
    left hand end; one newer than everything on it is off the right and places
    nothing.
    """
    number = parse_marking(marking)
    if number is None:
        return -1
    for index, (electrode, _, _) in enumerate(rows):
        at = parse_marking(electrode)
        if at is not None and at >= number:
            return index
    return len(rows)


def _at_moment(rows, changed_at) -> int:
    """The same, from a timestamp, for a change with no electrode on it."""
    when = utc_moment(changed_at)
    if when is None:
        return -1
    for index, (_, _, made) in enumerate(rows):
        made_at = utc_moment(made)
        if made_at is not None and made_at >= when:
            return index
    return len(rows)


def placed(rows, changes) -> list[tuple[int, int]]:
    """``(index on the strip, interval)`` for each change that can be placed.

    In the order the changes were made, which is the order they are handed
    over. A change that cannot be placed at all is left out rather than guessed
    at.
    """
    out = []
    for change in changes:
        index = _at_electrode(rows, change.electrode)
        if index < 0:
            index = _at_moment(rows, change.changed_at)
        if index < 0 and change.is_seed:
            # Nothing to date it against, which is a strip whose electrodes
            # carry no stamps. A seed is the left hand end of the record, so
            # that is where it goes; an ordinary change in the same position
            # is dropped, because it is a step and nobody knows where.
            index = 0
        if index < 0 or index > len(rows):
            continue
        out.append((index, int(change.interval)))
    return out


def series(rows, changes) -> tuple[int, ...]:
    """One interval per electrode on the strip, as the chart draws it.

    Nought until the first recorded change, then whatever was in force, which
    makes the line a staircase of the figures somebody actually chose.
    """
    steps = placed(rows, changes)
    out = []
    interval = 0
    at = 0
    for index in range(len(rows)):
        while at < len(steps) and steps[at][0] <= index:
            interval = steps[at][1]
            at += 1
        out.append(interval)
    return tuple(out)
