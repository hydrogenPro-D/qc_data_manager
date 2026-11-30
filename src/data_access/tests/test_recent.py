"""Reading one vat's last stretch of electrodes as evidence, or as a gap."""

import unittest

import pandas as pd

from src.data_access.electrodes.electrode_columns import ElectrodeStatus
from src.data_access.sampling.recent import (
    PROBE,
    TESTED_BAD,
    TESTED_GOOD,
    UNTESTED,
    mark_of,
    recent_marks,
    recent_rows,
)

TESTED_RELEASED = str(ElectrodeStatus.TESTED_AND_RELEASED)
TESTED_SCRAPPED = str(ElectrodeStatus.TESTED_AND_SCRAPPED)
RELEASED = str(ElectrodeStatus.RELEASED)
SCRAPPED = str(ElectrodeStatus.SCRAPPED)
NOT_TESTED = str(ElectrodeStatus.NOT_TESTED)


def frame(rows) -> pd.DataFrame:
    """``(marking, status, vat)`` triples as the processed frame holds them."""
    return pd.DataFrame([{"Marking": marking, "Status": status, "Vat": vat}
                         for marking, status, vat in rows])


def dated(rows) -> pd.DataFrame:
    """The same, with the production stamp the tooltip reads."""
    return pd.DataFrame([{"Marking": marking, "Status": status, "Vat": vat,
                          "Date": made}
                         for marking, status, vat, made in rows])


class TestWhatCounts(unittest.TestCase):

    def test_a_verdict_from_a_rig_is_evidence(self) -> None:
        self.assertEqual(mark_of(TESTED_RELEASED), TESTED_GOOD)
        self.assertEqual(mark_of(TESTED_SCRAPPED), TESTED_BAD)

    def test_our_own_arithmetic_is_not(self) -> None:
        """Released ahead of a pass, scrapped beside a failure. Nobody put
        either on a rig, and counting them counts the bookkeeping."""
        for status in (RELEASED, SCRAPPED, NOT_TESTED, "", None):
            self.assertEqual(mark_of(status), UNTESTED, status)

    def test_a_scrap_arrives_as_one_bad_electrode_not_three(self) -> None:
        rows = [("B100", TESTED_SCRAPPED, "29"), ("B101", SCRAPPED, "29"),
                ("B102", SCRAPPED, "29")]
        marks = recent_marks(frame(rows), "29")
        self.assertEqual(marks.count(TESTED_BAD), 1)
        self.assertEqual(marks.count(UNTESTED), 2)


class TestTheWindow(unittest.TestCase):

    def test_only_this_vat(self) -> None:
        rows = [("B100", TESTED_RELEASED, "28"), ("B101", TESTED_SCRAPPED, "29")]
        self.assertEqual(recent_marks(frame(rows), "28"), (TESTED_GOOD,))

    def test_production_order_whatever_order_the_rows_came_in(self) -> None:
        rows = [("B103", TESTED_SCRAPPED, "29"), ("B101", TESTED_RELEASED, "29"),
                ("B102", NOT_TESTED, "29")]
        self.assertEqual(recent_marks(frame(rows), "29"),
                         (TESTED_GOOD, UNTESTED, TESTED_BAD))

    def test_the_newest_electrodes_are_the_ones_kept(self) -> None:
        rows = [(f"B{100 + n}", TESTED_RELEASED if n > 2 else TESTED_SCRAPPED,
                 "29") for n in range(6)]
        self.assertEqual(recent_marks(frame(rows), "29", window=2),
                         (TESTED_GOOD, TESTED_GOOD))

    def test_a_vat_nobody_has_made_anything_in(self) -> None:
        rows = [("B100", TESTED_RELEASED, "28")]
        self.assertEqual(recent_marks(frame(rows), "30"), ())

    def test_nothing_at_all(self) -> None:
        self.assertEqual(recent_marks(None, "29"), ())
        self.assertEqual(recent_marks(pd.DataFrame(), "29"), ())

    def test_a_frame_without_the_columns_answers_nothing(self) -> None:
        self.assertEqual(recent_marks(pd.DataFrame({"Marking": ["B1"]}), "29"), ())

    def test_a_marking_that_cannot_be_placed_is_left_out(self) -> None:
        rows = [("B100", TESTED_RELEASED, "29"), ("odd one", TESTED_SCRAPPED, "29")]
        self.assertEqual(recent_marks(frame(rows), "29"), (TESTED_GOOD,))


class TestProbes(unittest.TestCase):
    """The tests a failure asked for are containment, not evidence."""

    def test_a_named_probe_is_drawn_apart(self) -> None:
        rows = [("B100", TESTED_RELEASED, "29"), ("B101", TESTED_RELEASED, "29")]
        self.assertEqual(recent_marks(frame(rows), "29", probes=["B101"]),
                         (TESTED_GOOD, PROBE))

    def test_an_untested_electrode_never_becomes_one(self) -> None:
        rows = [("B100", NOT_TESTED, "29")]
        self.assertEqual(recent_marks(frame(rows), "29", probes=["B100"]),
                         (UNTESTED,))

    def test_no_probes_is_the_normal_case(self) -> None:
        rows = [("B100", TESTED_RELEASED, "29")]
        self.assertEqual(recent_marks(frame(rows), "29"), (TESTED_GOOD,))


class TestWhatATickSays(unittest.TestCase):
    """A tick cannot be read back to an electrode, so it carries one."""

    def test_the_marking_and_the_stamp_come_with_it(self) -> None:
        rows = dated([("B100", TESTED_RELEASED, "29", "2026-07-28 22:33:00")])
        self.assertEqual(recent_rows(rows, "29"),
                         (("B100", TESTED_GOOD, "2026-07-28 22:33:00"),))

    def test_a_frame_with_no_date_column_still_answers(self) -> None:
        """Feature by presence: the strip draws, the tooltip says less."""
        rows = recent_rows(frame([("B100", TESTED_RELEASED, "29")]), "29")
        self.assertEqual(rows, (("B100", TESTED_GOOD, ""),))

    def test_it_is_the_same_stretch_the_marks_are(self) -> None:
        rows = [("B100", TESTED_RELEASED, "29"), ("B101", NOT_TESTED, "29"),
                ("B102", TESTED_SCRAPPED, "29")]
        detailed = recent_rows(frame(rows), "29")
        self.assertEqual(tuple(mark for _, mark, _ in detailed),
                         recent_marks(frame(rows), "29"))


if __name__ == "__main__":
    unittest.main()
