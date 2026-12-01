"""Score a single SEM .tif from 0 to 1, straight from the raw file.

    ./.venv/Scripts/python.exe sem-classification/model/predict.py frame.tif
    ./.venv/Scripts/python.exe sem-classification/model/predict.py a.tif b.tif

The whole chain, which has to match how the model was trained EXACTLY or the
number is meaningless:

    crop_banner   2560x1920 -> 2560x1802   cut the instrument strip
    clahe_g4      contrast equalised, clip 0.03, 4x4 cell grid
    tiles         20 non-overlapping 512 px squares (5 across, 4 down)
    embed         DINOv2 ViT-S per tile -> 384 numbers, pooled to 1,152
    score         ridge regression -> one number, 0 to 1

As functions, if you would rather call it than shell out:

    from predict import prepare, embed, score_features, score_image
    score_image(Path("frame.tif"))            -> dict with score and band
    embed(prepare("frame.tif")[0])            -> the 1,152 numbers
    score_features(features)                  -> the score

WHY THE PREPROCESSING IS DUPLICATED HERE rather than imported from ETL/:
that folder is kept as runnable batch steps over the whole dataset and
nothing else, by request. The constants below are copies, and they are the
first thing to check if scores ever stop looking right - CLAHE_CLIP, GRID
and TILE in particular must equal what ETL/step_3_normalise.py and
embed_dinov2.py used.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import joblib
import numpy as np
import torch
from PIL import Image
from skimage.exposure import equalize_adapthist

HERE = Path(__file__).resolve().parent
BUNDLE = HERE / "crack_score.joblib"

# ------------------------------------------- must match training, see above
BANNER_PX = 118           # ETL/step_1_crop_banner.py
MEDIAN_FLOOR = 3          # a row brighter than this is foam, not banner
EXPECTED = (2560, 1920)   # width, height of every frame sampled
CLAHE_CLIP = 0.03         # ETL/step_3_normalise.py
CLAHE_GRID = 4            # the g4 dataset
TILE = 512                # embed_dinov2.py
RESIZE = 518              # what DINOv2 wants: 37 patches of 14
TOP_K = 4
DINO_MODEL = "vit_small_patch14_dinov2.lvd142m"
# Shipped weights. Present: loaded from disk, no network, no Hugging Face
# cache, nothing for a colleague to download. Absent: fetched from the hub
# as before, so a dev box without the big file still works.
DINO_WEIGHTS = HERE / "weights" / "dinov2_vit_small.safetensors"
MEAN = torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1)   # ImageNet
STD = torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1)
# --------------------------------------------------------------------------

_cache = {}


# ----------------------------------------------------------------- step 1
def detect_banner(frame):
    """How many rows at the bottom are instrument banner, from the image.

    A banner row is pure black with sparse bright text, so its MEDIAN is
    near zero while a foam row's never is. Row mean and std do not work -
    the text line itself has a high std, so a std-based scan stops about
    30 px early and leaves the text in frame.
    """
    height = frame.shape[0]
    middle = np.median(frame, axis=1)
    cut = height
    for row in range(height - 1, 0, -1):
        if middle[row] > MEDIAN_FLOOR:
            break
        cut = row
    return height - cut


def crop_banner(frame):
    """Cut the banner off. Returns (cropped, note).

    The note is empty for an ordinary frame and says what was odd otherwise.
    An odd frame is still scored rather than refused - a number with a
    warning beside it is more use than no number - but the warning matters,
    because a frame that is not 2560x1802 does not tile into the 20 squares
    the model was trained on.
    """
    height, width = frame.shape
    found = detect_banner(frame)
    if found <= 0 or found >= height:
        raise ValueError(f"nonsense banner of {found} px")
    if (width, height) != EXPECTED:
        return frame[:-found], (f"unexpected frame {width}x{height}, cropped "
                                f"at its own detected {found} px")
    if found > BANNER_PX:
        # cropping to the standard 1802 would leave instrument text in frame
        return frame[:-found], (f"banner {found} px > the usual {BANNER_PX}, "
                                f"cropped at the detected row")
    note = "" if found == BANNER_PX else (f"banner {found} px < the usual "
                                          f"{BANNER_PX}, so a few rows of "
                                          f"foam went with it")
    return frame[:height - BANNER_PX], note


# ----------------------------------------------------------------- step 3
def clahe_g4(frame, clip_limit=CLAHE_CLIP, grid=CLAHE_GRID):
    """Contrast equalised locally, so session brightness drift stops being a
    feature the model can read.

    No strut mask is applied to the pixels, deliberately: blanking the
    background leaves a hard edge round every strut, and a hard edge reads
    as a crack.
    """
    out = equalize_adapthist(frame,
                             kernel_size=(frame.shape[0] // grid,
                                          frame.shape[1] // grid),
                             clip_limit=clip_limit)
    return (out * 255).astype(np.uint8)


# ----------------------------------------------------------------- step 4
def tile_corners(shape, size=TILE):
    """Non-overlapping tiles, last row and column pulled flush so no strip
    of the frame goes unseen. 2560x1802 gives 5 across x 4 down = 20."""
    height, width = shape
    tops = list(range(0, max(1, height - size + 1), size))
    lefts = list(range(0, max(1, width - size + 1), size))
    if tops and tops[-1] + size < height:
        tops.append(height - size)
    if lefts and lefts[-1] + size < width:
        lefts.append(width - size)
    return [(t, l) for t in tops for l in lefts]


def prepare(source):
    """Raw .tif path (or a uint8 array) -> (tiles, note).

    Tiles come back as 20 x 512 x 512 uint8, ready for embed().
    """
    if isinstance(source, np.ndarray):
        frame = source
    else:
        with Image.open(source) as handle:
            handle.load()
            frame = np.asarray(handle.convert("L"), dtype=np.uint8)
    cropped, note = crop_banner(frame)
    equalised = clahe_g4(cropped)
    corners = tile_corners(equalised.shape)
    tiles = np.stack([equalised[top:top + TILE, left:left + TILE]
                      for top, left in corners])
    if len(tiles) != 20:
        note = "; ".join(filter(None, [
            f"{len(tiles)} tiles, not the 20 the model was trained on", note]))
    return tiles, note


# ----------------------------------------------------------------- step 5
def dino():
    """The frozen DINOv2, loaded once per process.

    Prefers the weights shipped in weights/ so an install needs no network
    and no Hugging Face account. timm still builds the architecture from its
    own registry - only the 85 MB of weights come from the local file.
    """
    if "dino" not in _cache:
        import timm
        device = "cuda" if torch.cuda.is_available() else "cpu"
        if DINO_WEIGHTS.exists():
            model = timm.create_model(
                DINO_MODEL, pretrained=True, num_classes=0,
                pretrained_cfg_overlay={"file": str(DINO_WEIGHTS)})
        else:
            model = timm.create_model(DINO_MODEL, pretrained=True,
                                      num_classes=0)
        model.eval().to(device)
        if device == "cuda":
            model = model.half()
        _cache["dino"] = (model, device)
    return _cache["dino"]


def embed(tiles):
    """20 tiles -> the 1,152 numbers the scorer reads.

    384 dims per tile, pooled three ways and laid end to end:

        mean    what the coating generally looks like
        max     the worst tile anywhere - cracking is local, and a mean over
                20 tiles dilutes one wrecked corner into nothing
        top-4   the mean of the 4 worst tiles: max, with some resistance to
                a single odd tile

    Pooling is per dimension - column 1 only ever meets column 1.
    """
    model, device = dino()
    batch = torch.from_numpy(np.ascontiguousarray(tiles)).to(device)
    batch = batch.unsqueeze(1).repeat(1, 3, 1, 1).float() / 255.0
    batch = torch.nn.functional.interpolate(batch, size=(RESIZE, RESIZE),
                                            mode="bilinear",
                                            align_corners=False)
    batch = (batch - MEAN.to(device)) / STD.to(device)
    if device == "cuda":
        batch = batch.half()
    with torch.inference_mode():
        features = model(batch).float()                   # tiles x 384
    top_k = min(TOP_K, features.shape[0])
    top = features.topk(top_k, dim=0).values.mean(dim=0)
    pooled = torch.cat([features.mean(dim=0),
                        features.max(dim=0).values,
                        top])
    return pooled.cpu().numpy().astype(np.float32)


# -------------------------------------------------------------- the score
def bundle():
    """The trained ridge regression, loaded once per process."""
    if "bundle" not in _cache:
        if not BUNDLE.exists():
            raise SystemExit(f"no model at {BUNDLE} - run "
                             f"score_all.py --features dino_small first")
        blob = joblib.load(BUNDLE)
        # An identifier the app can log beside every score. The date alone
        # is not enough - two retrains on one day would be indistinguishable
        # - so the file's own digest goes in it.
        digest = hashlib.sha256(BUNDLE.read_bytes()).hexdigest()[:8]
        blob["model_id"] = (f"{blob.get('features', 'unknown')}"
                            f"@{blob.get('trained_on', 'unknown')}"
                            f"+{digest}")
        # The weights are positional. 1,152 numbers in the wrong order still
        # produce a plausible-looking score, so check rather than trust.
        expected = [f"dino_small_{i}" for i in range(1152)]
        if list(blob["columns"]) != expected:
            raise SystemExit(
                f"{BUNDLE.name} wants {len(blob['columns'])} features "
                f"({list(blob['columns'])[:3]}...), not the 1,152 plain "
                f"DINOv2 ones this script makes. Re-train it with "
                f"score_all.py --features dino_small.")
        _cache["bundle"] = blob
    return _cache["bundle"]


def model_info():
    """What produced the scores - log this next to them.

    A score with no record of which model made it cannot be compared with
    next month's, and cannot be retracted if a model turns out to be wrong.
    """
    blob = bundle()
    return {"model_id": blob["model_id"],
            "weights": ("bundled" if DINO_WEIGHTS.exists()
                        else "hugging face hub"),
            "features": blob.get("features"),
            "trained_on": blob.get("trained_on"),
            "n_labelled_frames": blob.get("n_labelled_frames"),
            "metrics_out_of_fold": blob.get("metrics_out_of_fold")}


def score_features(features):
    """The 1,152 numbers -> one score between 0 and 1."""
    blob = bundle()
    row = np.asarray(features, dtype=float)[None, :]
    return float(np.clip(float(blob["model"].predict(row)[0]), 0.0, 1.0))


def band_of(score, names):
    """0-1 -> which of the five 0.2-wide bands it lands in."""
    index = int(np.clip(int(score * 5), 0, 4))
    return index, names[index]


def score_image(source):
    """Raw .tif -> everything worth knowing about it."""
    tiles, note = prepare(source)
    score = score_features(embed(tiles))
    index, name = band_of(score, bundle()["band_names"])
    return {"file": str(source), "score": round(score, 4), "band": index,
            "band_name": name, "tiles": int(len(tiles)), "note": note,
            "model_id": bundle()["model_id"]}


def main():
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("images", nargs="+", type=Path,
                     help="raw SEM .tif files, banner still on")
    ask.add_argument("--json", action="store_true",
                     help="machine readable output")
    ask.add_argument("--version", action="store_true",
                     help="print what model is loaded and stop")
    args = ask.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.version:
        print(json.dumps(model_info(), indent=2, default=str))
        return

    results = []
    for path in args.images:
        if not path.is_file():
            results.append({"file": str(path), "error": "no such file"})
            continue
        try:
            results.append(score_image(path))
        except Exception as problem:        # one bad file must not stop the rest
            results.append({"file": str(path), "error": str(problem)})

    if args.json:
        print(json.dumps(results, indent=2))
        return
    print(f"model: {model_info()['model_id']}")
    print("")
    for row in results:
        name = Path(row["file"]).name
        if "error" in row:
            print(f"{name:<34} FAILED  {row['error']}")
            continue
        print(f"{name:<34} {row['score']:.3f}  {row['band_name']}")
        if row["note"]:
            print(f"{'':<34} note: {row['note']}")


if __name__ == "__main__":
    main()
