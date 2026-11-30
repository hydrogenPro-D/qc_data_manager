"""How old each bath is: the amp hours it has taken since it was last dumped.

    reads  qc.vw_vat_dump_latest          when each vat was last emptied
           analyser.vw_electrode_plating  the charge every electrode took

AMP HOURS, NOT DAYS. A vat that stood idle for a fortnight is not two weeks
older, it is the same bath; what wears the chemistry is the charge put through
it. The plating view records it per electrode, so the age is the sum of the
charge since the dump.

ONE DATABASE FOR BOTH HALVES. ``analyser.vw_electrode_plating`` exists only on
the production database, so the dump log is read from that same one. An age is
a fact about a physical vat and the two halves have to be the same plant's, or
the sum is two systems mixed. See ``DbManager``, which is where that connection
is picked.

READS ONLY, and slowly: the figure moves by about one electrode's charge at a
time while the band boundaries are a hundred thousand apart, so it is cached
for ``TTL_SECONDS`` rather than read on every render.

NOT A FAILURE WHEN IT IS MISSING. A vat with no dump on record has an unknown
age, which the rule treats as the most fragile band. Feature by presence: a
database without the dump log costs the age, not the tab.
"""

from __future__ import annotations

from dataclasses import dataclass

DUMP_SCHEMA, DUMP_VIEW = "qc", "vw_vat_dump_latest"
PLATING_SCHEMA, PLATING_VIEW = "analyser", "vw_electrode_plating"
# Long enough that nothing re-reads it on a refresh, short enough that a dump
# registered while the app is open is noticed within the shift.
TTL_SECONDS = 900


@dataclass(frozen=True)
class BathAge:
    """One vat's bath: when it was filled, and what has gone through it."""

    vat: str
    # The dump the age is counted from, as the view records it. Empty where
    # the vat has never been dumped on record.
    dumped: str = ""
    # None rather than nought where it could not be read, so the rule can tell
    # a fresh bath from an unknown one.
    amp_hours: float | None = None
    electrodes: int = 0


def vat_key(value) -> str:
    """``'Vat. 28'``, ``28`` and ``'28'`` all as the vat the electrodes carry.

    The dump log labels its vats and the plating view numbers them, while the
    electrode frame holds the bare number. One rule here rather than a REPLACE
    inside each query.
    """
    digits = "".join(c for c in str(value or "") if c.isdigit())
    return digits.lstrip("0") or digits


def last_dumps(session) -> dict[str, str]:
    """``{vat: when it was last dumped}``. Empty where the log cannot be read."""
    try:
        rows = session.rows(f"SELECT [vat], [last_dump] "
                            f"FROM [{DUMP_SCHEMA}].[{DUMP_VIEW}]")
    except Exception as e:
        print(f"Could not read the vat dump log: {e}")
        return {}
    out = {}
    for row in rows:
        vat = vat_key(row.get("vat"))
        dumped = row.get("last_dump")
        if vat and dumped:
            out[vat] = str(dumped)
    return out


def charge_since(session, vat: str, dumped: str) -> tuple[float | None, int]:
    """``(amp hours, electrodes)`` put through one vat since a moment.

    ``(None, 0)`` where the plating view is out of reach, which is every
    database but production's. ``(0.0, 0)`` is a real answer: a bath dumped
    before the last electrode came off it.
    """
    number = vat_key(vat)
    if not number:
        return None, 0
    sql = (f"SELECT SUM(CAST([ah] AS bigint)) AS amp_hours, COUNT(*) AS made "
           f"FROM [{PLATING_SCHEMA}].[{PLATING_VIEW}] "
           f"WHERE [vat] = ? AND [finished_at] >= ?")
    try:
        rows = session.rows(sql, (int(number), str(dumped)))
    except Exception as e:
        print(f"Could not read vat {vat}'s charge since its dump: {e}")
        return None, 0
    for row in rows:
        charge = row.get("amp_hours")
        made = row.get("made") or 0
        # NULL from SUM over no rows, which is a bath nothing has run through.
        return (0.0 if charge is None else float(charge)), int(made)
    return 0.0, 0


def read(session, vats=()) -> dict[str, BathAge]:
    """``{vat: BathAge}`` for the vats asked about, or for every vat with a dump.

    A vat with no dump on record is left out: there is nothing to count from,
    and an absent age is what the rule reads as unknown.
    """
    dumps = last_dumps(session)
    wanted = [vat_key(vat) for vat in vats] if vats else list(dumps)
    out = {}
    for vat in wanted:
        dumped = dumps.get(vat)
        if not dumped:
            continue
        charge, made = charge_since(session, vat, dumped)
        out[vat] = BathAge(vat=vat, dumped=dumped, amp_hours=charge,
                           electrodes=made)
    return out
