"""The crack model as the application reads it: bands, distance and frames.

Pure, and deliberately without the model itself: what is tested here is the
plant's vocabulary laid over the model's output, not DINOv2.
"""

import unittest

from src.data_access.sem_edx.crack_scoring import (
    FLAG_DISTANCE,
    FrameScore,
    SampleScore,
    SPREAD_LIMIT,
    distance,
    flagged,
    name_of_band,
    score_sample,
    severity_of_band,
    severity_of_note,
)
from src.data_access.sem_edx.sem_note_rules import CATEGORIES


def frame(score: float, band: int = 0, note: str = "") -> FrameScore:
    return FrameScore(path=f"{score}.tif", score=score, band=band,
                      band_name="", note=note)


class TestTheTwoScales(unittest.TestCase):
    """The model's bands are the operators' classifications, offset by one."""

    def test_every_band_is_one_of_the_five(self) -> None:
        self.assertEqual([name_of_band(b) for b in range(5)], list(CATEGORIES))

    def test_a_band_outside_the_five_is_named_nothing(self) -> None:
        for band in (-1, 5, 99):
            self.assertEqual(name_of_band(band), "", band)

    def test_the_offset_runs_both_ways(self) -> None:
        for band, name in enumerate(CATEGORIES):
            self.assertEqual(severity_of_note(name), severity_of_band(band))

    def test_a_note_nobody_chose_has_no_severity(self) -> None:
        """Old free text, or a sample nobody classified. Not a guess."""
        for note in ("", None, "Microcracked", "not set"):
            self.assertIsNone(severity_of_note(note), note)


class TestHowFarApart(unittest.TestCase):

    def test_the_same_classification_is_no_distance(self) -> None:
        self.assertEqual(distance(2, "Microcracks"), 0)
        self.assertFalse(flagged(2, "Microcracks"))

    def test_the_model_reading_it_worse_is_positive(self) -> None:
        self.assertEqual(distance(4, "Fine"), 4)

    def test_the_model_reading_it_milder_is_negative(self) -> None:
        self.assertEqual(distance(0, "Microcracks"), -2)

    def test_two_apart_is_flagged_either_way(self) -> None:
        self.assertTrue(flagged(0, "Microcracks"))
        self.assertTrue(flagged(2, "Fine"))

    def test_one_apart_is_a_matter_of_taste(self) -> None:
        self.assertFalse(flagged(1, "Fine"))
        self.assertEqual(FLAG_DISTANCE, 2)

    def test_nothing_to_compare_is_not_agreement(self) -> None:
        self.assertIsNone(distance(2, ""))
        self.assertFalse(flagged(2, ""))

    def test_no_band_is_no_distance(self) -> None:
        self.assertIsNone(distance(-1, "Fine"))


class TestSeveralFramesOfOneElectrode(unittest.TestCase):
    """Different spots, not repeat shots, so they legitimately differ."""

    def test_the_worst_frame_decides(self) -> None:
        """One bad corner is a bad electrode."""
        sample = SampleScore(frames=(frame(0.12, 0), frame(0.88, 4),
                                     frame(0.40, 2)))
        self.assertEqual(sample.score, 0.88)
        self.assertEqual(sample.band, 4)

    def test_frames_close_together_are_not_a_disagreement(self) -> None:
        sample = SampleScore(frames=(frame(0.38), frame(0.43), frame(0.40)))
        self.assertAlmostEqual(sample.spread, 0.05)
        self.assertFalse(sample.frames_disagree)

    def test_a_wide_spread_is(self) -> None:
        sample = SampleScore(frames=(frame(0.10), frame(0.75)))
        self.assertGreater(sample.spread, SPREAD_LIMIT)
        self.assertTrue(sample.frames_disagree)

    def test_one_frame_cannot_disagree_with_itself(self) -> None:
        sample = SampleScore(frames=(frame(0.9),))
        self.assertEqual(sample.spread, 0.0)
        self.assertFalse(sample.frames_disagree)

    def test_nothing_scored_says_so_rather_than_reading_as_clean(self) -> None:
        """A score of nought means a clean electrode. An empty panel does not."""
        sample = SampleScore(error="No image for this sample.")
        self.assertFalse(sample.scored)
        self.assertIsNone(sample.worst)
        self.assertEqual(sample.band, -1)


class TestScoringASample(unittest.TestCase):

    def test_no_images_is_answered_not_raised(self) -> None:
        """A window is waiting on this; it cannot be handed an exception."""
        for paths in ([], None, ["", "  "]):
            result = score_sample(paths)
            self.assertFalse(result.scored, paths)
            self.assertIn("No image", result.error)

    def test_a_file_that_cannot_be_read_is_reported(self) -> None:
        """A cloud only capture Windows refuses to fetch looks like this."""
        result = score_sample(["no-such-frame.tif"])
        self.assertFalse(result.scored)
        self.assertTrue(result.error)


if __name__ == "__main__":
    unittest.main()
