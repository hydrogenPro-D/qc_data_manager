"""Prove the scoring chain still works after a deploy, upgrade or copy.

    python selftest.py          check
    python selftest.py --record rewrite the expected numbers (see below)

Exits 0 if everything matches, 1 if not, so CI or a container healthcheck
can just run it.

WHAT IT ACTUALLY CATCHES, and why it is built this way:

The dangerous failure here is not a crash - it is the chain quietly changing
and still returning a plausible-looking number. A wrong CLAHE grid, a tile
grid of 16 instead of 20, a scikit-learn upgrade that unpickles the ridge
slightly differently: every one of those produces confident, wrong scores
that no exception will tell you about.

So the test builds a frame from a FIXED random seed rather than shipping an
image. Nothing to lose, nothing that could be swapped, byte-identical input
on any machine. The chain then has to reproduce:

    the cropped height, exactly          preprocessing shape
    20 tiles of 512x512, exactly         tiling
    1,152 embedding dimensions, exactly  the model and its pooling
    a score, within TOLERANCE            everything end to end

The shape checks are exact because they can be. The score is not: fp16 on a
GPU and fp32 on a CPU disagree in the third decimal, so the same build gives
slightly different numbers on different hardware. TOLERANCE is set to
swallow that and nothing more - a real preprocessing change moves the score
by far more than 0.02.

The expected score is therefore NOT ground truth about cracking. The
synthetic frame is noise; its score is meaningless as a measurement. It is a
fingerprint of the pipeline, and that is all it is for.

--record rewrites it, and is correct to use ONLY after a deliberate
retrain. Running it to make a red test go green destroys the test's entire
purpose - if it fails unexpectedly, find out why first.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import predict as pr               # noqa: E402

EXPECTED_FILE = HERE / "selftest_expected.json"
SEED = 20261127
EXPECTED_SHAPE = (1920, 2560)       # height, width of a raw frame
# Measured, not guessed. Scoring the same reference frame on this GPU in
# fp16 and on the CPU in fp32 moves the checkpoints below by 0.0014. The
# smallest preprocessing error worth catching - a CLAHE cell grid of 6
# instead of 4 - moves them by 0.0192. 0.005 sits in that gap with roughly
# 3x clearance either side.
#
# This was 0.02 at first, picked by taste, and it let a wrong CLAHE grid and
# three wrong clip limits pass silently. Hence the measuring.
TOLERANCE = 0.005


def reference_frame():
    """A deterministic stand-in for a microscope frame.

    Not plain noise. CLAHE equalises LOCAL contrast, so a frame of uniform
    noise is almost unchanged by it and a wrong cell grid or clip limit
    slips through the fingerprint unnoticed - measured, that is exactly what
    happened with a first version of this frame. What CLAHE reacts to is
    structure at different scales, so this frame has it deliberately:

        a strong illumination ramp      what CLAHE exists to remove, and the
                                        thing a wrong cell grid mishandles
        broad bright and dark blobs     mid-scale structure, so the grid size
                                        changes which pixels share a cell
        thin dark lines                 crack-like, the feature of interest
        fine grain                      sensor noise, what the clip limit
                                        decides how far to amplify

    Plus the 118 px black banner with a text line, which the chain has to
    find and remove.
    """
    rng = np.random.default_rng(SEED)
    height, width = EXPECTED_SHAPE
    rows, columns = np.mgrid[0:height, 0:width]

    # illumination ramp, corner to corner - the drift CLAHE is there to kill
    frame = 40.0 + 150.0 * (columns / width) * 0.7 + 60.0 * (rows / height)

    # broad blobs, so neighbouring CLAHE cells see different distributions
    for _ in range(14):
        centre_row = rng.integers(0, height)
        centre_column = rng.integers(0, width)
        radius = rng.integers(150, 420)
        amplitude = rng.normal(0, 45)
        near = (((rows - centre_row) ** 2 + (columns - centre_column) ** 2)
                < radius ** 2)
        frame += near * amplitude

    # crack-like thin dark lines
    for _ in range(9):
        row = rng.integers(60, height - 60)
        column = rng.integers(60, width - 500)
        length = rng.integers(200, 460)
        thickness = rng.integers(2, 5)
        frame[row:row + thickness, column:column + length] -= 70

    frame += rng.normal(0, 10, size=frame.shape)          # fine grain
    frame = np.clip(frame, 0, 255).astype(np.uint8)
    frame[-pr.BANNER_PX:] = 0                             # the banner
    frame[-60:-50, 40:400] = 255                          # its text line
    return frame


def probe(features):
    """One number that moves if ANY of the 1,152 dimensions moves.

    A mean is a poor fingerprint: it averages opposite drifts away, so a
    preprocessing change can shift half the dimensions up and half down and
    leave it untouched. Projecting onto fixed random weights cannot cancel
    like that - the odds of a real change landing in this vector's null
    space are negligible.
    """
    weights = np.random.default_rng(SEED).normal(size=features.shape[0])
    return float(features @ weights / np.sqrt(features.shape[0]))


def measure():
    """Run the chain on the reference frame and report every checkpoint.

    The reported score is the RAW ridge output, before the clip to 0-1. The
    synthetic frame is noise, so the clipped score is 0.0, and 0.0 is a
    useless fingerprint - the raw value could drift by half the scale and
    still clip to zero. The raw number moves as soon as anything upstream
    does.

    The embedding's own mean and std are checked too, which is the most
    sensitive thing available: they change if the crop, the CLAHE, the tile
    grid, the resize or DINOv2's weights change, and they change before the
    ridge has a chance to average anything away.
    """
    frame = reference_frame()
    cropped, note = pr.crop_banner(frame)
    tiles, _ = pr.prepare(frame)
    features = pr.embed(tiles)
    raw = float(pr.bundle()["model"].predict(
        np.asarray(features, dtype=float)[None, :])[0])
    return {"cropped_shape": list(cropped.shape),
            "crop_note": note,
            "n_tiles": int(tiles.shape[0]),
            "tile_shape": list(tiles.shape[1:]),
            "n_features": int(features.shape[0]),
            "features_mean": round(float(features.mean()), 4),
            "features_std": round(float(features.std()), 4),
            "features_probe": round(probe(features), 4),
            "raw_score": round(raw, 4),
            "score": round(pr.score_features(features), 4),
            "model_id": pr.model_info()["model_id"]}


def main():
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--record", action="store_true",
                     help="rewrite the expected numbers - only after a "
                          "deliberate retrain")
    args = ask.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    got = measure()
    if args.record:
        EXPECTED_FILE.write_text(json.dumps(got, indent=2), encoding="utf-8")
        print(f"recorded -> {EXPECTED_FILE}")
        print(json.dumps(got, indent=2))
        return 0
    if not EXPECTED_FILE.exists():
        print(f"no {EXPECTED_FILE.name} - run with --record once first")
        return 1

    want = json.loads(EXPECTED_FILE.read_text(encoding="utf-8"))
    exact = ("cropped_shape", "n_tiles", "tile_shape", "n_features")
    close = ("features_mean", "features_std", "features_probe",
             "raw_score")
    problems = []
    for key in exact:
        if got[key] != want[key]:
            problems.append(f"{key}: expected {want[key]}, got {got[key]}")
    for key in close:
        drift = abs(got[key] - want[key])
        if drift > TOLERANCE:
            problems.append(f"{key}: expected {want[key]} +/- {TOLERANCE}, "
                            f"got {got[key]} (off by {drift:.4f})")
    if got["model_id"] != want["model_id"]:
        # not a failure on its own - a retrain is allowed to change this -
        # but it explains a score that moved, so it is always reported
        print(f"note: model changed, {want['model_id']} -> {got['model_id']}")

    for key in exact:
        print(f"  {key:<16} {got[key]}")
    for key in close:
        print(f"  {key:<16} {got[key]}  (expected {want[key]}, off by "
              f"{abs(got[key] - want[key]):.4f})")
    print(f"  {'score':<16} {got['score']}  (clipped to 0-1)")

    if problems:
        print("\nFAILED")
        for line in problems:
            print(f"  - {line}")
        return 1
    print("\nOK - the chain reproduces the recorded fingerprint")
    return 0


if __name__ == "__main__":
    sys.exit(main())
