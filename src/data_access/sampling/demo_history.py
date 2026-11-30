"""Made up sampling history, for looking at the adaptive tab before it works.

NOT THE METHOD AND NOT REAL DATA. Nothing here reads the database or decides
anything. It invents a plausible few hundred electrodes per vat so the strip
and the chart can be judged with something interesting on them: a steady
stretch, a failure, the tightening that follows it, and the slow climb back
out.

TURN IT OFF BY SETTING ``DEMO`` TO FALSE, which is the one line that has to
change. Until the method exists the tab would otherwise draw three flat lines
and a handful of ticks, which says nothing about whether the picture works.

Deterministic, since a layout that changes every time it is drawn cannot be
judged: the same vat always gets the same history.
"""

from __future__ import annotations

import random

from src.data_access.sampling.recent import (
    PROBE,
    TESTED_BAD,
    TESTED_GOOD,
    UNTESTED,
    WINDOW,
)

# The one switch. False is the real history, which is what the tab draws now
# that it can be pointed at production. Kept for working on the strip itself
# where a database is out of reach.
DEMO = False

# What each vat is pretending to have been through, as (interval, electrodes)
# pairs, oldest first. They add up to a little over the window so the oldest
# stretch runs off the left hand end, the way a real history would.
_STORIES: dict[str, tuple[tuple[int, int], ...]] = {
    # Steady, then a failure two thirds along, then the climb back out. The
    # last stretch is short on purpose: a step has to be inside the window the
    # tab opens on, or the chart looks like a flat line until somebody drags.
    "28": ((25, 500), (8, 110), (12, 130), (18, 150), (25, 110)),
    # A vat dumped, started tight, and still relaxing.
    "29": ((30, 460), (8, 180), (10, 160), (14, 130), (18, 90)),
    # Never moved, which is what most of them do most of the time.
    "30": ((25, WINDOW + 50),),
}
# Where a tested electrode failed, counted back from the newest. A failure is
# what pulls the rate down, so each one sits just before a tighter stretch.
_FAILURES: dict[str, tuple[int, ...]] = {
    "28": (500, 120),
    "29": (560, 95),
    "30": (40,),
}
# How many of the five electrodes around a failure were tested because of it.
_PROBES = 2
_BOUNDS = (6, 35)


def intervals_of(vat: str) -> tuple[int, ...]:
    """The interval in force at each of the last ``WINDOW`` electrodes."""
    story = _STORIES.get(str(vat))
    if not story:
        return ()
    run: list[int] = []
    for interval, length in story:
        run.extend([interval] * length)
    return tuple(run[-WINDOW:])


def marks_of(vat: str) -> tuple[str, ...]:
    """What QC did over those electrodes: tested, failed, or left alone."""
    intervals = intervals_of(vat)
    if not intervals:
        return ()
    failures = {len(intervals) - 1 - back for back in _FAILURES.get(str(vat), ())}
    # Seeded on the vat, so the same vat is always the same picture.
    shuffle = random.Random(f"vat-{vat}")
    marks = [UNTESTED] * len(intervals)
    since = 0
    for index, interval in enumerate(intervals):
        since += 1
        if since < interval:
            continue
        since = 0
        marks[index] = TESTED_GOOD
    for index in failures:
        if not 0 <= index < len(marks):
            continue
        marks[index] = TESTED_BAD
        # The tests a failure asks for nearby, which are containment rather
        # than evidence and are drawn apart from the routine ones.
        for step in shuffle.sample([-3, -2, -1, 1, 2, 3], _PROBES):
            at = index + step
            if 0 <= at < len(marks):
                marks[at] = PROBE
    return tuple(marks)


def interval_of(vat: str) -> int:
    """What the vat is testing at now, which is the end of its story."""
    intervals = intervals_of(vat)
    return intervals[-1] if intervals else 0


def bounds_of(vat: str) -> tuple[int, int]:
    """The floor and ceiling a human would have set for it."""
    return _BOUNDS
