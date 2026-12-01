"""The crack model as the application uses it: frames in, one verdict out.

    the frames of one sample ──► a score, a band, and how it reads against
                                 the operator's own classification

WHY THERE IS A WRAPPER. ``crack_model`` is a shipped artefact with its own
README and its own release cycle, and nothing in here should edit it. This is
the layer that knows the plant's vocabulary: that the model's five bands are
the same five classifications the operators pick from, how far apart two of
them are, and what to do with several frames of one electrode.

SEVERAL FRAMES, ONE ELECTRODE. The frames are different spots, not repeat
shots, so they legitimately differ. The worst one decides, because one bad
corner is a bad electrode, and a wide spread between them is itself worth
saying out loud.

A DEMO. Nothing here writes anything, and no decision in the application reads
it. It is a second opinion on screen beside the operator's own, until somebody
decides it has earned more than that.

No Qt. Scoring is slow, seconds per frame, so the GUI runs this on a worker
thread; see ``crack_score_panel``.
"""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import dataclass, field
from pathlib import Path

from src.data_access.sem_edx.sem_note_rules import CATEGORIES

# The model's bands ARE the plant's classifications, in the same order: band 0
# is CATEGORIES[0]. Severity counts from one, so the two differ by one and
# nothing else. One vocabulary, from sem_note_rules, so the panel cannot end up
# naming a band something the result box has never heard of.
BAND_OFFSET = 1
# How far apart the model and the operator have to be before it is worth a
# flag. Two classifications is "fine" against "microcracks", which is a
# disagreement somebody should look at rather than a matter of taste.
FLAG_DISTANCE = 2
# WHERE THE PLANT STOPS ACCEPTING. 0.8 is the foot of the top band, the one
# the model calls Cracked, so a capture at or above it is one the plant would
# not pass. Marked on the scale because a number between nought and one means
# nothing to somebody who has not been told where the line is.
REJECT_SCORE = 0.8

# The model's own threshold for frames of one electrode disagreeing, from its
# README. Above this, which spot was photographed is deciding the answer.
SPREAD_LIMIT = 0.20

# One at a time. The model caches at module level and holds a torch model,
# neither of which is thread safe, and the panel can be opened twice.
_lock = threading.Lock()

# THE TWO STAGES ARE REAL. ``predict`` exposes its steps separately, so these
# are reported as they happen rather than cycled on a timer: the first is the
# crop, the contrast equalisation and the cut into 20 tiles, the second is the
# pass over every tile and the score that comes out of it.
# Names, not sentences: what they are called on screen is the GUI's business,
# the same way every other piece of display text in this application is.
STAGE_PREPARING = "preparing"
STAGE_SCORING = "scoring"


@dataclass(frozen=True)
class FrameScore:
    """One frame, scored."""

    path: str
    score: float
    band: int
    band_name: str
    # Non-empty means the frame is off what the model was trained on. The
    # README is explicit that this must be surfaced rather than swallowed.
    note: str = ""

    @property
    def name(self) -> str:
        return Path(self.path).name


@dataclass(frozen=True)
class SampleScore:
    """Every frame of one sample, and what they add up to."""

    frames: tuple[FrameScore, ...] = ()
    # Which model produced this, for keeping beside anything recorded.
    model_id: str = ""
    # Why there is nothing, in words fit for a panel. Empty when it worked.
    error: str = ""
    notes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def scored(self) -> bool:
        return bool(self.frames)

    @property
    def worst(self) -> FrameScore | None:
        """The frame that decides. One bad corner is a bad electrode."""
        return max(self.frames, key=lambda f: f.score) if self.frames else None

    @property
    def score(self) -> float:
        worst = self.worst
        return worst.score if worst else 0.0

    @property
    def band(self) -> int:
        worst = self.worst
        return worst.band if worst else -1

    @property
    def band_name(self) -> str:
        worst = self.worst
        return worst.band_name if worst else ""

    @property
    def spread(self) -> float:
        """How far apart the frames are. Above SPREAD_LIMIT, ask a person."""
        if len(self.frames) < 2:
            return 0.0
        scores = [frame.score for frame in self.frames]
        return max(scores) - min(scores)

    @property
    def frames_disagree(self) -> bool:
        return self.spread > SPREAD_LIMIT


# Where the model's own metadata lives, beside its weights.
_MODEL = Path(__file__).resolve().parent / "crack_model"
_METADATA = _MODEL / "crack_score.json"
_BUNDLE = _MODEL / "crack_score.joblib"
_model_id: str | None = None


def current_model_id() -> str:
    """Which model is installed, WITHOUT loading it.

    ``model_info()`` answers the same thing and takes three seconds, because
    it imports torch on the way. This is read when a window opens, to decide
    whether a stored score is still the current model's, and three seconds to
    find out would defeat the point of having stored it.

    The formula is the one in ``predict.bundle``: the features, the date it
    was trained, and a digest of the file itself, so two retrains on one day
    are still told apart. ``test_crack_scoring`` checks the two agree.
    """
    global _model_id
    if _model_id is not None:
        return _model_id
    try:
        with open(_METADATA, encoding="utf-8") as handle:
            meta = json.load(handle)
        digest = hashlib.sha256(_BUNDLE.read_bytes()).hexdigest()[:8]
        _model_id = (f"{meta.get('features', 'unknown')}"
                     f"@{meta.get('trained_on', 'unknown')}+{digest}")
    except Exception as e:
        print(f"Could not work out which crack model is installed: {e}")
        _model_id = ""
    return _model_id


def severity_of_band(band: int) -> int:
    """The classification severity the model's band corresponds to."""
    return int(band) + BAND_OFFSET


def severity_of_note(note: str) -> int | None:
    """What the operator chose, as a severity. None for anything else.

    Nothing is guessed at: a note the five categories do not contain is a
    sample nobody classified, or an old free text one, and either way there is
    no distance to measure.
    """
    chosen = str(note or "").strip()
    if chosen not in CATEGORIES:
        return None
    return CATEGORIES.index(chosen) + BAND_OFFSET


def name_of_band(band: int) -> str:
    """The classification the model's band is called, in the plant's words."""
    if band is None or not 0 <= int(band) < len(CATEGORIES):
        return ""
    return CATEGORIES[int(band)]


def distance(band: int, note: str) -> int | None:
    """How many classifications apart the model and the operator are.

    None where there is nothing to compare, which is not the same as agreeing.
    Signed: positive means the model reads the sample as worse than the
    operator did.
    """
    severity = severity_of_note(note)
    if band is None or int(band) < 0 or not severity:
        return None
    return severity_of_band(band) - severity


def flagged(band: int, note: str) -> bool:
    """Whether the two are far enough apart to be worth somebody's attention."""
    apart = distance(band, note)
    return apart is not None and abs(apart) >= FLAG_DISTANCE


def warm_up() -> bool:
    """Build the model and keep it, so the first real score does not have to.

    Eight of the twelve seconds a first score costs are DINOv2 being
    assembled and its weights read off disk. The model caches at module level
    and lives as long as the process, so doing it once while somebody is still
    opening a tab costs nothing and is never paid again.

    Holds the same lock as scoring, so a panel opened during the warm up waits
    for it rather than building a second copy.

    Safe to call from a plain thread: it touches no Qt and returns False
    rather than raising if the model is not installed.
    """
    try:
        import numpy as np

        from src.data_access.sem_edx.crack_model import embed, model_info
    except Exception as e:
        print(f"The crack model could not be loaded: {e}")
        return False

    with _lock:
        try:
            model_info()
            # One blank tile through it, which is what actually builds the
            # network rather than only naming it.
            embed(np.zeros((1, 512, 512), dtype=np.uint8))
        except Exception as e:
            print(f"The crack model could not be warmed up: {e}")
            return False
    return True


def score_sample(paths, on_stage=None) -> SampleScore:
    """Score every frame of one sample. Never raises.

    ``on_stage(stage, at, total)`` is called as each step of each capture
    begins, for a window that would otherwise show five seconds of nothing.
    It is called from whatever thread this runs on.

    A panel waiting on this cannot show a traceback, and a model that cannot
    read a file is not a reason to lose the window the operator opened.
    """
    files = [str(path) for path in (paths or []) if str(path).strip()]
    if not files:
        return SampleScore(error="No image for this sample.")

    def say(stage: str, at: int) -> None:
        if callable(on_stage):
            on_stage(stage, at, len(files))

    try:
        from src.data_access.sem_edx.crack_model import (
            band_of, embed, model_info, prepare, score_features,
        )
    except Exception as e:
        return SampleScore(error=f"The crack model is not installed: {e}")

    frames: list[FrameScore] = []
    notes: list[str] = []
    with _lock:
        try:
            model_id = str(model_info().get("model_id") or "")
        except Exception:
            model_id = ""
        for at, path in enumerate(files, start=1):
            try:
                # THE SAME CHAIN score_image RUNS, step by step, so the number
                # is identical and the window can say which step it is on. The
                # band index comes off the score alone, so the names handed to
                # band_of only label it; ours are the plant's own.
                say(STAGE_PREPARING, at)
                tiles, note = prepare(path)
                say(STAGE_SCORING, at)
                value = round(float(score_features(embed(tiles))), 4)
                band, name = band_of(value, CATEGORIES)
            except OSError as e:
                # A cloud only file that Windows would not fetch looks exactly
                # like this, after a minute of waiting.
                notes.append(f"{Path(path).name} could not be read: {e}")
                continue
            except Exception as e:
                notes.append(f"{Path(path).name} could not be scored: {e}")
                continue
            note = str(note or "")
            if note:
                notes.append(f"{Path(path).name}: {note}")
            frames.append(FrameScore(path=path, score=value, band=int(band),
                                     band_name=str(name), note=note))

    if not frames:
        return SampleScore(error=notes[0] if notes else "Nothing could be scored.",
                           notes=tuple(notes), model_id=model_id)
    return SampleScore(frames=tuple(frames), model_id=model_id,
                       notes=tuple(notes))
