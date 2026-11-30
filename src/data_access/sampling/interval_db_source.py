"""Each vat's sampling interval, read from and written to the database.

    reads   qc_requests.vw_vat_sampling_interval
    writes  qc_requests.usp_vat_interval_set

FEATURE BY PRESENCE. A database that has not had the qc_requests migrations run
on it has neither object, and the application still opens: the intervals read
as empty, every vat shows the default, and a change says it could not be saved
rather than appearing to work. That matters more here than elsewhere, because
the schema is shared with another application and the two are not deployed
together.
"""

from __future__ import annotations

from src.data_access.sampling.interval_history import BY_PERSON, IntervalChange

SCHEMA = "qc_requests"


def load_intervals(session) -> dict[str, int]:
    """``{vat: electrodes between samples}``, empty where nothing is set yet."""
    try:
        rows = session.rows(
            f"SELECT [vat], [electrodes_between] "
            f"FROM [{SCHEMA}].[vw_vat_sampling_interval]")
    except Exception as e:
        print(f"Could not read the sampling intervals: {e}")
        return {}

    intervals: dict[str, int] = {}
    for row in rows:
        vat = str(row.get("vat") or "").strip()
        try:
            if vat:
                intervals[vat] = int(row.get("electrodes_between"))
        except (TypeError, ValueError):
            continue
    return intervals


def load_auto(session) -> dict[str, bool]:
    """``{vat: whether the adaptive method may move it}``.

    Empty on a database without 017, which reads as every vat hand set. That
    is the same answer the application gave while this was held in memory, so
    an older database costs the setting, not the tab.
    """
    try:
        rows = session.rows(
            f"SELECT [vat], [adjusts_automatically] "
            f"FROM [{SCHEMA}].[vw_vat_sampling_interval]")
    except Exception as e:
        print(f"Could not read which vats adjust themselves: {e}")
        return {}

    automatic: dict[str, bool] = {}
    for row in rows:
        vat = str(row.get("vat") or "").strip()
        if vat:
            automatic[vat] = bool(row.get("adjusts_automatically"))
    return automatic


def set_auto(session, vat: str, on: bool) -> bool:
    """Let one vat adjust itself, or stop it. False when it was not written.

    False rather than an exception, like the interval beside it: this is a
    switch on a card, and the tab says so on screen and redraws from what the
    database still holds.
    """
    try:
        session.call(f"[{SCHEMA}].[usp_vat_auto_set]",
                     vat=str(vat).strip(), on=1 if on else 0)
        return True
    except Exception as e:
        print(f"Could not change whether vat {vat} adjusts itself: {e}")
        return False


def load_history(session) -> dict[str, tuple]:
    """``{vat: the changes to its interval, oldest first}``.

    Empty on a database without 019, and then the tab draws no rate line at
    all. That is the honest answer: before this table there was no record of
    what the interval had been, only of what it is.
    """
    try:
        rows = session.rows(
            f"SELECT [vat], [electrodes_between], [changed_at_utc], [set_by], "
            f"[at_electrode] FROM [{SCHEMA}].[vw_vat_sampling_interval_log] "
            f"ORDER BY [id]")
    except Exception as e:
        print(f"Could not read what the sampling intervals have been: {e}")
        return {}

    history: dict[str, list] = {}
    for row in rows:
        vat = str(row.get("vat") or "").strip()
        try:
            interval = int(row.get("electrodes_between"))
        except (TypeError, ValueError):
            continue
        if not vat:
            continue
        history.setdefault(vat, []).append(IntervalChange(
            vat=vat, interval=interval,
            changed_at=str(row.get("changed_at_utc") or ""),
            set_by=str(row.get("set_by") or "").strip(),
            electrode=str(row.get("at_electrode") or "").strip()))
    return {vat: tuple(changes) for vat, changes in history.items()}


def set_interval(session, vat: str, electrodes_between: int,
                 set_by: str = BY_PERSON) -> bool:
    """Record one vat's interval. False when it could not be written.

    ``set_by`` says whether a person or the adaptive rule moved it, which is
    the first thing anybody asks of a rate that changed. The procedure records
    the change itself, so there is no way to set an interval without it being
    written down.

    False rather than an exception: the tab has a spin box, and an operator
    turning it is not a place to put a traceback. The caller says so on screen
    and leaves the figure as the database still has it.
    """
    procedure = f"[{SCHEMA}].[usp_vat_interval_set]"
    named = {"vat": str(vat).strip(),
             "electrodes_between": int(electrodes_between)}
    try:
        session.call(procedure, **named, set_by=str(set_by or BY_PERSON))
        return True
    except Exception as e:
        # FEATURE BY PRESENCE, and this one is not optional: before 019 the
        # procedure has no @set_by and refuses the call outright, which would
        # take the plant's interval with it. The figure matters, the note
        # about who set it does not, so it is sent again without.
        try:
            session.call(procedure, **named)
            return True
        except Exception:
            pass
        print(f"Could not save the interval for vat {vat}: {e}")
        return False
