"""The rate line: the figures that were set, placed on the strip.

Pure data in and out. The line used to be reconstructed from how far apart the
tests fell, which is a different quantity and a misleading one, since around
half of QC's tests are the walk out of a failure rather than sampling.
"""

import unittest

from src.data_access.sampling.interval_history import (
    IntervalChange, placed, series, utc_moment,
)
from src.data_access.sampling.recent import TESTED_GOOD, UNTESTED


def strip(count: int, first: int = 100, made: str = "2026-11-01 08:00:00"):
    """``(marking, mark, made)`` for a run of electrodes, as the tab has them."""
    return [(f"B{first + n}", UNTESTED if n % 5 else TESTED_GOOD, made)
            for n in range(count)]


def change(interval: int, electrode: str = "", set_by: str = "person",
           changed_at: str = "") -> IntervalChange:
    return IntervalChange(vat="28", interval=interval, electrode=electrode,
                          set_by=set_by, changed_at=changed_at)


class TestWhereAChangeLands(unittest.TestCase):

    def test_it_steps_at_the_electrode_it_was_made_at(self) -> None:
        line = series(strip(10), [change(20, "B105")])
        self.assertEqual(line, (0, 0, 0, 0, 0, 20, 20, 20, 20, 20))

    def test_nothing_is_drawn_before_the_first_record(self) -> None:
        """Not a rate of nought: a stretch nobody wrote anything down for."""
        line = series(strip(4), [change(20, "B102")])
        self.assertEqual(line[:2], (0, 0))

    def test_a_seed_begins_where_it_says_it_is_known_from(self) -> None:
        """A seed is not a change, and its date is the day we start claiming
        to know the rate. Before it nobody wrote the rate down at all."""
        rows = [("B100", TESTED_GOOD, "2026-08-01 08:00:00"),
                ("B101", TESTED_GOOD, "2026-09-02 08:00:00"),
                ("B102", TESTED_GOOD, "2026-10-01 08:00:00")]
        line = series(rows, [change(25, set_by="seed",
                                    changed_at="2026-09-01 00:00:00")])
        self.assertEqual(line, (0, 25, 25))

    def test_a_seed_older_than_the_strip_still_covers_all_of_it(self) -> None:
        rows = [("B100", TESTED_GOOD, "2026-10-01 08:00:00")]
        line = series(rows, [change(25, set_by="seed",
                                    changed_at="2026-09-01 00:00:00")])
        self.assertEqual(line, (25,))

    def test_a_change_older_than_the_strip_covers_all_of_it(self) -> None:
        line = series(strip(5, first=200), [change(18, "B100")])
        self.assertEqual(line, (18, 18, 18, 18, 18))

    def test_one_newer_than_the_whole_strip_is_off_the_end_of_it(self) -> None:
        line = series(strip(5, first=100), [change(18, "B900")])
        self.assertEqual(line, (0, 0, 0, 0, 0))

    def test_an_electrode_that_never_existed_falls_back_to_the_clock(self) -> None:
        rows = [("B100", TESTED_GOOD, "2026-11-01 08:00:00"),
                ("B101", TESTED_GOOD, "2026-11-02 08:00:00")]
        line = series(rows, [change(14, changed_at="2026-11-02 00:00:00")])
        self.assertEqual(line, (0, 14))

    def test_one_that_can_be_placed_by_neither_is_left_out(self) -> None:
        self.assertEqual(placed(strip(3), [change(14)]), [])

    def test_but_a_seed_that_cannot_be_dated_starts_the_record(self) -> None:
        """A strip whose electrodes carry no stamps. A change there is a step
        nobody can place; a seed is simply where the record begins."""
        rows = [("B100", TESTED_GOOD, ""), ("B101", TESTED_GOOD, "")]
        self.assertEqual(series(rows, [change(25, set_by="seed")]), (25, 25))

    def test_the_offset_on_an_electrode_stamp_is_converted_not_dropped(self) -> None:
        """The log is written in UTC and dbo.MetaData carries an offset."""
        self.assertEqual(utc_moment("2026-11-02 10:00:00+02:00"),
                         utc_moment("2026-11-02 08:00:00"))


class TestTheStaircase(unittest.TestCase):

    def test_each_change_holds_until_the_next_one(self) -> None:
        line = series(strip(9), [change(20, "B102"), change(12, "B106")])
        self.assertEqual(line, (0, 0, 20, 20, 20, 20, 12, 12, 12))

    def test_two_changes_at_the_same_electrode_leave_the_later_one(self) -> None:
        """The rule can move a figure twice before the next electrode."""
        line = series(strip(4), [change(20, "B101"), change(8, "B101")])
        self.assertEqual(line, (0, 8, 8, 8))

    def test_one_value_per_electrode(self) -> None:
        rows = strip(40)
        self.assertEqual(len(series(rows, [change(20, "B110")])), len(rows))

    def test_nothing_recorded_is_no_line_at_all(self) -> None:
        self.assertEqual(set(series(strip(6), [])), {0})

    def test_no_electrodes_is_no_line_either(self) -> None:
        self.assertEqual(series([], [change(20, "B100")]), ())


if __name__ == "__main__":
    unittest.main()
