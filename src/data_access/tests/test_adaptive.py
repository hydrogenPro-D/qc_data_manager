"""The adaptive sampling rule: the rungs, the age bands and the dump.

THE LADDERS IN HERE ARE THE AGREED ONES. The paths asserted below are the
tables the plant signed off, so a tuning change that moves them fails here
first and is read against what was agreed rather than against what the code
happens to do. See docs/adaptive_sampling.md.
"""

import unittest

from src.data_access import app_config
from src.data_access.sampling.adaptive import (
    DEFAULT_BANDS,
    DEFAULT_FLOOR,
    DEFAULT_MEMORY,
    Ladder,
    recommend,
    replay,
    since,
    verdicts,
)
from src.data_access.sampling.recent import (
    PROBE, TESTED_BAD, TESTED_GOOD, UNTESTED,
)

LADDER = Ladder.of(DEFAULT_FLOOR, DEFAULT_MEMORY, DEFAULT_BANDS)
GOOD, BAD = TESTED_GOOD, TESTED_BAD


def climb(band_name: str, tests: int, ladder: Ladder = LADDER) -> list[int]:
    """The interval after each of ``tests`` passing tests, in order."""
    band = ladder.named(band_name)
    interval = ladder.floor
    out = []
    for _ in range(tests):
        interval = ladder.step(interval, band, failures=0)
        out.append(interval)
    return out


def row(marking: str, mark: str, made: str = "") -> tuple[str, str, str]:
    """One electrode as ``recent_rows`` hands it over."""
    return (marking, mark, made)


class TestTheRungs(unittest.TestCase):
    """Derived by halving, so one ceiling cannot disagree with its midpoint."""

    def test_a_new_bath_reaches_the_floor_on_the_second_failure(self) -> None:
        self.assertEqual(LADDER.rungs(LADDER.named("new")), (20, 14, 8))

    def test_a_settled_bath_takes_three_failures(self) -> None:
        self.assertEqual(LADDER.rungs(LADDER.named("settled")), (30, 19, 14, 8))

    def test_a_worn_bath_takes_two_at_the_same_ceiling(self) -> None:
        self.assertEqual(LADDER.rungs(LADDER.named("tired")), (30, 19, 8))

    def test_more_failures_than_rungs_is_still_the_floor(self) -> None:
        self.assertEqual(LADDER.cap(LADDER.named("settled"), 9), 8)


class TestTheClimb(unittest.TestCase):
    """Up one rung per passing test, at the pace the band allows."""

    def test_a_new_bath_climbs_to_twenty_in_five_tests(self) -> None:
        self.assertEqual(climb("new", 6), [10, 12, 14, 17, 20, 20])

    def test_a_settled_bath_climbs_to_thirty_in_four(self) -> None:
        self.assertEqual(climb("settled", 5), [12, 18, 27, 30, 30])

    def test_a_worn_bath_climbs_to_thirty_in_six(self) -> None:
        self.assertEqual(climb("tired", 7), [10, 12, 15, 19, 24, 30, 30])

    def test_the_electrodes_a_clean_climb_covers(self) -> None:
        """What the agreed tables call the cost of the climb."""
        covered = {"new": 61, "settled": 65, "tired": 88}
        for band, electrodes in covered.items():
            path = [LADDER.floor] + climb(band, 9)
            ceiling = LADDER.named(band).ceiling
            # Every interval tested at before it first sat on the ceiling.
            spent = []
            for interval in path:
                spent.append(interval)
                if interval == ceiling:
                    break
            self.assertEqual(sum(spent[:-1]), electrodes, band)


class TestTheDrop(unittest.TestCase):
    """Down to the cap at once, which is the asymmetry the method is built on."""

    def test_one_failure_halves_the_way_to_the_floor(self) -> None:
        band = LADDER.named("settled")
        self.assertEqual(LADDER.step(30, band, failures=1), 19)

    def test_a_settled_bath_needs_three_failures_for_the_floor(self) -> None:
        band = LADDER.named("settled")
        self.assertEqual(LADDER.step(19, band, failures=2), 14)
        self.assertEqual(LADDER.step(14, band, failures=3), 8)

    def test_the_other_bands_reach_it_on_the_second(self) -> None:
        for name, midpoint in (("new", 14), ("tired", 19)):
            band = LADDER.named(name)
            self.assertEqual(LADDER.step(band.ceiling, band, 1), midpoint, name)
            self.assertEqual(LADDER.step(midpoint, band, 2), 8, name)

    def test_it_never_goes_under_the_floor(self) -> None:
        for band in LADDER.bands:
            self.assertEqual(LADDER.step(8, band, failures=9), 8, band.name)


class TestTheAgeBands(unittest.TestCase):

    def test_where_each_band_starts(self) -> None:
        for amp_hours, expected in ((0, "new"), (99_999, "new"),
                                    (100_000, "settled"), (599_999, "settled"),
                                    (600_000, "tired"), (5_000_000, "tired")):
            self.assertEqual(LADDER.band_for(amp_hours).name, expected,
                             amp_hours)

    def test_an_age_nobody_knows_counts_as_the_fragile_one(self) -> None:
        """Cautious on purpose: it costs tests rather than risking a stretch."""
        self.assertEqual(LADDER.band_for(None).name, "new")


class TestWhatCounts(unittest.TestCase):

    def test_only_tested_verdicts(self) -> None:
        marks = (GOOD, UNTESTED, PROBE, BAD, UNTESTED)
        self.assertEqual(verdicts(marks), (GOOD, BAD))

    def test_a_probe_does_not_tighten_the_rate(self) -> None:
        """The tests a failure asks for are containment, not evidence."""
        clean = replay((GOOD,) * 4, LADDER, amp_hours=200_000)
        probed = replay((GOOD,) * 4 + (PROBE, PROBE), LADDER,
                        amp_hours=200_000)
        self.assertEqual(probed.interval, clean.interval)


class TestTheMemory(unittest.TestCase):

    def test_two_failures_in_the_window_cap_a_new_bath_at_the_floor(self) -> None:
        marks = (GOOD,) * 20 + (BAD, GOOD, BAD)
        self.assertEqual(replay(marks, LADDER, amp_hours=50_000).interval, 8)

    def test_two_are_not_enough_for_a_settled_bath(self) -> None:
        """It parks on the second rung rather than going to the floor."""
        marks = (GOOD,) * 20 + (BAD, GOOD, BAD)
        found = replay(marks, LADDER, amp_hours=200_000)
        self.assertEqual((found.cap, found.interval), (14, 14))

    def test_a_failure_that_has_aged_out_stops_counting(self) -> None:
        aged = (GOOD,) * 20 + (BAD,) + (GOOD,) * DEFAULT_MEMORY
        found = replay(aged, LADDER, amp_hours=200_000)
        self.assertEqual((found.failures, found.cap), (0, 30))

    def test_it_is_held_tight_while_the_failures_are_remembered(self) -> None:
        """Eight tests at 1 in 8 is 64 electrodes before it widens at all."""
        held = (BAD, BAD) + (GOOD,) * (DEFAULT_MEMORY - 3)
        found = replay(held, LADDER, amp_hours=50_000)
        self.assertEqual((found.failures, found.interval), (2, 8))

    def test_the_facts_behind_the_figure_come_with_it(self) -> None:
        found = replay((GOOD, BAD, GOOD), LADDER, amp_hours=200_000)
        self.assertEqual((found.band, found.failures, found.tests),
                         ("settled", 1, 3))
        self.assertEqual((found.floor, found.ceiling), (8, 30))


class TestTheDump(unittest.TestCase):
    """No table remembers the reset, because none has to."""

    def rows(self, count: int, made: str) -> list:
        return [row(f"B{100 + n}", GOOD, made) for n in range(count)]

    def test_a_freshly_dumped_vat_starts_at_the_floor(self) -> None:
        """Nothing has been proved about this bath yet."""
        old = self.rows(20, "2026-10-01 08:00:00")
        found = recommend(old, LADDER, amp_hours=0, dumped="2026-11-01 12:00:00")
        self.assertEqual(found.interval, 8)
        self.assertTrue(found.since_dump)

    def test_only_the_electrodes_since_the_dump_are_judged(self) -> None:
        rows = (self.rows(20, "2026-10-01 08:00:00")
                + [row("B900", GOOD, "2026-11-02 08:00:00")])
        found = recommend(rows, LADDER, amp_hours=0,
                          dumped="2026-11-01 12:00:00")
        self.assertEqual((found.tests, found.interval), (1, 10))

    def test_a_dump_registered_late_pulls_the_rate_back_down(self) -> None:
        """The same read, once the dump lands, and it self heals."""
        rows = self.rows(8, "2026-11-05 08:00:00")
        before = recommend(rows, LADDER, amp_hours=0)
        after = recommend(rows, LADDER, amp_hours=0,
                          dumped="2026-11-06 06:00:00")
        self.assertEqual(before.interval, 20)
        self.assertEqual(after.interval, 8)

    def test_no_dump_on_record_reads_the_whole_stretch(self) -> None:
        found = recommend(self.rows(4, "2026-11-05 08:00:00"), LADDER)
        self.assertFalse(found.since_dump)
        self.assertEqual(found.tests, 4)

    def test_an_unreadable_stamp_is_kept_rather_than_guessed_at(self) -> None:
        """A row with no date cannot be placed either side of the dump."""
        rows = [row("B100", GOOD, ""), row("B101", GOOD, "2026-11-02 08:00:00")]
        self.assertEqual(len(since(rows, "2026-11-01 12:00:00")), 2)

    def test_a_dump_nobody_can_read_counts_as_no_dump(self) -> None:
        found = recommend(self.rows(4, "2026-11-05 08:00:00"), LADDER,
                          dumped="not a date")
        self.assertFalse(found.since_dump)
        self.assertEqual(found.tests, 4)

    def test_an_offset_on_the_electrode_stamp_is_no_obstacle(self) -> None:
        """dbo.MetaData dates carry one and the dump log does not."""
        rows = [row("B100", GOOD, "2026-11-02 08:00:00+02:00")]
        self.assertEqual(len(since(rows, "2026-11-01 12:00:00")), 1)


class TestItIsAFunctionOfTheHistory(unittest.TestCase):
    """Replayed every time, so no two machines can drift apart."""

    def test_the_same_history_gives_the_same_answer(self) -> None:
        marks = (GOOD, GOOD, BAD, GOOD, GOOD, BAD, GOOD)
        first = replay(marks, LADDER, amp_hours=200_000)
        self.assertEqual(first, replay(marks, LADDER, amp_hours=200_000))

    def test_nothing_tested_leaves_it_at_the_floor(self) -> None:
        self.assertEqual(replay((), LADDER, amp_hours=200_000).interval, 8)
        self.assertEqual(replay((UNTESTED,) * 50, LADDER).interval, 8)


class TestTheConfiguredLadder(unittest.TestCase):
    """config.json is the ladder, so the tests read the same file the app does."""

    def test_the_file_holds_what_was_agreed(self) -> None:
        floor, memory, bands = app_config.adaptive_ladder()
        self.assertEqual((floor, memory), (8, 8))
        self.assertEqual([(name, up_to, ceiling, release, failures)
                          for name, up_to, ceiling, release, failures in bands],
                         [("new", 100_000, 20, 1.2, 2),
                          ("settled", 600_000, 30, 1.5, 3),
                          ("tired", None, 30, 1.25, 2)])

    def test_the_app_builds_the_same_ladder_from_it(self) -> None:
        self.assertEqual(Ladder.from_config(), LADDER)


if __name__ == "__main__":
    unittest.main()
