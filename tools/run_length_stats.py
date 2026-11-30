"""How long the good and bad stretches really are, read from production.

    venv\\Scripts\\python.exe tools\\run_length_stats.py

Reads every electrode production has a verdict on, walks each vat in marking
order and measures the unbroken stretches of good and of bad. Writes a report
and a set of histograms under ``data/run_length_stats/``.

WHY: the adaptive sampling rule has to decide how fast to relax the interval
while electrodes pass and how hard to tighten when one fails. Both are
arguments about the shape of these distributions, so they are measured rather
than guessed.

READ ONLY. It opens production through the same backend the app uses, with
both halves (the electrode list and the verdicts) pointed at the one database,
and calls nothing that writes.

Counts a scrapped electrode as bad whether a rig condemned it or the app's own
propagation did: the question is how long the process stayed out, not how the
verdict was arrived at.
"""

from __future__ import annotations

import os
import statistics
import sys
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
from src.data_access.sampling.run_lengths import (  # noqa: E402
    KEPT_VATS,
    RunStats,
    analyse,
    detection,
    parse_marking,
)

_MARKING = str(ElectrodeColumns.MARKING)

OUT_DIR = _ROOT / "data" / "run_length_stats"
# Where the histogram's last bar stops. Everything longer is pooled into it,
# labelled so, rather than stretching the axis for one excursion.
LONG_RUN = 40
# The intervals the plant actually argues about, plus the ends of the range
# the adaptive rule would be allowed to move in.
INTERVALS = (4, 6, 8, 10, 12, 15, 20, 25, 30, 35, 40, 50)
QUANTILES = (10, 25, 50, 75, 90, 95, 99)


def quantile(values: list[int], percent: float) -> float:
    """The ``percent``-th percentile, by linear interpolation."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    position = (len(ordered) - 1) * percent / 100.0
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    weight = position - low
    return ordered[low] * (1 - weight) + ordered[high] * weight


def spread(stats: RunStats) -> dict:
    """Everything worth printing about one set of run lengths."""
    lengths = list(stats.lengths)
    return {
        "runs": stats.count,
        "electrodes": stats.total,
        "mean": stats.mean,
        "median": stats.median,
        "stdev": stats.stdev,
        "shortest": stats.shortest,
        "longest": stats.longest,
        "mode": statistics.mode(lengths) if lengths else 0,
        **{f"p{p}": quantile(lengths, p) for p in QUANTILES},
    }


def histogram(lengths: list[int], top: int = LONG_RUN) -> list[tuple[str, int, int]]:
    """``(label, runs, electrodes)`` per length, the tail pooled into one row."""
    rows: list[tuple[str, int, int]] = []
    for length in range(1, top + 1):
        runs = sum(1 for value in lengths if value == length)
        if runs:
            rows.append((str(length), runs, runs * length))
    tail = [value for value in lengths if value > top]
    if tail:
        rows.append((f"{top + 1}+", len(tail), sum(tail)))
    return rows


def tail_share(lengths: list[int], at_least: int) -> float:
    """Share of the bad ELECTRODES sitting in runs of at least this length.

    The figure the rule is really sized against: a stub of one costs one
    electrode, an excursion of thirty costs thirty, and it is the second kind
    the interval has to be tight enough to find.
    """
    total = sum(lengths)
    if not total:
        return 0.0
    return 100.0 * sum(v for v in lengths if v >= at_least) / total


def _bar(count: int, biggest: int, width: int = 42) -> str:
    """A row of blocks, so the shape is readable without opening the PNG."""
    if not biggest:
        return ""
    return "#" * max(1, round(width * count / biggest)) if count else ""


def _table(title: str, rows: list[tuple[str, int, int]], total: int) -> list[str]:
    """One histogram as text, with a bar and the share of electrodes."""
    out = [f"### {title}", "",
           "| length | runs | electrodes | share of electrodes | |",
           "|---:|---:|---:|---:|:---|"]
    biggest = max((runs for _, runs, _ in rows), default=0)
    for label, runs, electrodes in rows:
        share = 100.0 * electrodes / total if total else 0.0
        out.append(f"| {label} | {runs} | {electrodes} | {share:.1f} % "
                   f"| {_bar(runs, biggest)} |")
    out.append("")
    return out


def _spread_table(title: str, good: dict, bad: dict) -> list[str]:
    """Good beside bad, since every decision is a comparison of the two."""
    keys = [("runs", "runs"), ("electrodes", "electrodes in them"),
            ("mean", "mean length"), ("median", "median"), ("mode", "mode"),
            ("stdev", "standard deviation"), ("shortest", "shortest"),
            ("longest", "longest")]
    keys += [(f"p{p}", f"{p}th percentile") for p in QUANTILES]
    out = [f"### {title}", "", "| | good runs | bad runs |", "|---|---:|---:|"]
    for key, label in keys:
        out.append(f"| {label} | {good[key]:.1f} | {bad[key]:.1f} |"
                   if isinstance(good[key], float) or isinstance(bad[key], float)
                   else f"| {label} | {good[key]} | {bad[key]} |")
    out.append("")
    return out


def _detection_table(bad_lengths: list[int]) -> list[str]:
    """What each interval would catch, by the measure the other tool uses."""
    out = ["### What a fixed interval would catch", "",
           "Share of the bad ELECTRODES a test every N-th electrode lands on, "
           "weighted by run length.", "",
           "| 1 in N | bad electrodes caught | electrodes tested per 1000 |",
           "|---:|---:|---:|"]
    for interval in INTERVALS:
        caught = 100.0 * detection(bad_lengths, interval)
        out.append(f"| {interval} | {caught:.1f} % | {1000 / interval:.0f} |")
    out.append("")
    return out


def _onset(good: RunStats, bad: RunStats, electrodes: int) -> list[str]:
    """How often a bad stretch starts, which is what sets how fast to relax."""
    per_1000 = 1000.0 * bad.count / electrodes if electrodes else 0.0
    between = good.mean
    out = ["### How often it goes wrong", "",
           f"- A bad stretch starts every **{between:.0f} electrodes** on "
           f"average (the mean good run), **{good.median:.0f}** by the median.",
           f"- That is **{per_1000:.1f} bad stretches per 1000 electrodes**.",
           f"- A bad stretch lasts **{bad.mean:.1f} electrodes** on average, "
           f"**{bad.median:.0f}** by the median, worst **{bad.longest}**.",
           ""]
    for at_least in (2, 3, 5, 10, 20):
        out.append(f"- {tail_share(bad.lengths, at_least):.0f} % of the bad "
                   f"electrodes are in runs of {at_least} or more.")
    out.append("")
    return out


# ---------------------------------------------------------------------------
# What the sampler actually sees
# ---------------------------------------------------------------------------
# The two verdicts a rig gave. Everything else in the archive is the app's own
# arithmetic, and the adaptive rule is never shown it: it reacts to tests.
TESTED_GOOD = str(ElectrodeStatus.TESTED_AND_RELEASED)
TESTED_BAD = str(ElectrodeStatus.TESTED_AND_SCRAPPED)


def tested_sequence(frame, vat: str) -> list[tuple[int, bool]]:
    """``(marking number, passed)`` for the tested electrodes of one vat."""
    rows = frame[frame[VAT_COLUMN].astype(str).str.strip() == vat]
    out: list[tuple[int, bool]] = []
    for marking, status in zip(rows[_MARKING], rows[STATUS_COLUMN].astype(str)):
        number = parse_marking(marking)
        if number is None or status not in (TESTED_GOOD, TESTED_BAD):
            continue
        out.append((number, status == TESTED_GOOD))
    return sorted(out)


def streaks(verdicts: list[bool]) -> tuple[list[int], list[int]]:
    """``(pass streaks, fail streaks)``, counted in tests rather than electrodes."""
    passes: list[int] = []
    fails: list[int] = []
    run = 0
    for index, passed in enumerate(verdicts):
        run += 1
        if index == len(verdicts) - 1 or verdicts[index + 1] != passed:
            (passes if passed else fails).append(run)
            run = 0
    return passes, fails


def _sampler_view(frame) -> list[str]:
    """How the history looks through the tests alone, which is all the rule gets.

    The runs above are measured over every electrode. The rule never sees that
    sequence: it sees one verdict every twenty-odd electrodes, and how fast it
    should move depends on what THAT looks like.
    """
    out = ["## What the sampler actually sees", "",
           "The same vats counted in tests rather than in electrodes. A rig "
           "verdict is the only thing the adaptive rule is shown, so these are "
           "the numbers its thresholds are in.", "",
           "| vat | tests | failed | fail rate | median gap between tests | "
           "median pass streak | longest pass streak | longest fail streak |",
           "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for vat in KEPT_VATS:
        rows = tested_sequence(frame, vat)
        if not rows:
            continue
        numbers = [number for number, _ in rows]
        verdicts = [passed for _, passed in rows]
        gaps = [b - a for a, b in zip(numbers, numbers[1:])]
        passes, fails = streaks(verdicts)
        failed = verdicts.count(False)
        out.append(
            f"| {vat} | {len(rows)} | {failed} | "
            f"{100.0 * failed / len(rows):.1f} % | "
            f"{statistics.median(gaps) if gaps else 0:.0f} | "
            f"{statistics.median(passes) if passes else 0:.0f} | "
            f"{max(passes) if passes else 0} | {max(fails) if fails else 0} |")
    out.append("")
    return out


def _plot(stats_by_vat: dict, path: Path) -> None:
    """Histograms of both kinds of run, one column of plots per vat."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    names = list(stats_by_vat)
    figure, axes = plt.subplots(2, len(names), figsize=(5 * len(names), 7),
                                squeeze=False)
    for column, name in enumerate(names):
        vat = stats_by_vat[name]
        for row, (kind, colour) in enumerate((("bad", "#E25B4B"),
                                              ("good", "#14B8A6"))):
            lengths = [min(v, LONG_RUN + 1)
                       for v in getattr(vat, kind).lengths]
            axis = axes[row][column]
            if lengths:
                axis.hist(lengths, bins=range(1, LONG_RUN + 3), color=colour,
                          edgecolor="white", linewidth=0.4)
            axis.set_title(f"{name}: {kind} runs", fontsize=10)
            axis.set_xlabel(f"run length (electrodes, {LONG_RUN + 1} = longer)")
            axis.set_ylabel("runs")
            axis.grid(axis="y", alpha=0.25)
    figure.tight_layout()
    figure.savefig(path, dpi=130)
    plt.close(figure)


def report(analysis, frame, where: str) -> str:
    """The whole thing as markdown, per vat and pooled."""
    lines = [f"# Run lengths on {where}", "",
             f"Read {date.today().isoformat()}. Electrodes with a verdict: "
             f"**{analysis.matched}**, over vats {', '.join(KEPT_VATS)}. "
             f"{analysis.skipped} more had none ({analysis.skipped_share:.0f} %"
             f" of the range) and take no part in any figure.", "",
             "A run is an unbroken stretch of one kind in one vat, walked in "
             "marking order. An electrode nobody has ruled on is stepped over "
             "rather than ending the stretch either side of it.", ""]
    rows = list(analysis.per_vat) + [analysis.overall]
    for vat in rows:
        lines += [f"## {vat.vat}", "",
                  f"{vat.electrodes} electrodes, {vat.bad_share:.1f} % of them "
                  f"bad.", ""]
        lines += _spread_table("The spread", spread(vat.good), spread(vat.bad))
        lines += _onset(vat.good, vat.bad, vat.electrodes)
        lines += _table("Bad runs by length", histogram(vat.bad.lengths),
                        vat.bad.total)
        lines += _table("Good runs by length", histogram(vat.good.lengths),
                        vat.good.total)
        lines += _detection_table(vat.bad.lengths)
    lines += _sampler_view(frame)
    return "\n".join(lines)


def main() -> int:
    production = app_config.production_database()
    if not production:
        print("No production database is named in config/config.json.")
        return 1
    print(f"Opening {production}, read only.")
    backend = build_backend(database=production, plant_database=production)
    backend.load_vats()
    frame = backend.get_metadata()
    print(f"{len(frame)} electrodes. Measuring.")

    # The whole archive, so nothing is sliced out by a window somebody picked.
    numbers = frame[_MARKING].map(parse_marking).dropna()
    if numbers.empty:
        print("No markings could be read.")
        return 1
    analysis = analyse(frame, int(numbers.min()), int(numbers.max()))
    if analysis.empty:
        print("Nothing in those vats carries a verdict.")
        return 1

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = date.today().isoformat()
    text = report(analysis, frame, production)
    path = OUT_DIR / f"run_lengths_{stamp}.md"
    path.write_text(text, encoding="utf-8")
    picture = OUT_DIR / f"run_lengths_{stamp}.png"
    by_vat = {vat.vat: vat for vat in list(analysis.per_vat) + [analysis.overall]}
    _plot(by_vat, picture)
    print(f"Wrote {path}")
    print(f"Wrote {picture}")
    print()
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
