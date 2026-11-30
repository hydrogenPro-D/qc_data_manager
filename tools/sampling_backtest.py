"""What a sampling rule WOULD have caught, replayed over the real archive.

    venv\\Scripts\\python.exe tools\\sampling_backtest.py

Walks every electrode production has a verdict on, in marking order, and runs
a candidate rule over it: test every N-th electrode, show the rule only the
verdicts it would actually have seen, let it move its own interval, and count
what it found and what went out of the door first.

WHY: the run length report says how long the bad stretches are. It cannot say
whether a rule that reacts to them beats a fixed interval at the same cost.
That is a replay, so it is replayed rather than argued.

JUDGED PER VAT, NOT ONLY ON THE TOTAL. There are 182 bad stretches in the whole
archive, so a rule that wins overall by winning hugely in one vat has shown
nothing. The report prints the gain in each vat beside the total, and sorts by
the worst of the three.

READ ONLY, and the archive is cached beside the report so a sweep does not
hammer production.

THE ARCHIVE IS NOT INNOCENT. The scrapped neighbours in it were written by the
old propagation around tests the old interval happened to take, so a stretch of
bad is partly a record of how it was sampled. It is the only history there is,
and every rule here is judged against the same one.
"""

from __future__ import annotations

import csv
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from src.data_access import app_config, build_backend  # noqa: E402
from src.data_access.electrodes.electrode_columns import (  # noqa: E402
    STATUS_COLUMN,
    VAT_COLUMN,
    ElectrodeColumns,
    ElectrodeStatus,
)
from src.data_access.electrodes.status_propagation import (  # noqa: E402
    PRIORITY_DISTANCE,
)
from src.data_access.sampling.run_lengths import KEPT_VATS, parse_marking  # noqa: E402

_MARKING = str(ElectrodeColumns.MARKING)
OUT_DIR = _ROOT / "data" / "run_length_stats"
CACHE = OUT_DIR / "verdict_sequence.csv"

BAD_STATUSES = {str(ElectrodeStatus.SCRAPPED),
                str(ElectrodeStatus.TESTED_AND_SCRAPPED)}
GOOD_STATUSES = {str(ElectrodeStatus.RELEASED),
                 str(ElectrodeStatus.TESTED_AND_RELEASED)}

# Where the rule is allowed to move, the bounds the tab already holds.
FLOOR, CEILING = 6, 35
PER = 1000
# The fixed intervals the frontier is drawn through.
FIXED = (5, 6, 8, 10, 12, 15, 18, 20, 22, 25, 28, 30, 35, 40, 50)


# ---------------------------------------------------------------- the rules
class Rule:
    """A sampling rule: it is told each verdict and says the next interval.

    ``saw`` is given where in the vat the test was, because the measured
    hazard is a function of electrodes since the last failure rather than of
    tests, and some of the rules below are written in those terms.
    """

    def __init__(self, name: str, start: int) -> None:
        self.name = name
        self.interval = start

    def saw(self, passed: bool, index: int) -> None:
        raise NotImplementedError


class Fixed(Rule):
    """One in N, for ever. The thing to beat."""

    def __init__(self, interval: int) -> None:
        super().__init__(f"fixed 1 in {interval}", interval)

    def saw(self, passed: bool, index: int) -> None:
        return


class Ladder(Rule):
    """Floor on a failure, then a rung up for every test that passes.

    ``relax`` multiplies, so the climb is slow where it matters, just after a
    failure, and quick once the interval is already long.
    """

    def __init__(self, relax: float = 1.5, floor: int = FLOOR,
                 ceiling: int = CEILING) -> None:
        super().__init__(f"ladder {floor} to {ceiling}, x{relax} a pass", ceiling)
        self.relax, self.floor, self.ceiling = relax, floor, ceiling

    def saw(self, passed: bool, index: int) -> None:
        if not passed:
            self.interval = self.floor
            return
        self.interval = min(self.ceiling, max(self.floor,
                                              round(self.interval * self.relax)))


class StepLadder(Rule):
    """The same, but adding a fixed number of electrodes per pass."""

    def __init__(self, step: int = 6, floor: int = FLOOR,
                 ceiling: int = CEILING) -> None:
        super().__init__(f"ladder {floor} to {ceiling}, +{step} a pass", ceiling)
        self.step, self.floor, self.ceiling = step, floor, ceiling

    def saw(self, passed: bool, index: int) -> None:
        self.interval = (self.floor if not passed
                         else min(self.ceiling, self.interval + self.step))


class TwoGears(Rule):
    """Tight while the stretch is young, loose once it has proved itself.

    Counted in tests: ``hold`` of them in a row have to pass before it cruises.
    """

    def __init__(self, hold: int = 3, floor: int = FLOOR,
                 ceiling: int = CEILING) -> None:
        super().__init__(f"gears {floor}/{ceiling}, {hold} passes to cruise",
                         ceiling)
        self.hold, self.floor, self.ceiling = hold, floor, ceiling
        self.passes = hold

    def saw(self, passed: bool, index: int) -> None:
        self.passes = self.passes + 1 if passed else 0
        self.interval = self.ceiling if self.passes >= self.hold else self.floor


class ThreeGears(Rule):
    """Floor, then a middle gear, then cruise. Two chances to be convinced."""

    def __init__(self, first: int = 2, second: int = 6, floor: int = FLOOR,
                 middle: int = 15, ceiling: int = CEILING) -> None:
        super().__init__(f"gears {floor}/{middle}/{ceiling} at {first} and "
                         f"{second} passes", ceiling)
        self.first, self.second = first, second
        self.floor, self.middle, self.ceiling = floor, middle, ceiling
        self.passes = second

    def saw(self, passed: bool, index: int) -> None:
        self.passes = self.passes + 1 if passed else 0
        if self.passes >= self.second:
            self.interval = self.ceiling
        elif self.passes >= self.first:
            self.interval = self.middle
        else:
            self.interval = self.floor


class WatchWindow(Rule):
    """Tight for ``watch`` ELECTRODES after a failure, then cruise.

    The hazard was measured in electrodes since the stretch recovered, not in
    tests, and it is flat for roughly the first forty and then halves. This is
    that shape written down directly, so the watch lasts the same while the
    rate moves rather than being whatever a count of tests happens to cover.
    """

    def __init__(self, watch: int = 40, floor: int = FLOOR,
                 ceiling: int = CEILING, skip: int = 0) -> None:
        tail = f", skipping {skip}" if skip else ""
        super().__init__(f"watch {watch} electrodes at 1 in {floor}, then "
                         f"1 in {ceiling}{tail}", ceiling)
        self.watch, self.floor, self.ceiling = watch, floor, ceiling
        # How far to jump straight after a failure. The neighbours are
        # condemned by the propagation anyway, so a test on them buys nothing.
        self.skip = skip
        self.failed_at = -10_000

    def saw(self, passed: bool, index: int) -> None:
        if not passed:
            self.failed_at = index
            self.interval = self.skip or self.floor
            return
        since = index - self.failed_at
        self.interval = self.floor if since < self.watch else self.ceiling


class HazardRamp(Rule):
    """A straight climb from floor to ceiling over ``span`` electrodes.

    Between the two gears and the ladder: the interval is a function of how
    long it has been since the last failure, so it does not depend on how
    often the rule happened to test on the way.
    """

    def __init__(self, span: int = 80, floor: int = FLOOR,
                 ceiling: int = CEILING) -> None:
        super().__init__(f"ramp {floor} to {ceiling} over {span} electrodes",
                         ceiling)
        self.span, self.floor, self.ceiling = span, floor, ceiling
        self.failed_at = -10_000

    def saw(self, passed: bool, index: int) -> None:
        if not passed:
            self.failed_at = index
            self.interval = self.floor
            return
        share = min(1.0, (index - self.failed_at) / self.span)
        self.interval = round(self.floor + (self.ceiling - self.floor) * share)


class Bounded(Rule):
    """Tighten hard on a failure, come back slowly. The plant's own shape.

    What the floor means here is NOT "search the stretch we just found": the
    propagation already walks that at one in three on its own. It is how
    closely the vat is watched once the walk has let go of it, and the measured
    hazard says that period is about forty electrodes long.
    """

    def __init__(self, relax: float = 1.5, step: int = 0, floor: int = 8,
                 ceiling: int = 30) -> None:
        how = f"+{step}" if step else f"x{relax}"
        super().__init__(f"{floor} to {ceiling}, {how} a pass", floor)
        self.relax, self.step = relax, step
        self.floor, self.ceiling = floor, ceiling

    def saw(self, passed: bool, index: int) -> None:
        if not passed:
            self.interval = self.floor
            return
        grown = (self.interval + self.step if self.step
                 else round(self.interval * self.relax))
        self.interval = min(self.ceiling, max(self.floor, grown))


class Window(Rule):
    """The interval from how the last few tests went, nothing else."""

    def __init__(self, window: int = 6, floor: int = FLOOR,
                 ceiling: int = CEILING) -> None:
        super().__init__(f"last {window} tests, {floor} to {ceiling}", ceiling)
        self.window, self.floor, self.ceiling = window, floor, ceiling
        self.seen: list[bool] = []

    def saw(self, passed: bool, index: int) -> None:
        self.seen.append(passed)
        self.seen = self.seen[-self.window:]
        if any(not p for p in self.seen):
            self.interval = self.floor
            return
        share = len(self.seen) / self.window
        self.interval = round(self.floor + (self.ceiling - self.floor) * share)


# ------------------------------------------------------------- the replay
@dataclass
class Result:
    """What one rule did over one archive."""

    name: str
    electrodes: int
    bad: int
    tests: int
    runs: int
    caught_runs: int
    missed: int          # bad electrodes made before the run was found
    worst_miss: int

    @property
    def tests_per(self) -> float:
        return self.tests * PER / max(1, self.electrodes)

    @property
    def average_interval(self) -> float:
        return max(1, self.electrodes) / max(1, self.tests)

    @property
    def missed_per(self) -> float:
        return self.missed * PER / max(1, self.electrodes)

    @property
    def caught_share(self) -> float:
        return 100.0 * (self.bad - self.missed) / max(1, self.bad)

    @property
    def runs_share(self) -> float:
        return 100.0 * self.caught_runs / max(1, self.runs)


def contain(sequence: list[bool], found: int) -> tuple[int, int]:
    """The propagation's own walk out of a stretch, from the test that found it.

    A scrap condemns its two neighbours untested and asks for a test three
    along, and that repeats until one passes. So the inside of a bad stretch is
    swept at one in three whatever the sampling interval is, and those tests
    are paid for whichever rule is running.

    Returns ``(tests spent, where the walk let go)``: the index of the passing
    electrode that walled it off on the forward side, which is where the
    ordinary schedule picks up again.
    """
    tests = 0
    wall = found
    for way in (-PRIORITY_DISTANCE, PRIORITY_DISTANCE):
        at = found
        while True:
            probe = at + way
            if not 0 <= probe < len(sequence):
                break
            tests += 1
            if sequence[probe]:
                if way > 0:
                    wall = probe
                break
            at = probe
    return tests, wall


def replay(sequence: list[bool], rule: Rule, walk: bool = True) -> Result:
    """Run one rule over one vat's electrodes. ``sequence`` is True for good.

    The rule is shown a verdict only where it tested, which is the whole point:
    it cannot react to a failure nobody looked for.
    """
    tests = 0
    next_test = 0
    # Where the current bad stretch began, and whether it has been found yet.
    run_start = -1
    found = False
    runs = caught = missed = worst = 0

    for index, passed in enumerate(sequence):
        if not passed and run_start < 0:
            run_start, found = index, False
            runs += 1
        if index == next_test:
            tests += 1
            rule.saw(passed, index)
            next_test = index + max(1, int(rule.interval))
            if not passed and not found:
                found = True
                caught += 1
                # Everything made since the stretch began went out before
                # anybody knew, this one included.
                gone = index - run_start
                missed += gone
                worst = max(worst, gone)
                if walk:
                    # The propagation takes over until it is walled off, and
                    # the interval only starts counting again from there.
                    spent, wall = contain(sequence, index)
                    tests += spent
                    next_test = wall + max(1, int(rule.interval))
        if passed and run_start >= 0:
            if not found:
                gone = index - run_start
                missed += gone
                worst = max(worst, gone)
            run_start = -1
    if run_start >= 0 and not found:
        gone = len(sequence) - run_start
        missed += gone
        worst = max(worst, gone)
    return Result(rule.name, len(sequence), sum(1 for p in sequence if not p),
                  tests, runs, caught, missed, worst)


def total(results: list[Result], name: str) -> Result:
    """One line for the plant, the vats added up rather than averaged."""
    return Result(name,
                  sum(r.electrodes for r in results),
                  sum(r.bad for r in results),
                  sum(r.tests for r in results),
                  sum(r.runs for r in results),
                  sum(r.caught_runs for r in results),
                  sum(r.missed for r in results),
                  max(r.worst_miss for r in results))


def fixed_line(results: list[Result]):
    """What a fixed interval costs and misses, read off as a curve.

    Every adaptive rule is judged against this rather than against one chosen
    fixed rate: the only question worth asking is whether it beats a plain
    interval that spends the same number of tests.
    """
    line = sorted((row.tests_per, row.missed_per) for row in results)

    def missed_at(tests: float) -> float:
        if tests <= line[0][0]:
            return line[0][1]
        if tests >= line[-1][0]:
            return line[-1][1]
        for (x0, y0), (x1, y1) in zip(line, line[1:]):
            if x0 <= tests <= x1:
                share = (tests - x0) / (x1 - x0) if x1 > x0 else 0.0
                return y0 + share * (y1 - y0)
        return line[-1][1]

    return missed_at


@dataclass
class Judged:
    """A rule, what it cost, and whether it beat a fixed interval in each vat."""

    overall: Result
    against: float
    gains: dict[str, float]

    @property
    def gain(self) -> float:
        same = max(0.1, self.against)
        return 100.0 * (same - self.overall.missed_per) / same

    @property
    def worst_vat(self) -> float:
        return min(self.gains.values()) if self.gains else 0.0


def judge(make, sequences: dict[str, list[bool]], lines: dict, whole) -> Judged:
    """Replay one rule in every vat and compare it with that vat's own line."""
    per_vat = [replay(seq, make()) for seq in sequences.values()]
    overall = total(per_vat, make().name)
    gains = {vat: 100.0 * (max(0.1, lines[vat](row.tests_per)) - row.missed_per)
                  / max(0.1, lines[vat](row.tests_per))
             for vat, row in zip(sequences, per_vat)}
    return Judged(overall, whole(overall.tests_per), gains)


# ------------------------------------------------------------- the archive
def load_sequences() -> dict[str, list[bool]]:
    """``{vat: [passed, ...]}`` in production order, from the cache or the plant."""
    if CACHE.exists():
        print(f"Reading the cached archive, {CACHE}")
        out: dict[str, list[bool]] = {}
        with CACHE.open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                out.setdefault(row["vat"], []).append(row["passed"] == "1")
        return out

    production = app_config.production_database()
    if not production:
        raise SystemExit("No production database is named in config/config.json.")
    print(f"Opening {production}, read only.")
    backend = build_backend(database=production, plant_database=production)
    try:
        backend.load_vats()
        frame = backend.get_metadata()
    finally:
        backend.close()

    rows: list[tuple[str, int, bool]] = []
    for marking, status, vat in zip(frame[_MARKING],
                                    frame[STATUS_COLUMN].astype(str),
                                    frame[VAT_COLUMN].astype(str)):
        number = parse_marking(marking)
        vat = vat.strip()
        if number is None or vat not in KEPT_VATS:
            continue
        if status in GOOD_STATUSES:
            rows.append((vat, number, True))
        elif status in BAD_STATUSES:
            rows.append((vat, number, False))
    rows.sort(key=lambda row: (row[0], row[1]))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with CACHE.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["vat", "marking", "passed"])
        for vat, number, passed in rows:
            writer.writerow([vat, number, 1 if passed else 0])
    print(f"Cached {len(rows)} electrodes to {CACHE}")

    out = {}
    for vat, _number, passed in rows:
        out.setdefault(vat, []).append(passed)
    return out


def candidates() -> list:
    """Every shape worth trying, as factories so each replay starts fresh."""
    rules = []
    for relax in (1.25, 1.5, 2.0):
        for floor, ceiling in ((6, 35), (6, 50), (8, 40)):
            rules.append(lambda r=relax, f=floor, c=ceiling:
                         Ladder(relax=r, floor=f, ceiling=c))
    for step in (4, 8):
        for floor, ceiling in ((6, 35), (6, 50)):
            rules.append(lambda s=step, f=floor, c=ceiling:
                         StepLadder(step=s, floor=f, ceiling=c))
    for hold in (2, 4, 6):
        for floor, ceiling in ((6, 35), (6, 50), (8, 40)):
            rules.append(lambda h=hold, f=floor, c=ceiling:
                         TwoGears(hold=h, floor=f, ceiling=c))
    for first, second in ((2, 5), (2, 8)):
        for floor, middle, ceiling in ((6, 15, 35), (6, 18, 50), (8, 20, 40)):
            rules.append(lambda a=first, b=second, f=floor, m=middle, c=ceiling:
                         ThreeGears(first=a, second=b, floor=f, middle=m,
                                    ceiling=c))
    for watch in (20, 40, 60, 90):
        for floor, ceiling in ((6, 35), (6, 50), (8, 40), (5, 50)):
            rules.append(lambda w=watch, f=floor, c=ceiling:
                         WatchWindow(watch=w, floor=f, ceiling=c))
    # The same watch, but stepping over the neighbours the propagation
    # condemns anyway rather than spending tests on them.
    for skip in (4, 8):
        for watch in (40, 60):
            rules.append(lambda s=skip, w=watch:
                         WatchWindow(watch=w, floor=6, ceiling=35, skip=s))
    for span in (40, 80, 150):
        for floor, ceiling in ((6, 35), (6, 50)):
            rules.append(lambda s=span, f=floor, c=ceiling:
                         HazardRamp(span=s, floor=f, ceiling=c))
    for window in (3, 6, 10):
        rules.append(lambda w=window: Window(window=w, floor=6, ceiling=35))
    return rules


def table(rows: list[Judged], title: str) -> list[str]:
    """One line per rule, with the gain in each vat beside the total."""
    vats = sorted(rows[0].gains) if rows else []
    head = ("| rule | average | tests per 1000 | bad out before found | fixed "
            "interval, same cost | better by | " +
            " | ".join(f"vat {vat}" for vat in vats) + " | worst run missed |")
    lines = [f"### {title}", "", head,
             "|---|---:|---:|---:|---:|---:|" + "---:|" * (len(vats) + 1)]
    for row in rows:
        gains = " | ".join(f"{row.gains[vat]:+.0f} %" for vat in vats)
        lines.append(
            f"| {row.overall.name} | 1 in {row.overall.average_interval:.0f} "
            f"| {row.overall.tests_per:.1f} | {row.overall.missed_per:.1f} "
            f"| {row.against:.1f} | {row.gain:+.0f} % | {gains} "
            f"| {row.overall.worst_miss} |")
    lines.append("")
    return lines


def fixed_table(rows: list[Result]) -> list[str]:
    """The line everything else is measured against."""
    lines = ["### The fixed intervals, for reference", "",
             "| rule | tests per 1000 | bad out before found | bad runs found "
             "| worst run missed |", "|---|---:|---:|---:|---:|"]
    for row in rows:
        lines.append(f"| {row.name} | {row.tests_per:.1f} | {row.missed_per:.1f} "
                     f"| {row.runs_share:.0f} % | {row.worst_miss} |")
    lines.append("")
    return lines


def plot(fixed: list[Result], judged: list[Judged], path: Path) -> None:
    """The frontier: what each rule costs, and what still gets out.

    Down and to the left is better. The fixed intervals are the line; a rule
    worth having sits below it.
    """
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(figsize=(11, 7))
    line = sorted((row.tests_per, row.missed_per) for row in fixed)
    axes.plot([x for x, _ in line], [y for _, y in line], color="#12232B",
              linewidth=2, marker="o", markersize=4, label="fixed interval",
              zorder=3)
    for row in fixed:
        axes.annotate(f"1 in {row.name.split()[-1]}",
                      (row.tests_per, row.missed_per), fontsize=7,
                      color="#12232B", xytext=(0, -12),
                      textcoords="offset points", ha="center")

    families = {"ladder": "#0D9488", "gears": "#E45A52", "watch": "#2563EB",
                "ramp": "#A855F7", "last": "#F59E0B"}
    seen = set()
    for row in judged:
        family = row.overall.name.split()[0]
        colour = families.get(family, "#66787F")
        axes.scatter(row.overall.tests_per, row.overall.missed_per, s=36,
                     color=colour, alpha=0.85, zorder=4,
                     label=family if family not in seen else None)
        seen.add(family)

    axes.set_xlabel("tests per 1000 electrodes")
    axes.set_ylabel("bad electrodes out before the stretch was found, per 1000")
    axes.set_title("What each sampling rule costs, and what still gets out")
    axes.grid(True, color="#DCE8EA", linewidth=0.8)
    axes.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def main() -> int:
    sequences = load_sequences()
    electrodes = sum(len(seq) for seq in sequences.values())
    print(f"{electrodes} electrodes over vats {', '.join(sorted(sequences))}.")

    fixed = [total([replay(seq, Fixed(n)) for seq in sequences.values()],
                   f"fixed 1 in {n}") for n in FIXED]
    whole = fixed_line(fixed)
    lines = {vat: fixed_line([replay(seq, Fixed(n)) for n in FIXED])
             for vat, seq in sequences.items()}
    judged = [judge(make, sequences, lines, whole) for make in candidates()]
    # The worst vat first: a rule that only wins on the total has shown nothing.
    judged.sort(key=lambda row: row.worst_vat, reverse=True)

    text = ["# Replaying sampling rules over the archive", "",
            f"Read {date.today().isoformat()}. {electrodes} electrodes with a "
            f"verdict, vats {', '.join(sorted(sequences))}.", "",
            "A rule is shown a verdict only where it tested. \"Bad out before "
            "found\" counts the bad electrodes made between a stretch starting "
            "and the first test that landed on it, per 1000 electrodes, which "
            "is what actually leaves the plant.", "",
            "Each rule is compared with the fixed interval that spends the "
            "same number of tests, in the plant as a whole and in each vat "
            "separately. Sorted by the worst of the three vats, so a rule that "
            "wins overall by winning in one vat sinks to the bottom.", ""]
    text += table(judged, "Every rule, worst vat first")
    text += fixed_table(fixed)
    out = "\n".join(text)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"backtest_{date.today().isoformat()}.md"
    path.write_text(out, encoding="utf-8")
    picture = OUT_DIR / f"backtest_{date.today().isoformat()}.png"
    plot(fixed, judged, picture)
    print()
    print(out)
    print(f"Wrote {path}")
    print(f"Wrote {picture}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
