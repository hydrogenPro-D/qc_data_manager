"""The real plant's electrodes, for a test build to draw its history from.

The adaptive tab is a picture of what QC has been finding lately. On a test
database that is a picture of invented verdicts, which answers nothing about
whether the picture works. This opens a SECOND connection, to the production
database, and reads the same electrode frame from it.

READ ONLY, and separately so: the app goes on writing wherever it was pointed,
and this one only ever calls the two reads below. Turn it off with
``sampling.preview_production_history`` in config.json, which is what a build
that already runs on production wants.

Both halves are pointed at the one database. The electrode list and the
verdicts have to be the same plant's, or the sequence is two systems mixed.
"""

from __future__ import annotations

import pandas as pd

from src.data_access import app_config


def load() -> pd.DataFrame | None:
    """Production's processed electrode frame, or None if it is not to be had.

    None rather than an exception: this is a view of somebody else's database
    for the sake of a picture, and a tab that cannot have it falls back to the
    frame it was given.
    """
    if not app_config.preview_production_history():
        return None
    database = app_config.production_database()
    if not database:
        return None
    from src.data_access.backend import build_backend

    backend = None
    try:
        backend = build_backend(database=database, plant_database=database)
        # Vats first: the tab is per vat, so a frame without them is one
        # meaningless group rather than a partial answer.
        backend.load_vats()
        return backend.get_metadata()
    except Exception as e:
        print(f"Could not read the production history: {e}")
        return None
    finally:
        if backend is not None:
            try:
                backend.close()
            except Exception:
                pass
