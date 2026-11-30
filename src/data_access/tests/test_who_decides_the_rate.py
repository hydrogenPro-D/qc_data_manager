"""Which method decides the interval, and which vats may move their own.

A fake session, so these are the readers' own rules: what they make of a row,
of nothing at all, and of a database that has never had migrations 017 and 018
and so has neither the column nor the view. That last case is the one that
matters, because the two applications are not deployed together and a database
without them is the normal state of affairs until somebody runs them.
"""

import unittest

from src.data_access.sampling import interval_db_source as intervals
from src.data_access.sampling import method_db_source as method


class _Session:
    """Answers with whatever it was handed, and records what was called."""

    def __init__(self, answer=None, fails: bool = False) -> None:
        self.answer = answer if answer is not None else []
        self.fails = fails
        self.calls: list[tuple] = []

    def rows(self, sql, params=()):
        if self.fails:
            raise RuntimeError("Invalid column name 'adjusts_automatically'.")
        return self.answer

    def call(self, procedure, **params):
        if self.fails:
            raise RuntimeError("could not find stored procedure")
        self.calls.append((procedure, params))
        return [{"changed": 1}]


class TestWhichVatsAdjustThemselves(unittest.TestCase):

    def test_a_bit_arriving_as_a_number_is_read_as_a_switch(self) -> None:
        session = _Session([{"vat": "28", "adjusts_automatically": 1},
                            {"vat": "29", "adjusts_automatically": 0}])
        self.assertEqual(intervals.load_auto(session),
                         {"28": True, "29": False})

    def test_a_database_without_the_column_reads_as_all_hand_set(self) -> None:
        """The answer the application gave while this lived in memory."""
        self.assertEqual(intervals.load_auto(_Session(fails=True)), {})

    def test_a_vat_with_no_name_is_not_a_vat(self) -> None:
        session = _Session([{"vat": "  ", "adjusts_automatically": 1}])
        self.assertEqual(intervals.load_auto(session), {})

    def test_throwing_it_names_the_vat_and_the_side(self) -> None:
        session = _Session()
        self.assertTrue(intervals.set_auto(session, " 28 ", True))
        procedure, params = session.calls[0]
        self.assertIn("usp_vat_auto_set", procedure)
        self.assertEqual(params, {"vat": "28", "on": 1})

    def test_off_is_written_as_a_value_not_as_silence(self) -> None:
        session = _Session()
        intervals.set_auto(session, "28", False)
        self.assertEqual(session.calls[0][1], {"vat": "28", "on": 0})

    def test_a_database_without_the_procedure_says_it_did_not(self) -> None:
        self.assertFalse(intervals.set_auto(_Session(fails=True), "28", True))


class _OldProcedure:
    """A database that has not had 019: the procedure takes no ``@set_by``."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def call(self, procedure, **params):
        if "set_by" in params:
            raise RuntimeError("Procedure has too many arguments specified.")
        self.calls.append((procedure, params))
        return [{"changed": 1}]


class TestWritingTheInterval(unittest.TestCase):
    """The figure is the contract. Who set it is a note beside it."""

    def test_it_says_who_set_it(self) -> None:
        session = _Session()
        self.assertTrue(intervals.set_interval(session, "28", 20, "rule"))
        procedure, params = session.calls[0]
        self.assertIn("usp_vat_interval_set", procedure)
        self.assertEqual(params, {"vat": "28", "electrodes_between": 20,
                                  "set_by": "rule"})

    def test_a_person_is_what_it_assumes(self) -> None:
        session = _Session()
        intervals.set_interval(session, "28", 20)
        self.assertEqual(session.calls[0][1]["set_by"], "person")

    def test_an_older_database_still_gets_the_figure(self) -> None:
        """Before 019 the procedure refuses the extra argument, and an
        interval that could not be saved would stop the plant sampling."""
        session = _OldProcedure()
        self.assertTrue(intervals.set_interval(session, "28", 20, "rule"))
        self.assertEqual(session.calls[0][1],
                         {"vat": "28", "electrodes_between": 20})

    def test_a_database_with_no_procedure_at_all_says_so(self) -> None:
        self.assertFalse(intervals.set_interval(_Session(fails=True), "28", 20))


class TestWhatTheIntervalHasBeen(unittest.TestCase):

    def rows(self):
        return [{"vat": "28", "electrodes_between": 25,
                 "changed_at_utc": "2026-11-25 14:09:01", "set_by": "seed",
                 "at_electrode": None},
                {"vat": "28", "electrodes_between": 20,
                 "changed_at_utc": "2026-11-27 09:00:00", "set_by": "rule",
                 "at_electrode": "B16190"},
                {"vat": "29", "electrodes_between": 25,
                 "changed_at_utc": "2026-11-25 10:13:25", "set_by": "seed",
                 "at_electrode": None}]

    def test_the_changes_come_back_per_vat_in_order(self) -> None:
        history = intervals.load_history(_Session(self.rows()))
        self.assertEqual([c.interval for c in history["28"]], [25, 20])
        self.assertEqual([c.interval for c in history["29"]], [25])

    def test_each_one_carries_who_and_where(self) -> None:
        change = intervals.load_history(_Session(self.rows()))["28"][1]
        self.assertEqual((change.set_by, change.electrode), ("rule", "B16190"))
        self.assertFalse(change.is_seed)

    def test_a_seed_says_so(self) -> None:
        self.assertTrue(
            intervals.load_history(_Session(self.rows()))["28"][0].is_seed)

    def test_a_database_without_the_log_draws_no_line(self) -> None:
        """Honest: before 019 nothing recorded what the interval had been."""
        self.assertEqual(intervals.load_history(_Session(fails=True)), {})

    def test_a_row_with_no_figure_on_it_is_skipped(self) -> None:
        session = _Session([{"vat": "28", "electrodes_between": None}])
        self.assertEqual(intervals.load_history(session), {})


class TestWhichMethodDecides(unittest.TestCase):

    def test_the_stored_name_is_the_answer(self) -> None:
        self.assertEqual(method.load_method(_Session([{"method": "adaptive"}])),
                         "adaptive")

    def test_a_database_without_the_view_falls_back_to_hand_set(self) -> None:
        """How the plant ran before either of them was a choice."""
        self.assertEqual(method.load_method(_Session(fails=True)),
                         "statistical")

    def test_so_does_a_name_nobody_recognises(self) -> None:
        """An unreadable row must not be given the power to move the rate."""
        for answer in ([{"method": "whatever"}], [{"method": None}], []):
            self.assertEqual(method.load_method(_Session(answer)),
                             "statistical", answer)

    def test_case_and_spacing_are_not_a_different_method(self) -> None:
        session = _Session([{"method": "  Adaptive "}])
        self.assertEqual(method.load_method(session), "adaptive")

    def test_choosing_one_writes_its_name(self) -> None:
        session = _Session()
        self.assertTrue(method.set_method(session, "ADAPTIVE"))
        procedure, params = session.calls[0]
        self.assertIn("usp_sampling_method_set", procedure)
        self.assertEqual(params, {"method": "adaptive"})

    def test_a_method_that_does_not_exist_is_never_sent(self) -> None:
        session = _Session()
        self.assertFalse(method.set_method(session, "vibes"))
        self.assertEqual(session.calls, [])

    def test_a_database_without_the_procedure_says_it_did_not(self) -> None:
        self.assertFalse(method.set_method(_Session(fails=True), "adaptive"))


if __name__ == "__main__":
    unittest.main()
