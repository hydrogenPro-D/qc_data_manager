"""The QC Sampling tab shell: two methods, one interface for MainWindow."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pandas as pd
from PyQt6.QtWidgets import QApplication

from unittest.mock import patch

from src.data_access.electrodes.electrode_columns import ElectrodeStatus
from src.data_access.sampling import demo_history
from src.data_access.sampling.bath_age import BathAge
from src.data_access.sampling.interval_history import IntervalChange
from src.data_access.sampling.recent import PROBE, TESTED_BAD, TESTED_GOOD
from src.gui.widgets.vat_rate_card import CARD_HEIGHT
from src.gui.sampling_tabs import (
    ADAPTIVE,
    ADAPTIVE_METHOD,
    DIMMED,
    STATISTICAL,
    STATISTICAL_METHOD,
    QcSamplingTabs,
)

_app = QApplication.instance() or QApplication([])

# The made up history stands in for the method until there is one. These tests
# are about the real wiring, so it is switched off for the module rather than
# asserted around.
_demo = patch.object(demo_history, "DEMO", False)


def setUpModule() -> None:  # noqa: N802 (unittest naming)
    _demo.start()


def tearDownModule() -> None:  # noqa: N802 (unittest naming)
    _demo.stop()

TESTED_RELEASED = str(ElectrodeStatus.TESTED_AND_RELEASED)
TESTED_SCRAPPED = str(ElectrodeStatus.TESTED_AND_SCRAPPED)
NOT_TESTED = str(ElectrodeStatus.NOT_TESTED)


def frame(rows) -> pd.DataFrame:
    return pd.DataFrame([{"Marking": marking, "Status": status, "Vat": vat}
                         for marking, status, vat in rows])


class TestTheShell(unittest.TestCase):

    def setUp(self) -> None:
        self.tabs = QcSamplingTabs(get_intervals=lambda: {"28": 25, "29": 8})

    def test_the_adaptive_method_is_the_one_that_opens(self) -> None:
        names = [self.tabs.tabs.tabText(i) for i in range(self.tabs.tabs.count())]
        self.assertEqual(names, [ADAPTIVE, STATISTICAL])
        self.assertEqual(self.tabs.tabs.currentIndex(), 0)

    def test_the_frame_belongs_to_the_tab_that_measures_it(self) -> None:
        rows = [("B100", TESTED_RELEASED, "28")]
        self.tabs.frame = frame(rows)
        self.assertIs(self.tabs.frame, self.tabs.statistical.frame)

    def test_a_frame_reaches_the_cards(self) -> None:
        rows = [("B100", TESTED_RELEASED, "29"), ("B101", TESTED_SCRAPPED, "29")]
        self.tabs.frame = frame(rows)
        self.assertEqual(self.tabs.adaptive._vats["29"].recent,
                         (TESTED_GOOD, TESTED_BAD))

    def test_every_working_vat_gets_a_card_even_with_nothing_in_it(self) -> None:
        self.assertEqual(sorted(self.tabs.adaptive._cards), ["28", "29", "30"])

    def test_the_stored_interval_is_what_the_card_shows(self) -> None:
        self.tabs.reload_intervals()
        self.assertEqual(self.tabs.adaptive._vats["29"].interval, 8)

    def test_a_vat_nobody_has_set_reads_at_the_default(self) -> None:
        self.tabs.reload_intervals()
        self.assertEqual(self.tabs.adaptive._vats["30"].interval, 25)

    def test_a_vat_with_nothing_tested_is_proposed_the_floor(self) -> None:
        """Nothing has been proved about it, so it earns no slack."""
        self.tabs.reload_intervals()
        floor = self.tabs._ladder.floor
        for vat in self.tabs.adaptive._vats.values():
            self.assertEqual(vat.proposed, floor, vat.vat)
        # Which is already what vat 29 is set to, so it has nothing to apply.
        self.assertFalse(self.tabs.adaptive._vats["29"].waiting)
        self.assertTrue(self.tabs.adaptive._vats["28"].waiting)


class TestWhichMethodDecides(unittest.TestCase):
    """One owner for the interval, and a page that shows it is not the one."""

    def setUp(self) -> None:
        self.chosen: list = []
        self.tabs = QcSamplingTabs(get_intervals=lambda: {"28": 25},
                                   on_method_changed=self.chosen.append)

    def _opacity(self, page) -> float:
        effect = page.graphicsEffect()
        return 1.0 if effect is None else effect.opacity()

    def test_it_opens_hand_set_which_is_how_the_plant_runs(self) -> None:
        self.assertEqual(self.tabs.method(), STATISTICAL_METHOD)

    def test_the_adaptive_cards_cannot_act_while_it_is_hand_set(self) -> None:
        card = self.tabs.adaptive._cards["28"]
        self.assertFalse(card.switch.isEnabled())
        self.assertFalse(card.apply_button.isEnabled())

    def test_handing_it_over_frees_the_cards_and_locks_the_boxes(self) -> None:
        self.tabs.set_method(ADAPTIVE_METHOD)
        self.assertTrue(self.tabs.adaptive._cards["28"].switch.isEnabled())
        self.assertFalse(self.tabs.statistical._intervals_editable)

    def test_the_page_not_in_charge_is_faded(self) -> None:
        self.assertEqual(self._opacity(self.tabs.adaptive), DIMMED)
        self.assertEqual(self._opacity(self.tabs.statistical), 1.0)

    def test_and_the_fade_follows_the_choice(self) -> None:
        self.tabs.set_method(ADAPTIVE_METHOD)
        self.assertEqual(self._opacity(self.tabs.statistical), DIMMED)
        self.assertEqual(self._opacity(self.tabs.adaptive), 1.0)

    def test_choosing_from_the_buttons_is_reported_out(self) -> None:
        self.tabs.method_choice.buttons[ADAPTIVE_METHOD].click()
        self.assertEqual(self.chosen, [ADAPTIVE_METHOD])
        self.assertEqual(self.tabs.method(), ADAPTIVE_METHOD)

    def test_the_buttons_show_which_one_is_in_charge(self) -> None:
        self.tabs.set_method(ADAPTIVE_METHOD)
        self.assertTrue(self.tabs.method_choice.buttons[ADAPTIVE_METHOD].isChecked())
        self.assertFalse(
            self.tabs.method_choice.buttons[STATISTICAL_METHOD].isChecked())

    def test_a_name_it_does_not_know_reads_as_hand_set(self) -> None:
        self.tabs.set_method("something else")
        self.assertEqual(self.tabs.method(), STATISTICAL_METHOD)


class TestTheTwoColumnsMatch(unittest.TestCase):
    """The panels stand in the same corner of two tabs, so they line up."""

    def test_a_card_is_the_same_height_on_either_tab(self) -> None:
        tabs = QcSamplingTabs(get_intervals=lambda: {"28": 25})
        self.tabs = tabs                      # held, or Qt tears it down
        tabs.reload_intervals()
        tabs.statistical._interval_rows(tabs.statistical._interval_panels[0],
                                        ["28"])
        adaptive = tabs.adaptive._cards["28"]
        statistical = tabs.statistical._interval_panels[0]["rows"]["28"]["card"]
        self.assertEqual(adaptive.minimumHeight(), CARD_HEIGHT)
        self.assertEqual(statistical.minimumHeight(), CARD_HEIGHT)


class TestWhereTheHistoryComesFrom(unittest.TestCase):
    """A test build can draw the strips from the real plant instead."""

    def setUp(self) -> None:
        self.tabs = QcSamplingTabs(get_intervals=lambda: {"28": 25})
        self.tabs.frame = frame([("B100", TESTED_RELEASED, "28")])

    def test_without_one_it_reads_the_app_s_own_frame(self) -> None:
        self.assertEqual(self.tabs.adaptive._vats["28"].recent, (TESTED_GOOD,))

    def test_a_production_frame_is_what_the_strip_draws(self) -> None:
        self.tabs.set_history_frame(frame([("B200", TESTED_SCRAPPED, "28"),
                                           ("B201", TESTED_RELEASED, "28")]))
        self.assertEqual(self.tabs.adaptive._vats["28"].recent,
                         (TESTED_BAD, TESTED_GOOD))

    def test_taking_it_away_puts_the_tab_back(self) -> None:
        self.tabs.set_history_frame(frame([("B200", TESTED_SCRAPPED, "28")]))
        self.tabs.set_history_frame(None)
        self.assertEqual(self.tabs.adaptive._vats["28"].recent, (TESTED_GOOD,))

    def test_the_rate_line_is_what_was_recorded_and_nothing_else(self) -> None:
        """It used to be read back off how far apart the tests fell, which is
        a different quantity: half of QC's testing is containment, and that
        dragged the line to one in three on a vat set to one in 25."""
        rows = [(f"B{200 + n}", TESTED_RELEASED if n % 5 == 0 else NOT_TESTED,
                 "28") for n in range(60)]
        self.tabs.set_history_frame(frame(rows))
        # Tests every five electrodes, and nothing recorded. No line at all.
        self.assertEqual(set(self.tabs.adaptive._vats["28"].history), {0})


class TestOneHistoryBetweenTheMethods(unittest.TestCase):
    """The plant sampled at one rate at a time, whichever method set it, so
    both tabs draw the same thing from the same measurement."""

    def setUp(self) -> None:
        self.tabs = QcSamplingTabs(
            get_intervals=lambda: {"28": 25},
            get_history=lambda: {"28": (IntervalChange(
                vat="28", interval=25, set_by="seed"),)})
        self.tabs.reload_intervals()
        rows = [(f"B{200 + n}", TESTED_RELEASED if n % 5 == 0 else NOT_TESTED,
                 "28") for n in range(60)]
        self.tabs.frame = frame(rows)

    def test_the_statistical_tab_draws_it_too(self) -> None:
        self.assertIn("28", self.tabs.statistical.histories.timelines)

    def test_both_lines_are_the_one_record(self) -> None:
        adaptive = self.tabs.adaptive.timelines["28"].track
        statistical = self.tabs.statistical.histories.timelines["28"].track
        self.assertEqual(adaptive._values, statistical._values)
        self.assertEqual(adaptive._values[-1], 25)

    def test_the_evidence_belongs_to_the_method_that_argues_from_it(self) -> None:
        """The ticks are the adaptive method making its case. The statistical
        tab is arguing from run lengths and shows the rate alone."""
        self.assertTrue(self.tabs.adaptive.timelines["28"].strip.isVisibleTo(
            self.tabs.adaptive.timelines["28"]))
        row = self.tabs.statistical.histories.timelines["28"]
        self.assertFalse(row.strip.isVisibleTo(row))

    def test_a_production_frame_reaches_both(self) -> None:
        self.tabs.set_history_frame(frame([("B300", TESTED_SCRAPPED, "28"),
                                           ("B301", TESTED_RELEASED, "28")]))
        self.assertEqual(
            self.tabs.statistical.histories.timelines["28"].track._values,
            self.tabs.adaptive.timelines["28"].track._values)


class TestTheSwitchAndApply(unittest.TestCase):

    def setUp(self) -> None:
        self.auto: dict = {}
        self.written: list = []
        self.tabs = QcSamplingTabs(
            get_intervals=lambda: {"28": 25},
            on_interval_changed=lambda vat, n, by="person": self.written.append((vat, n, by)),
            get_auto=lambda: self.auto,
            on_auto_changed=self._remember)

    def _remember(self, vat: str, on: bool) -> None:
        self.auto[vat] = on

    def test_throwing_the_switch_is_remembered_and_redrawn(self) -> None:
        self.tabs.set_method(ADAPTIVE_METHOD)
        self.tabs.adaptive._cards["28"].switch.requested.emit(True)
        self.assertEqual(self.auto, {"28": True})
        self.assertTrue(self.tabs.adaptive._vats["28"].automatic)

    def test_without_somewhere_to_keep_it_every_vat_reads_as_hand_set(self) -> None:
        # Held, or Qt tears it down mid test and its event filter complains.
        self.spare = tabs = QcSamplingTabs(get_intervals=lambda: {})
        tabs.reload_intervals()
        self.assertFalse(any(vat.automatic
                             for vat in tabs.adaptive._vats.values()))

    def test_applying_writes_through_the_same_call_the_spin_boxes_use(self) -> None:
        self.tabs._on_apply("28", 32)
        self.assertEqual(self.written, [("28", 32, "person")])

    def test_it_survives_a_backend_that_answers_nothing(self) -> None:
        self.spare = tabs = QcSamplingTabs()
        tabs.reload_intervals()
        tabs.frame = frame([("B100", NOT_TESTED, "28")])
        tabs._on_apply("28", 32)


class TestTheRuleOnTheTab(unittest.TestCase):
    """The tab asks ``adaptive`` and draws the answer. It decides nothing."""

    def setUp(self) -> None:
        self.tabs = QcSamplingTabs(
            get_intervals=lambda: {"28": 30, "29": 30, "30": 30})
        self.tabs.reload_intervals()
        # Six passing tests in vat 28, which is five rungs of climbing.
        self.tabs.frame = frame([(f"B{300 + n}", TESTED_RELEASED, "28")
                                 for n in range(6)])

    def aged(self, amp_hours, vat: str = "28") -> None:
        self.tabs.set_bath_ages({vat: BathAge(
            vat=vat, dumped="2026-01-01 00:00:00", amp_hours=amp_hours)})

    def test_a_new_bath_climbs_only_to_its_own_ceiling(self) -> None:
        self.aged(50_000)
        vat = self.tabs.adaptive._vats["28"]
        self.assertEqual(vat.proposed, 20)
        self.assertEqual((vat.floor, vat.ceiling), (8, 20))

    def test_the_same_run_earns_more_in_a_settled_bath(self) -> None:
        self.aged(200_000)
        self.assertEqual(self.tabs.adaptive._vats["28"].proposed, 30)

    def test_an_age_nobody_could_read_counts_as_a_new_bath(self) -> None:
        self.tabs.set_bath_ages({})
        self.assertEqual(self.tabs.adaptive._vats["28"].ceiling, 20)

    def test_the_card_says_why_when_it_is_asked(self) -> None:
        self.aged(200_000)
        said = self.tabs.adaptive._cards["28"].rate.toolTip()
        self.assertIn("Settled bath", said)
        self.assertIn("6 tests", said)

    def test_a_vat_with_no_history_is_left_at_the_floor(self) -> None:
        self.aged(200_000)
        self.assertEqual(self.tabs.adaptive._vats["29"].proposed, 8)

    def test_a_test_a_failure_asked_for_buys_no_slack(self) -> None:
        """Containment is not evidence about the vat, so it is drawn apart
        and the rule does not count it."""
        self.spare = tabs = QcSamplingTabs(get_intervals=lambda: {"28": 30},
                                           get_probes=lambda: {"B302"})
        tabs.frame = frame([(f"B{300 + n}", TESTED_RELEASED, "28")
                            for n in range(3)])
        tabs.set_bath_ages({})
        vat = tabs.adaptive._vats["28"]
        self.assertEqual(vat.recent, (TESTED_GOOD, TESTED_GOOD, PROBE))
        # Two ordinary tests climbed it, 8 to 10 to 12. The probe added none.
        self.assertEqual(vat.proposed, 12)


class TestTheAutomaticWrite(unittest.TestCase):
    """TWO DELIBERATE ACTS before anything is written, both off by default."""

    def setUp(self) -> None:
        self.auto: dict = {}
        self.written: list = []
        self.tabs = QcSamplingTabs(
            get_intervals=lambda: {"28": 30},
            on_interval_changed=lambda vat, n, by="person": self.written.append((vat, n, by)),
            get_auto=lambda: self.auto)
        # Both of the reads the window feeds it, since nothing is written
        # until they have landed.
        self.tabs.frame = frame([("B100", NOT_TESTED, "28")])
        self.tabs.set_bath_ages({})

    def test_nothing_while_the_other_method_is_in_charge(self) -> None:
        self.auto["28"] = True
        self.tabs.reload_intervals()
        self.assertEqual(self.written, [])

    def test_nothing_before_the_window_has_fed_it(self) -> None:
        """The answer changes as the electrodes and the ages land, and it
        corrected itself twice on the way up before this."""
        self.spare = tabs = QcSamplingTabs(
            get_intervals=lambda: {"28": 30},
            on_interval_changed=lambda vat, n, by="person": self.written.append((vat, n, by)),
            get_auto=lambda: {"28": True})
        tabs.set_method(ADAPTIVE_METHOD)
        tabs.frame = frame([("B100", NOT_TESTED, "28")])
        self.assertEqual(self.written, [])
        tabs.set_bath_ages({})
        self.assertEqual(self.written, [("28", 8, "rule")])

    def test_nothing_for_a_vat_whose_own_switch_is_off(self) -> None:
        self.tabs.set_method(ADAPTIVE_METHOD)
        self.tabs.reload_intervals()
        self.assertEqual(self.written, [])

    def test_with_both_on_it_writes_what_the_rule_says(self) -> None:
        self.auto["28"] = True
        self.tabs.set_method(ADAPTIVE_METHOD)
        self.tabs.reload_intervals()
        self.assertEqual(self.written, [("28", 8, "rule")])

    def test_and_does_not_write_it_again_on_every_refresh(self) -> None:
        """The stored figure never changes here, so only the guard stops it."""
        self.auto["28"] = True
        self.tabs.set_method(ADAPTIVE_METHOD)
        self.tabs.reload_intervals()
        self.tabs._refresh_vats()
        self.tabs._refresh_vats()
        self.assertEqual(self.written, [("28", 8, "rule")])




if __name__ == "__main__":
    unittest.main()
