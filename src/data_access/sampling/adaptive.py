"""The adaptive sampling rule: the interval one vat has earned.

    the verdicts since the last dump ──► the interval to test at next

A LADDER, NOT A FORMULA. The interval only ever sits on one of a few rungs
between a floor of 1 in 8 and the ceiling the bath's age allows. Every passing
test moves it one rung up; a failure drops it several at once. Tighten fast,
release slowly, which is the whole of the method in four words.

THE AGE SETS THE CEILING AND THE PACE. A bath is fragile when it is new,
dependable in the middle of its life and fragile again when it is worn out, so
the ceiling and the speed of the climb come from how many amp hours it has
taken since it was last dumped. See ``bath_age``.

THE MEMORY IS WHAT MAKES IT CAREFUL. The rung is chosen by how many of the last
few tests failed, not by whether the last one did. Reacting to a single failure
is worth nothing here, because the application already walks +-3 out of every
failure it finds looking for the end of the bad stretch, and that walk is close
to half of all the testing the plant does. Two failures close together mean the
bath is in trouble; one means a bad electrode was found, which is the system
working.

NO STATE IS KEPT. The interval is REPLAYED from the verdicts every time, from
the floor the dump put it on, so it is a pure function of what is recorded. Two
machines reading the same history arrive at the same number, and nothing drifts
because somebody's app was closed when a verdict landed.

ONLY TESTED VERDICTS COUNT, and never the probes a failure asked for. See
``recent``, which is where that line is drawn.

Pure. No Qt, no database, no clock.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from src.data_access.sampling.recent import TESTED_BAD, TESTED_GOOD

# What the plant settled on, and what the code falls back to if config.json
# says nothing. The floor is where a dumped vat starts; the bands are in age
# order and the last one has no upper limit.
DEFAULT_FLOOR = 8
DEFAULT_MEMORY = 8
DEFAULT_BANDS = (
    # name, amp hours up to, ceiling, release, failures to the floor
    ("new", 100_000, 20, 1.2, 2),
    ("settled", 600_000, 30, 1.5, 3),
    ("tired", None, 30, 1.25, 2),
)
# A vat whose age cannot be read is treated as the most fragile of them, which
# is the cautious way round: it costs tests rather than risking a bad stretch
# running on at 1 in 30.
UNKNOWN_BAND = "new"


@dataclass(frozen=True)
class Band:
    """One stretch of a bath's life, and how freely the rate may move in it."""

    name: str
    # Amp hours this band reaches up to. None on the last one, which has no end.
    up_to: float | None
    ceiling: int
    # What the interval is multiplied by on a passing test.
    release: float
    # How many failures in the memory it takes to reach the floor.
    failures_to_floor: int


@dataclass(frozen=True)
class Ladder:
    """The rungs themselves: the floor, the memory and the three age bands."""

    floor: int = DEFAULT_FLOOR
    memory: int = DEFAULT_MEMORY
    bands: tuple[Band, ...] = ()

    @classmethod
    def from_config(cls) -> "Ladder":
        """The ladder as config.json has it, so tuning needs no release."""
        from src.data_access import app_config

        return cls.of(*app_config.adaptive_ladder())

    @classmethod
    def of(cls, floor: int, memory: int, bands) -> "Ladder":
        """A ladder from plain values, which is what config and tests both hold."""
        return cls(floor=int(floor), memory=max(1, int(memory)),
                   bands=tuple(Band(name=str(name), up_to=up_to,
                                    ceiling=int(ceiling), release=float(release),
                                    failures_to_floor=max(1, int(failures)))
                               for name, up_to, ceiling, release, failures
                               in bands))

    def band_for(self, amp_hours) -> Band:
        """Which band a bath this old is in. Unknown counts as the fragile one."""
        if amp_hours is None:
            return self.named(UNKNOWN_BAND)
        for band in self.bands:
            if band.up_to is None or float(amp_hours) < float(band.up_to):
                return band
        return self.bands[-1]

    def named(self, name: str) -> Band:
        """One band by name, or the first if nothing is called that."""
        for band in self.bands:
            if band.name == name:
                return band
        return self.bands[0]

    def rungs(self, band: Band) -> tuple[int, ...]:
        """The cap on the interval, by how many failures are in the memory.

        ``rungs[0]`` is the ceiling, the last one is the floor, and each step
        between halves what is left of the way down. Derived rather than
        written out, so a ceiling changed in config.json moves the rungs under
        it and no two numbers can disagree.
        """
        out = [max(self.floor, band.ceiling)]
        for _ in range(band.failures_to_floor - 1):
            out.append(max(self.floor, round((self.floor + out[-1]) / 2)))
        out.append(self.floor)
        return tuple(out)

    def cap(self, band: Band, failures: int) -> int:
        """The widest interval allowed with this many failures behind us."""
        rungs = self.rungs(band)
        return rungs[min(max(0, int(failures)), len(rungs) - 1)]

    def step(self, interval: int, band: Band, failures: int) -> int:
        """One move: a rung up on a pass, straight to the cap on a failure.

        Down is immediate and up is one rung at a time, which is the asymmetry
        the whole method is built on.
        """
        cap = self.cap(band, failures)
        interval = max(self.floor, int(interval or self.floor))
        if interval >= cap:
            return cap
        return min(cap, max(self.floor, round(interval * band.release)))


@dataclass(frozen=True)
class Recommendation:
    """What the rule makes of one vat, and the facts it got there by.

    Data, not words: the sentence a card shows is written in the GUI, where
    every other piece of display text lives.
    """

    interval: int
    band: str
    # None where no dump is on record, which is not the same as nought.
    amp_hours: float | None = None
    # Failures among the tests in the memory, and how many tests that was.
    failures: int = 0
    tests: int = 0
    # The widest interval those failures allow, and the band's own ceiling.
    cap: int = 0
    floor: int = DEFAULT_FLOOR
    ceiling: int = 0
    # The dump the stretch was counted from. Empty means the vat has never been
    # dumped on record, so the figure is replayed over whatever history there
    # is rather than from a known starting point.
    dumped: str = ""

    @property
    def since_dump(self) -> bool:
        """Whether there was a dump to count from."""
        return bool(self.dumped)


def verdicts(marks) -> tuple[str, ...]:
    """The tested results in a stretch, oldest first. Probes are not results."""
    return tuple(mark for mark in marks
                 if mark in (TESTED_GOOD, TESTED_BAD))


def moment(value):
    """One timestamp as a naive datetime, or None if it cannot be read.

    The offset is dropped rather than converted: the dump log and the plating
    view are both written in plant local time, and the electrode's stamp is the
    same wall clock with its offset spelled out.
    """
    text = str(value or "").strip().replace("T", " ")
    if not text:
        return None
    try:
        return datetime.fromisoformat(text).replace(tzinfo=None)
    except ValueError:
        return None


def since(rows, dumped) -> tuple[str, ...]:
    """The marks of the electrodes made since a dump, oldest first.

    ``rows`` are ``(marking, mark, made)`` as ``recent_rows`` gives them. With
    no dump to go on, the whole stretch is returned: that is a vat with nothing
    on record rather than a vat with nothing in it.

    This is the one place the dump enters the method, and it is why no table is
    needed to remember that the rate was reset. A freshly dumped vat has no
    verdicts since its dump, so the replay below starts and stays at the floor;
    a dump registered three days late drops the verdicts before it on the next
    read and the rate falls by itself.
    """
    when = moment(dumped)
    if when is None:
        return tuple(mark for _, mark, _ in rows)
    out = []
    for _, mark, made in rows:
        made_at = moment(made)
        if made_at is None or made_at >= when:
            out.append(mark)
    return tuple(out)


def replay(marks, ladder: Ladder, amp_hours=None, dumped: str = ""
           ) -> Recommendation:
    """Walk the verdicts and return the interval they add up to.

    Starts at the floor, because that is where a dump leaves it, and moves one
    rung per tested verdict. Nothing is remembered between calls: the same
    history always gives the same answer.
    """
    band = ladder.band_for(amp_hours)
    results = verdicts(marks)
    interval = ladder.floor
    failures = 0
    for index in range(len(results)):
        window = results[max(0, index + 1 - ladder.memory):index + 1]
        failures = window.count(TESTED_BAD)
        interval = ladder.step(interval, band, failures)
    tested = min(len(results), ladder.memory)
    return Recommendation(
        interval=interval, band=band.name, amp_hours=amp_hours,
        failures=failures, tests=tested, cap=ladder.cap(band, failures),
        floor=ladder.floor, ceiling=band.ceiling, dumped=str(dumped or ""))


def recommend(rows, ladder: Ladder, amp_hours=None, dumped=None
              ) -> Recommendation:
    """The interval one vat should be testing at, from its electrodes.

    ``rows`` are ``(marking, mark, made)`` for that vat's recent stretch, in
    production order. Everything the rule needs arrives here: nothing is read
    and nothing is stored.
    """
    marks = since(rows, dumped)
    # Empty where the stamp could not be read at all, so nothing claims to
    # have counted from a dump it could not place.
    counted = "" if moment(dumped) is None else str(dumped)
    return replay(marks, ladder, amp_hours=amp_hours, dumped=counted)
