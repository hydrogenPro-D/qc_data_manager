"""The last stretch of one vat's electrodes, as the adaptive tab reads them.

ONLY A TESTED VERDICT IS EVIDENCE. ``Tested and released`` and ``Tested and
scrapped`` are somebody's result from a rig; a plain ``Released`` or
``Scrapped`` is this application's own arithmetic, written onto the neighbours
of a failure or ahead of a pass. Counting those would be counting our
bookkeeping as measurements, and a scrap would arrive as three bad electrodes
rather than one.

A PROBE IS NOT EVIDENCE EITHER. The tests a failure asks for nearby are
containment, and they are picked precisely because something already went
wrong, so they say nothing about how the vat is running. Which test was a probe
is recorded on the request (``qc_requests.qc_request.kind``), not on the
electrode, so it is passed in rather than worked out here.

Pure ``DataFrame`` in, tokens out. No Qt and no database.
"""

from __future__ import annotations

import pandas as pd

from src.data_access.electrodes.electrode_columns import (
    ElectrodeColumns,
    ElectrodeStatus,
    STATUS_COLUMN,
    VAT_COLUMN,
    normalize_marking,
)
from src.data_access.sampling.run_lengths import parse_marking

# One token per electrode on the strip.
UNTESTED, TESTED_GOOD, TESTED_BAD, PROBE = "untested", "good", "bad", "probe"

# How many electrodes are kept for the strip to scroll back through. The tab
# opens on the newest couple of hundred; this is how far into the past a reader
# can drag, which at one in 25 is forty tests.
WINDOW = 1000

_MARKING = str(ElectrodeColumns.MARKING)
_DATE = str(ElectrodeColumns.DATE)
_TESTED = {str(ElectrodeStatus.TESTED_AND_RELEASED): TESTED_GOOD,
           str(ElectrodeStatus.TESTED_AND_SCRAPPED): TESTED_BAD}


def mark_of(status) -> str:
    """What one electrode's status is worth to the rate: a result, or a gap."""
    return _TESTED.get(str(status or "").strip(), UNTESTED)


def recent_rows(df: pd.DataFrame | None, vat: str, window: int = WINDOW,
                probes=()) -> tuple[tuple[str, str, str], ...]:
    """One vat's last ``window`` electrodes as ``(marking, mark, made)``.

    ``probes`` are the markings whose test a failure asked for. They are drawn
    apart from the routine ones, since the method is not allowed to read them.

    The marking and the date come along because the strip is a row of ticks
    nobody can read back to an electrode: they are what a tick says when it is
    pointed at. ``made`` is the raw stamp, formatted by whoever shows it.
    """
    if df is None or df.empty or STATUS_COLUMN not in df.columns:
        return ()
    if VAT_COLUMN not in df.columns:
        return ()

    mine = df[df[VAT_COLUMN].astype(str).str.strip() == str(vat).strip()]
    if mine.empty:
        return ()

    # In production order, which is the order the runs happened in. An unparsed
    # marking cannot be placed on the line and is left out rather than guessed.
    numbers = mine[_MARKING].map(parse_marking)
    ordered = (mine.assign(_number=numbers).dropna(subset=["_number"])
               .sort_values("_number").tail(int(window)))
    made = (ordered[_DATE] if _DATE in ordered.columns
            else pd.Series("", index=ordered.index))

    asked = {normalize_marking(marking) for marking in (probes or ())}
    rows = []
    for marking, status, when in zip(ordered[_MARKING], ordered[STATUS_COLUMN],
                                     made):
        mark = mark_of(status)
        if mark != UNTESTED and normalize_marking(marking) in asked:
            mark = PROBE
        rows.append((str(marking), mark, "" if when is None else str(when)))
    return tuple(rows)


def recent_marks(df: pd.DataFrame | None, vat: str, window: int = WINDOW,
                 probes=()) -> tuple[str, ...]:
    """The same stretch as ``recent_rows``, as one token per electrode."""
    return tuple(mark for _, mark, _ in recent_rows(df, vat, window, probes))
