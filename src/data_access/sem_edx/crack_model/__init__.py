"""SEM crack scoring: a raw microscope .tif in, a number from 0 to 1 out.

Drop this folder into a project under whatever name suits it and import from
the package:

    from crack_model import score_image, model_info

    result = score_image("frame.tif")
    # {'score': 0.9774, 'band': 4, 'band_name': 'Cracked', 'tiles': 20,
    #  'note': '', 'model_id': 'dino_small@2026-11-26+a1b2c3d4'}

Log `model_id` next to every score you keep. See README.md.
"""
from .predict import (BUNDLE, band_of, clahe_g4, crop_banner, detect_banner,
                      embed, model_info, prepare, score_features, score_image,
                      tile_corners)

__all__ = ["score_image", "model_info", "prepare", "embed", "score_features",
           "band_of", "crop_banner", "detect_banner", "clahe_g4",
           "tile_corners", "BUNDLE"]
