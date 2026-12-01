"""The model panel: what it says, and what it refuses to say.

Handed a :class:`SampleScore` directly, never the model. Scoring a frame takes
seconds and loads torch; none of that is what these tests are about.
"""

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication

from src.data_access.sem_edx.crack_scoring import FrameScore, SampleScore
from src.gui.widgets.crack_score_panel import (
    DEMO_TEXT, MIN_THINKING_MS, CrackScorePanel,
)

_app = QApplication.instance() or QApplication([])


def frame(score: float, band: int, note: str = "") -> FrameScore:
    return FrameScore(path=f"{score}.tif", score=score, band=band,
                      band_name="", note=note)


def scored(*frames, model_id: str = "dino_small@2026-11-26+77f0de0c",
           notes=()) -> SampleScore:
    return SampleScore(frames=tuple(frames), model_id=model_id,
                       notes=tuple(notes))


class TestWhatItShows(unittest.TestCase):

    def setUp(self) -> None:
        self.panel = CrackScorePanel()

    def test_the_figure_and_its_classification(self) -> None:
        self.panel.set_note("Microcracks")
        self.panel.show_score(scored(frame(0.43, 2)))
        self.assertEqual(self.panel.headline.text(), "0.430")
        self.assertEqual(self.panel.band.text(),
                         "Model assessment: Microcracks")

    def test_the_operator_is_named_beside_it(self) -> None:
        self.panel.set_note("Fine")
        self.panel.show_score(scored(frame(0.43, 2)))
        self.assertIn("Fine", self.panel.human.text())

    def test_a_sample_nobody_classified_says_so(self) -> None:
        """Once, on the operator's own line. There is no distance to report."""
        self.panel.set_note("")
        self.panel.show_score(scored(frame(0.43, 2)))
        self.assertIn("not classified", self.panel.human.text())
        self.assertEqual(self.panel.verdict.text(), "")

    def test_the_worst_frame_is_the_one_shown(self) -> None:
        self.panel.show_score(scored(frame(0.12, 0), frame(0.88, 4)))
        self.assertEqual(self.panel.headline.text(), "0.880")

    def test_the_model_id_is_reachable_without_cluttering_the_panel(self) -> None:
        """A score kept without it cannot be compared after a retrain, but
        nobody reading the panel wants an audit trail printed on it."""
        self.panel.show_score(scored(frame(0.43, 2)))
        self.assertIn("dino_small@", self.panel.toolTip())
        self.assertNotIn("dino_small@", self.panel.detail.text())

    def test_it_is_stamped_demo(self) -> None:
        self.assertEqual(DEMO_TEXT, "DEMO")
        self.assertIsNotNone(self.panel.stamp)


class TestTheFlag(unittest.TestCase):

    def setUp(self) -> None:
        self.panel = CrackScorePanel()

    def show(self, band: int, note: str) -> None:
        self.panel.set_note(note)
        self.panel.show_score(scored(frame(0.5, band)))

    def test_agreement_says_nothing_at_all(self) -> None:
        """The two lines above already say the same words twice."""
        self.show(2, "Microcracks")
        self.assertFalse(self.panel.flag.isVisibleTo(self.panel))
        self.assertEqual(self.panel.verdict.text(), "")
        self.assertFalse(self.panel.verdict.isVisibleTo(self.panel))

    def test_one_step_is_a_matter_of_taste_and_goes_unsaid(self) -> None:
        """Two people looking at the same foam land a step apart all day."""
        self.show(1, "Fine")
        self.assertFalse(self.panel.flag.isVisibleTo(self.panel))
        self.assertEqual(self.panel.verdict.text(), "")

    def test_two_steps_is_flagged(self) -> None:
        self.show(2, "Fine")
        self.assertTrue(self.panel.flag.isVisibleTo(self.panel))
        self.assertIn("2 steps worse", self.panel.verdict.text())

    def test_and_so_is_two_steps_the_other_way(self) -> None:
        self.show(0, "Microcracks")
        self.assertTrue(self.panel.flag.isVisibleTo(self.panel))
        self.assertIn("milder", self.panel.verdict.text())

    def test_changing_the_result_redraws_without_scoring_again(self) -> None:
        """The import dialog's box moves while the panel already has its
        answer. Reading the captures again would cost seconds for nothing."""
        self.show(2, "Fine")
        self.assertTrue(self.panel.flag.isVisibleTo(self.panel))
        self.panel.set_note("Microcracks")
        self.assertFalse(self.panel.flag.isVisibleTo(self.panel))
        self.assertEqual(self.panel.headline.text(), "0.500")


class TestTheAnimation(unittest.TestCase):
    """It is the only thing on screen while the model reads, and it stops."""

    def setUp(self) -> None:
        self.panel = CrackScorePanel()

    def test_waiting_puts_the_figures_away_and_the_network_up(self) -> None:
        self.panel.waiting()
        self.assertTrue(self.panel.brain.isVisibleTo(self.panel))
        self.assertFalse(self.panel.headline.isVisibleTo(self.panel))

    def test_the_answer_puts_it_back(self) -> None:
        self.panel.waiting()
        self.panel._reveal()
        self.assertFalse(self.panel.brain.isVisibleTo(self.panel))
        self.assertTrue(self.panel.headline.isVisibleTo(self.panel))

    def test_a_score_handed_straight_in_is_drawn_at_once(self) -> None:
        """Nothing was waiting, so there is nothing to wait for."""
        self.panel.show_score(scored(frame(0.43, 2)))
        self.assertFalse(self.panel.brain.isVisibleTo(self.panel))

    def test_an_answer_that_beats_the_animation_waits_for_it(self) -> None:
        """A score read back from the database arrives in milliseconds, and a
        panel that flickers once looks like a fault rather than an event.

        The wait itself is not sat through here: a second and a half of a live
        event loop in a test is a second and a half of every other test's
        leftovers firing.
        """
        self.panel.waiting()
        self.panel.show_score(scored(frame(0.43, 2)))
        self.assertTrue(self.panel.brain.isVisibleTo(self.panel))
        self.assertTrue(self.panel._reveal_timer.isActive())
        self.assertLessEqual(self.panel._reveal_timer.remainingTime(),
                             MIN_THINKING_MS)
        # The figures are written even so: only showing them is deferred.
        self.assertEqual(self.panel.headline.text(), "0.430")

        self.panel._reveal()
        self.assertFalse(self.panel.brain.isVisibleTo(self.panel))
        self.assertTrue(self.panel.headline.isVisibleTo(self.panel))

    def test_closing_the_window_cancels_the_pending_reveal(self) -> None:
        """It fires over a second later, into a panel that may be gone."""
        self.panel.waiting()
        self.panel.show_score(scored(frame(0.43, 2)))
        self.panel.stop()
        self.assertFalse(self.panel._reveal_timer.isActive())

    def test_it_does_not_repaint_while_it_is_off_screen(self) -> None:
        """A repainting widget behind a closed window is a tablet's battery."""
        brain = self.panel.brain
        brain.show()
        brain.start()
        self.assertTrue(brain._timer.isActive())
        brain.hide()
        self.assertFalse(brain._timer.isActive())


class TestWhoseOpinionIsShown(unittest.TestCase):
    """The operator's line is only shown where it is not already on screen."""

    def test_beside_a_result_box_it_is_not_repeated(self) -> None:
        panel = CrackScorePanel(show_operator=False)
        panel.set_note("Fine")
        panel.show_score(scored(frame(0.9, 4)))
        self.assertEqual(panel.human.text(), "")
        self.assertFalse(panel.human.isVisibleTo(panel))

    def test_but_how_far_apart_they_are_is_still_said(self) -> None:
        """Nothing else in the window shows that."""
        panel = CrackScorePanel(show_operator=False)
        panel.set_note("Fine")
        panel.show_score(scored(frame(0.9, 4)))
        self.assertIn("worse than the operator", panel.verdict.text())
        self.assertTrue(panel.flag.isVisibleTo(panel))

    def test_the_image_viewer_has_no_such_box_so_it_keeps_it(self) -> None:
        panel = CrackScorePanel()
        panel.set_note("Fine")
        panel.show_score(scored(frame(0.9, 4)))
        self.assertIn("Fine", panel.human.text())


class TestWhenItCannot(unittest.TestCase):

    def setUp(self) -> None:
        self.panel = CrackScorePanel()

    def test_no_image_is_said_plainly(self) -> None:
        self.panel.show_score(SampleScore(error="No image for this sample."))
        self.assertEqual(self.panel.headline.text(), "No score")
        self.assertIn("No image", self.panel.band.text())
        self.assertFalse(self.panel.flag.isVisibleTo(self.panel))

    def test_nothing_at_all_is_survivable(self) -> None:
        self.panel.show_score(None)
        self.assertEqual(self.panel.headline.text(), "No score")

    def test_an_off_distribution_frame_is_surfaced_not_swallowed(self) -> None:
        """The model's own README is explicit about this."""
        result = scored(frame(0.43, 2, "resized"),
                        notes=("a.tif: not 2560x1920, resized",))
        self.panel.show_score(result)
        self.assertIn("not 2560x1920", self.panel.detail.text())

    def test_frames_that_disagree_are_called_out(self) -> None:
        self.panel.show_score(scored(frame(0.10, 0), frame(0.75, 3)))
        self.assertIn("disagree", self.panel.detail.text())

    def test_stopping_a_panel_that_never_started_is_safe(self) -> None:
        self.panel.stop()
        self.panel.stop()


if __name__ == "__main__":
    unittest.main()
