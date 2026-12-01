# SEM crack score

Scores one SEM frame of nickel-foam coating from **0.0 (clean) to 1.0 (cracked)**.

## Ship the whole folder

    predict.py                the chain; no other project file is needed
    weights/                  DINOv2's weights, 85 MB - see below
    crack_score.joblib        the trained ridge (40 KB)
    crack_score.json          same metadata, readable without joblib
    __init__.py               makes it importable as a package
    selftest.py               proves the chain still works after a deploy
    selftest_expected.json    the fingerprint selftest.py checks against

Rename the folder to whatever the app should import it as - `model` is a bad
package name. These examples assume `crack_model`.

## Use

```python
from crack_model import score_image, model_info

score_image("frame.tif")
# {'file': 'frame.tif', 'score': 0.9774, 'band': 4, 'band_name': 'Cracked',
#  'tiles': 20, 'note': '', 'model_id': 'dino_small@2026-11-26+77f0de0c'}
```

Stages are separately callable:

```python
tiles, note = prepare("frame.tif")   # (20, 512, 512) uint8 - crop, CLAHE, tile
features = embed(tiles)              # 1152 floats - DINOv2 + pooling
score = score_features(features)     # 0.0 - 1.0
```

CLI: `python predict.py a.tif b.tif [--json] [--version]`

## Input

Raw `.tif` straight off the microscope, **banner still attached**. x100 zoom,
2560x1920, 8-bit greyscale. Do not pre-crop, pre-stretch or JPEG it - the
model was trained on a fixed pipeline and `predict.py` reproduces it exactly.

Anything else is still scored, with a reason in `note`. **A non-empty `note`
means the score is off-distribution - surface it, don't swallow it.**

## Output

| band | range | meaning |
|---|---|---|
| 0 | 0.0 - 0.2 | Fine |
| 1 | 0.2 - 0.4 | Few micro cracks |
| 2 | 0.4 - 0.6 | Microcracks |
| 3 | 0.6 - 0.8 | Less cracked |
| 4 | 0.8 - 1.0 | Cracked |

Deterministic: the same file always gives the same number.

**Store `model_id` with every score you keep.** It is
`features@train_date+digest_of_the_model_file`, so a retrain always produces a
different one. Without it, this month's scores cannot be compared with last
month's and a bad model cannot be traced. `model_info()` returns it with the
training metrics; `predict.py --version` prints the same thing.

## Accuracy

Held-out, grouped by electrode, against operator verdicts (n=2,255 frames):

    rank correlation per electrode   0.823
    AUC cracked vs fine              0.984
    within one band                  0.957
    exact band                       0.522

**These are agreement with human graders, not correctness** - the model was
trained on their verdicts, and those verdicts are noisy in both directions.
Treat it as a consistent second opinion, not ground truth.

Known failure: **an out-of-focus frame scores low.** No sharp ridges, so it
reads as clean. Nothing in here detects blur - if your app can, gate on it.

## Multiple frames per electrode

An electrode usually has 2-3 frames from *different* spots, not repeat shots,
so they legitimately differ. The batch pipeline takes the **max** (one bad
corner means a bad electrode) and flags a human when the frames disagree by
more than 0.20. Do the same, or decide deliberately not to.

## Check it works

    python selftest.py          # exits 0 if fine, 1 if not

Run this after any deploy, container build or dependency upgrade. It scores a
frame built from a fixed random seed - nothing to ship, byte-identical on
every machine - and checks the crop height, tile count, embedding width and
three numeric fingerprints against recorded values.

It exists because the dangerous failure here is not a crash: it is the chain
quietly changing and still returning a plausible number. It was measured
against deliberate faults, and catches a wrong CLAHE grid, a wrong clip
limit, a crop 20 px out, and a skipped CLAHE - while passing on the fp16 GPU
vs fp32 CPU difference.

`--record` rewrites the fingerprint. Correct **only** after a deliberate
retrain. Running it to turn a red test green destroys the point of the test.

## Requirements

    numpy  pillow  scikit-image  torch  timm  joblib  scikit-learn

Built and tested on Python 3.14.6, torch 2.11.0+cu128, scikit-learn 1.9.1,
timm 1.0.31. **Keep scikit-learn on 1.9.x** - the `.joblib` is a pickle and a
major-version jump can refuse to load it or load it wrong.

CUDA is used when available, CPU otherwise (slower, same numbers to ~0.001).

**No download, no network, no Hugging Face account.** There are two trained
things here and they are different sizes:

    crack_score.joblib                      40 KB   the ridge, trained by us
    weights/dinov2_vit_small.safetensors    85 MB   DINOv2, trained by Meta

Both ship in this folder. `timm` builds the architecture from its own
registry and the weights are read from the local file, so an install needs
no internet. Verified: with `HF_HOME` pointed at an empty directory and
`HF_HUB_OFFLINE=1`, the scores are identical and nothing is written to the
cache. `model_info()["weights"]` reports `bundled` or `hugging face hub` so
you can tell which one a machine used.

If `weights/` is missing, it falls back to downloading from the hub - a dev
box without the big file still works.

**85 MB does not belong in plain git.** Use Git LFS, or attach the folder to
your release artifact and keep `weights/` in `.gitignore`.

## Performance

`dino()` and `bundle()` cache on first use, so **load once and keep the
process alive.** Per-image cost after that is the DINOv2 forward pass over 20
tiles. Pass several files to one call rather than spawning per file.

Not thread-safe by default - the module-level cache and the torch model are
shared. One worker per process, or guard with a lock.

## Retraining

Lives in `sem-classification/`, not here:

    embed_dinov2.py                        frames -> embeddings
    score_all.py --features dino_small     trains and writes crack_score.joblib

Then re-run `selftest.py --record`, and keep the old `model_id` on record
against the scores it produced.

The preprocessing constants in `predict.py` (`BANNER_PX`, `CLAHE_CLIP`,
`CLAHE_GRID`, `TILE`, `RESIZE`) are **copies** of the ETL pipeline's. If the
pipeline is retuned, change them here too or the scores silently drift -
`selftest.py` is what tells you it happened.
