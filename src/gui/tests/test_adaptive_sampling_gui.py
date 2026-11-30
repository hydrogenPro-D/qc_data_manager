"""The adaptive sampling sub tab: what it draws, and the two ways out of it."""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import QEvent, QPoint, QPointF, Qt
from PyQt6.QtGui import QHelpEvent, QMouseEvent
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QToolTip

from src.gui.date_display import format_utc_timestamp_for_display
from src.gui.adaptive_sampling_gui import COMMIT_MS, AdaptiveSamplingWidget
from src.gui.widgets.sampling_history import (
    PROBE,
    TESTED_BAD,
    TESTED_GOOD,
    UNTESTED,
    Timeline,
    VatSampling,
    levels_of,
    spaced_levels,
)

_app = QApplication.instance() or QApplication([])


def vat(name: str, **fields) -> VatSampling:
    """One vat, holding at 1 in 25 unless the test says otherwise."""
    settings = dict(interval=25, proposed=25, automatic=True, floor=6,
                    ceiling=35, recent=(TESTED_GOOD, UNTESTED),
                    history=(25, 25))
    settings.update(fields)
    return VatSampling(vat=name, **settings)


class TestWhatItDraws(unittest.TestCase):

    def setUp(self) -> None:
        self.widget = AdaptiveSamplingWidget()

    def test_a_card_per_vat(self) -> None:
        self.widget.show_vats([vat("28"), vat("29"), vat("30")])
        self.assertEqual(sorted(self.widget._cards), ["28", "29", "30"])

    def test_the_rate_is_the_headline(self) -> None:
        self.widget.show_vats([vat("28", interval=8)])
        self.assertEqual(self.widget._cards["28"].rate.text(), "1 in 8")

    def test_a_vat_with_no_interval_says_so_rather_than_showing_a_zero(self) -> None:
        self.widget.show_vats([vat("28", interval=0)])
        self.assertEqual(self.widget._cards["28"].rate.text(), "not set")

    def test_every_vat_gets_its_own_history(self) -> None:
        """All three fit, so none of them has to be chosen to be seen."""
        self.widget.show_vats([vat("28"), vat("29"), vat("30")])
        self.assertEqual(sorted(self.widget.timelines), ["28", "29", "30"])

    def test_each_history_is_titled_with_its_vat(self) -> None:
        """In the row, not over it: a heading line each cost the card the
        room it needs to hold three vats without scrolling."""
        self.widget.show_vats([vat("29")])
        self.assertEqual(self.widget.timelines["29"].title.text(), "Vat 29")

    def test_each_history_is_the_marks_of_that_vat(self) -> None:
        bad = (TESTED_BAD, PROBE, TESTED_GOOD)
        self.widget.show_vats([vat("28"), vat("29", recent=bad)])
        self.assertEqual(self.widget.timelines["29"].strip._marks, bad)

    def test_a_vat_that_has_gone_takes_its_history_with_it(self) -> None:
        self.widget.show_vats([vat("28"), vat("29")])
        self.widget.show_vats([vat("28")])
        self.assertEqual(list(self.widget.timelines), ["28"])

    def test_the_legend_covers_every_vat_on_screen(self) -> None:
        """One key over the lot, so a failure in vat 29 is explained even
        while vat 28 has nothing but passes."""
        self.widget.show_vats([vat("28", recent=(TESTED_GOOD,)),
                               vat("29", recent=(TESTED_BAD,))])
        drawn = [self.widget.legend.itemAt(i).widget().text()
                 for i in range(self.widget.legend.count())
                 if self.widget.legend.itemAt(i).widget() is not None]
        self.assertIn("tested, failed", drawn)

    def test_the_legend_names_only_the_marks_on_the_strip(self) -> None:
        """A colour nobody can see on screen is a question, not a key."""
        self.widget.show_vats([vat("28", recent=(TESTED_GOOD, UNTESTED))])
        drawn = [self.widget.legend.itemAt(i).widget().text()
                 for i in range(self.widget.legend.count())
                 if self.widget.legend.itemAt(i).widget() is not None]
        self.assertIn("tested, passed", drawn)
        self.assertNotIn("tested, failed", drawn)

    def test_a_probe_is_explained_once_there_is_one(self) -> None:
        self.widget.show_vats([vat("28", recent=(TESTED_GOOD, PROBE))])
        drawn = [self.widget.legend.itemAt(i).widget().text()
                 for i in range(self.widget.legend.count())
                 if self.widget.legend.itemAt(i).widget() is not None]
        self.assertIn("tested after a failure, not counted", drawn)


class TestPointingAtATick(unittest.TestCase):
    """A tick is a coloured line; hovering it says which electrode it was."""

    def setUp(self) -> None:
        self.widget = AdaptiveSamplingWidget()
        self.widget.show_vats([vat(
            "30", recent=(TESTED_GOOD, UNTESTED, TESTED_BAD),
            electrodes=(("B100", "2026-07-28 22:33:00"), ("B101", ""),
                        ("B102", "2026-07-29 06:05:00")))])
        self.strip = self.widget.timelines["30"].strip

    def _tip(self, index: int) -> str:
        """What the middle of one slot says."""
        return self.strip.tip_at(int((index + 0.5) * self.strip._pitch))

    def test_it_names_the_electrode_and_when_it_was_made(self) -> None:
        # The stamp is stored in UTC and read on the operator's clock, the
        # same conversion the Electrodes table makes, so the test asks for it
        # rather than writing down one machine's answer.
        made = format_utc_timestamp_for_display("2026-07-28 22:33:00")
        self.assertEqual(self._tip(0), f"B100  tested, passed\nMade {made}")

    def test_a_failure_says_so(self) -> None:
        self.assertIn("B102", self._tip(2))
        self.assertIn("tested, failed", self._tip(2))

    def test_an_untested_tick_says_nothing(self) -> None:
        """It is drawn to show the spacing, and naming it would invite
        reading the gaps as results."""
        self.assertEqual(self._tip(1), "")

    def test_past_either_end_says_nothing(self) -> None:
        self.assertEqual(self.strip.tip_at(10_000), "")
        self.assertEqual(self.strip.tip_at(-5), "")

    def test_the_hover_itself_puts_it_on_screen(self) -> None:
        where = QPoint(int(0.5 * self.strip._pitch), 10)
        self.strip.event(QHelpEvent(QEvent.Type.ToolTip, where, where))
        self.assertIn("B100", QToolTip.text())

    def test_the_move_itself_puts_it_on_screen(self) -> None:
        """Not Qt's tooltip event, which arrives most of a second later: on
        a row of ticks that long a wait reads as nothing being hoverable."""
        self.assertTrue(self.strip.hasMouseTracking())
        where = QPointF(0.5 * self.strip._pitch, 10)
        self.strip.mouseMoveEvent(QMouseEvent(
            QEvent.Type.MouseMove, where, where, Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
        self.assertIn("B100", QToolTip.text())


class TestTheProposal(unittest.TestCase):
    """Manual and automatic are the same method, offered two ways."""

    def setUp(self) -> None:
        self.applied: list = []
        self.switched: list = []
        self.widget = AdaptiveSamplingWidget(
            on_apply=lambda name, interval: self.applied.append((name, interval)),
            on_auto_changed=lambda name, on: self.switched.append((name, on)))

    def test_a_different_rate_is_offered_while_the_switch_is_off(self) -> None:
        self.widget.show_vats([vat("30", automatic=False, proposed=32)])
        card = self.widget._cards["30"]
        self.assertTrue(card.apply_button.isVisibleTo(card))
        self.assertEqual(card.note.text(), "Suggested: 32")

    def test_a_hand_set_vat_reads_as_a_suggestion_not_as_bounds(self) -> None:
        """Nothing is moving it inside the bounds, so they say nothing."""
        self.widget.show_vats([vat("30", automatic=False)])
        self.assertEqual(self.widget._cards["30"].note.text(),
                         "Suggested sampling interval: 25")

    def test_an_automatic_vat_says_nothing_under_the_switch(self) -> None:
        """Nothing is being suggested: the figure above is what it set."""
        self.widget.show_vats([vat("30", automatic=True)])
        self.assertEqual(self.widget._cards["30"].note.text(), "")

    def test_nothing_is_offered_when_the_method_agrees(self) -> None:
        self.widget.show_vats([vat("30", automatic=False, proposed=25)])
        card = self.widget._cards["30"]
        self.assertFalse(card.apply_button.isVisibleTo(card))

    def test_nothing_is_offered_while_it_adjusts_itself(self) -> None:
        """An automatic vat has already written what the method said, so an
        Apply button there would be asking for something already done."""
        self.widget.show_vats([vat("30", automatic=True, proposed=32)])
        card = self.widget._cards["30"]
        self.assertFalse(card.apply_button.isVisibleTo(card))

    def test_applying_sends_the_proposed_rate_out(self) -> None:
        self.widget.show_vats([vat("30", automatic=False, proposed=32)])
        self.widget._cards["30"].apply_button.click()
        self.assertEqual(self.applied, [("30", 32)])

    def test_a_hand_set_vat_is_typed_into_on_this_tab_too(self) -> None:
        """The same box as the other tab, so a rate can be set where it is
        being read rather than only on the method that is switched off."""
        self.widget.show_vats([vat("30", automatic=False, interval=18)])
        card = self.widget._cards["30"]
        self.assertTrue(card.rate_box.isVisibleTo(card))
        self.assertFalse(card.rate.isVisibleTo(card))
        self.assertEqual(card.rate_box.value(), 18)

    def test_an_automatic_vat_is_read_not_typed(self) -> None:
        self.widget.show_vats([vat("30", automatic=True, interval=18)])
        card = self.widget._cards["30"]
        self.assertFalse(card.rate_box.isVisibleTo(card))
        self.assertEqual(card.rate.text(), "1 in 18")

    def test_typing_a_rate_writes_it_once_it_settles(self) -> None:
        self.widget.show_vats([vat("30", automatic=False, interval=18)])
        self.widget._cards["30"].rate_box.setValue(31)
        QTest.qWait(COMMIT_MS + 120)
        self.assertEqual(self.applied, [("30", 31)])

    def test_a_run_of_steps_is_one_write_not_twenty(self) -> None:
        """A held arrow repeats every fiftieth of a second and each write
        costs a third of one. Written per step, the box froze and the figure
        snapped back, which read as an arrow that did not work."""
        self.widget.show_vats([vat("30", automatic=False, interval=18)])
        box = self.widget._cards["30"].rate_box
        for _ in range(20):
            box.stepUp()
        self.assertEqual(self.applied, [])
        QTest.qWait(COMMIT_MS + 120)
        self.assertEqual(self.applied, [("30", 38)])

    def test_pressing_enter_does_not_wait(self) -> None:
        self.widget.show_vats([vat("30", automatic=False, interval=18)])
        box = self.widget._cards["30"].rate_box
        box.setValue(22)
        box.editingFinished.emit()
        self.assertEqual(self.applied, [("30", 22)])

    def test_a_refresh_mid_edit_leaves_the_figure_alone(self) -> None:
        """Every minute something redraws this card. It must not pull the
        number out from under the hand that is setting it."""
        self.widget.show_vats([vat("30", automatic=False, interval=18)])
        box = self.widget._cards["30"].rate_box
        box.stepUp()
        self.widget.show_vats([vat("30", automatic=False, interval=18)])
        self.assertEqual(box.value(), 19)
        QTest.qWait(COMMIT_MS + 120)
        self.assertEqual(self.applied, [("30", 19)])

    def test_typing_it_back_to_what_it_was_writes_nothing(self) -> None:
        self.widget.show_vats([vat("30", automatic=False, interval=18)])
        box = self.widget._cards["30"].rate_box
        box.stepUp()
        box.stepDown()
        QTest.qWait(COMMIT_MS + 120)
        self.assertEqual(self.applied, [])

    def test_filling_the_card_writes_nothing(self) -> None:
        """A redraw is what the database already holds, not an edit."""
        self.widget.show_vats([vat("30", automatic=False, interval=18)])
        self.widget.show_vats([vat("30", automatic=False, interval=12)])
        self.assertEqual(self.applied, [])

    def test_the_box_is_shut_while_the_other_method_decides(self) -> None:
        self.widget.set_in_charge(False)
        self.widget.show_vats([vat("30", automatic=False, interval=18)])
        self.assertFalse(self.widget._cards["30"].rate_box.isEnabled())

    def test_the_switch_asks_rather_than_moves(self) -> None:
        """The card is redrawn from what the database says, so a switch that
        moved itself would promise something that had not happened."""
        self.widget.show_vats([vat("28", automatic=False)])
        card = self.widget._cards["28"]
        card.switch.requested.emit(True)
        self.assertEqual(self.switched, [("28", True)])
        self.assertFalse(card.switch.is_on())

    def test_it_survives_having_nowhere_to_send_anything(self) -> None:
        widget = AdaptiveSamplingWidget()
        widget.show_vats([vat("30", automatic=False, proposed=32)])
        widget._cards["30"].apply_button.click()
        widget._cards["30"].switch.requested.emit(True)


class TestTheEvidenceStrip(unittest.TestCase):

    def test_it_draws_one_tick_per_electrode(self) -> None:
        widget = AdaptiveSamplingWidget()
        marks = (UNTESTED,) * 20 + (TESTED_BAD, PROBE) + (TESTED_GOOD,) * 3
        widget.show_vats([vat("28", recent=marks)])
        widget.timelines['28'].strip.resize(400, 34)
        widget.timelines['28'].strip.grab()
        self.assertEqual(len(widget.timelines['28'].strip._marks), 25)


class TestTheTrack(unittest.TestCase):

    def test_it_takes_the_bounds_with_the_values(self) -> None:
        widget = AdaptiveSamplingWidget()
        widget.show_vats([vat("29", history=(22, 22, 8), floor=6, ceiling=35)])
        self.assertEqual(widget.timelines['29'].track._values, (22, 22, 8))
        self.assertEqual((widget.timelines['29'].track._floor, widget.timelines['29'].track._ceiling), (6, 35))

    def test_a_flat_history_still_draws(self) -> None:
        """A vat that has never moved is the common case, not an empty chart."""
        widget = AdaptiveSamplingWidget()
        widget.show_vats([vat("28", history=(25,) * 60)])
        widget.timelines['28'].track.resize(400, 96)
        widget.timelines['28'].track.grab()


class TestTheAxis(unittest.TestCase):
    """An ordinary scale, so a point can be read off the chart without a label
    sitting on it."""

    def test_it_counts_in_round_numbers(self) -> None:
        self.assertEqual(levels_of((25, 25), floor=6, ceiling=35),
                         [6, 10, 20, 30, 35])

    def test_the_step_follows_the_range(self) -> None:
        """A tight scale is not drawn in tens, and a wide one is not drawn in
        ones."""
        self.assertEqual(levels_of((3, 9), floor=1, ceiling=10), [1, 5, 10])
        self.assertEqual(levels_of((100, 240), floor=50, ceiling=300),
                         [50, 100, 200, 300])

    def test_the_ends_are_always_named(self) -> None:
        """They are what the chart is drawn against, round or not."""
        self.assertEqual(levels_of((7, 31))[0], 7)
        self.assertEqual(levels_of((7, 31))[-1], 31)

    def test_a_round_figure_on_top_of_an_end_is_dropped(self) -> None:
        self.assertEqual(levels_of((10, 11, 39), floor=10, ceiling=39),
                         [10, 20, 30, 39])

    def test_a_vat_that_never_moved_has_one_number(self) -> None:
        self.assertEqual(levels_of((25, 25), floor=25, ceiling=25), [25])

    def test_nothing_to_scale(self) -> None:
        self.assertEqual(levels_of(()), [])

    def test_a_short_chart_gets_fewer_numbers_not_a_stack_of_them(self) -> None:
        """The statistical tab draws the same line in a third of the height."""
        levels = levels_of((25,) * 5, floor=6, ceiling=35)
        self.assertEqual(spaced_levels(levels, 6, 35, 240), levels)
        self.assertEqual(spaced_levels(levels, 6, 35, 55), [6, 20, 35])
        self.assertEqual(spaced_levels(levels, 6, 35, 40), [6, 35])

    def test_the_ends_survive_the_thinning(self) -> None:
        """They are what the chart is drawn against, however little room
        there is."""
        for height in (240, 90, 55, 30, 10):
            kept = spaced_levels([6, 10, 20, 30, 35], 6, 35, height)
            self.assertEqual((kept[0], kept[-1]), (6, 35), height)


class TestARowWithoutTheTicks(unittest.TestCase):
    """The rate alone, which is how the statistical tab shows the history."""

    def setUp(self) -> None:
        self.row = Timeline(marks=False)
        self.row.show_history("29", (TESTED_GOOD, UNTESTED), (25, 25), 6, 35)

    def test_the_evidence_is_left_out(self) -> None:
        self.assertFalse(self.row.strip.isVisibleTo(self.row))

    def test_the_line_is_still_drawn(self) -> None:
        self.assertEqual(self.row.track._values, (25, 25))

    def test_the_name_stands_over_the_axis_not_over_a_strip(self) -> None:
        """The chart and the axis are separate widgets of the same height, so
        whatever stands over one has to stand over the other."""
        self.assertEqual(self.row.title.height(), Timeline.NAME_HEIGHT)
        self.row.resize(400, 120)
        self.assertEqual(self.row.track.height(), self.row.axis.height())


class TestPointingAtTheChart(unittest.TestCase):
    """What the rate was there, and when there was."""

    def setUp(self) -> None:
        self.widget = AdaptiveSamplingWidget()
        self.widget.show_vats([vat(
            "30", recent=(TESTED_GOOD, UNTESTED, TESTED_BAD), history=(0, 25, 8),
            electrodes=(("B100", "2026-07-28 22:33:00"), ("B101", ""),
                        ("B102", "2026-07-29 06:05:00")))])
        self.track = self.widget.timelines["30"].track

    def _tip(self, index: int) -> str:
        return self.track.tip_at(int((index + 0.5) * self.track._pitch))

    def test_it_says_the_rate_and_the_date(self) -> None:
        when = format_utc_timestamp_for_display("2026-07-29 06:05:00")
        self.assertEqual(self._tip(2), f"1 in 8\n{when}")

    def test_anywhere_in_the_column_answers_not_only_the_line(self) -> None:
        """The question is what the rate was there, and the line is only
        where it happens to be drawn."""
        self.assertIn("1 in 25", self.track.tip_at(1.5 * self.track._pitch))

    def test_before_there_was_a_rate_to_measure(self) -> None:
        self.assertTrue(self._tip(0).startswith("no rate yet"))

    def test_past_either_end_says_nothing(self) -> None:
        self.assertEqual(self.track.tip_at(10_000), "")
        self.assertEqual(self.track.tip_at(-5), "")

    def test_a_history_with_no_dates_still_gives_the_rate(self) -> None:
        self.widget.show_vats([vat("30", recent=(TESTED_GOOD,), history=(25,))])
        track = self.widget.timelines["30"].track
        self.assertEqual(track.tip_at(0.5 * track._pitch), "1 in 25")


if __name__ == "__main__":
    unittest.main()
