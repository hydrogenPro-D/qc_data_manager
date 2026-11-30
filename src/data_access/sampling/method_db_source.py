"""Which method decides the sampling interval, read from and written to the DB.

    reads   qc_requests.vw_sampling_method
    writes  qc_requests.usp_sampling_method_set

IT HAS TO BE IN THE DATABASE. Both methods write the same column, so exactly
one of them is in charge at a time, and that is a decision about QC rather than
about whoever is sitting at a machine. Held in the application it was lost at
every restart; held in config.json it would be replaced by the next installer,
which is the worse of the two.

FEATURE BY PRESENCE, like the switch and the intervals. A database without
migration 018 has neither object and the read answers with the statistical
method, which is how the plant ran before any of this existed.
"""

from __future__ import annotations

SCHEMA = "qc_requests"
ADAPTIVE, STATISTICAL = "adaptive", "statistical"
KNOWN = (ADAPTIVE, STATISTICAL)


def load_method(session) -> str:
    """Which method is in charge, or the statistical one where none is stored.

    A name nobody recognises reads as the statistical method too: the other
    answer hands an unreadable row the power to move the plant's sampling rate.
    """
    try:
        rows = session.rows(
            f"SELECT [method] FROM [{SCHEMA}].[vw_sampling_method]")
    except Exception as e:
        print(f"Could not read which sampling method decides: {e}")
        return STATISTICAL
    for row in rows:
        method = str(row.get("method") or "").strip().lower()
        return method if method in KNOWN else STATISTICAL
    return STATISTICAL


def set_method(session, method: str) -> bool:
    """Hand the interval to one method. False when it could not be written."""
    chosen = str(method or "").strip().lower()
    if chosen not in KNOWN:
        print(f"Not a sampling method: {method}")
        return False
    try:
        session.call(f"[{SCHEMA}].[usp_sampling_method_set]", method=chosen)
        return True
    except Exception as e:
        print(f"Could not change the sampling method: {e}")
        return False
