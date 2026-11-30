# How the adaptive sampling rate works

QC tests one electrode in every so many. This is how the application decides
what "so many" should be for each vat, and why it changes.

The short version: **every test that passes buys a little more slack, and
failures take it away quickly.** A vat that has been clean for a while is
tested at one in 20 or one in 30. A vat that has failed twice recently is
tested at one in 8 until it has proved itself again.

Nothing here happens on its own unless somebody switches it on. See
[What is switched on today](#what-is-switched-on-today) at the end.

## The three things it looks at

1. **The verdicts since the vat was last dumped.** Only electrodes somebody
   actually put on a rig count. A `Released` or `Scrapped` status that the
   application wrote onto the neighbours of a failure is bookkeeping, not a
   measurement, and is ignored.
2. **The last 8 of those verdicts.** That is its memory. Anything older has
   stopped counting.
3. **How old the bath is**, in amp hours put through it since the dump.

## Why it does not react to a single failure

When QC finds a bad electrode, the application already asks for a test three
positions either side of it, and keeps walking outward until it finds a good
one. That search is close to half of all the testing the plant does, and it is
what finds the end of a bad stretch.

So one failure does not mean the vat is in trouble. It means the system
worked. Two failures close together are a different matter, and that is what
the rate reacts to.

For the same reason, the tests that the search itself asked for are left out
of the memory. They were picked because something had already gone wrong, so
counting them would make the vat look worse than it is and tighten the rate
twice for one event.

## The bath's age

A bath is fragile when it is new, dependable in the middle of its life, and
fragile again when it is worn out. The age decides how wide the interval is
ever allowed to get, and how fast it is allowed to get there.

| Band | Age | Widest interval | Failures to reach 1 in 8 |
|---|---|---|---|
| New | under 100,000 Ah | 1 in 20 | 2 |
| Settled | 100,000 to 600,000 Ah | 1 in 30 | 3 |
| Worn | over 600,000 Ah | 1 in 30 | 2 |

A worn bath has the same ceiling as a settled one but takes longer to climb
back to it, and reaches the tight rate sooner.

If no dump is on record for a vat, the bath is treated as new. That is the
cautious way round: it costs a few extra tests rather than letting a bad
stretch run on at one in 30.

## The ladders

Every passing test moves the interval one rung up. A failure drops it several
rungs at once, on the next test. The floor is 1 in 8 and it never goes below
that.

### New bath, up to 1 in 20

| | Path | Tests | Electrodes made |
|---|---|---:|---:|
| Climbing, nothing failing | 8, 10, 12, 14, 17, 20 | 5 | 61 |
| One failure remembered | 8, 10, 12, 14, then it holds | 3 | 30 |
| After the failure is forgotten | 14, 17, 20 | 2 | 31 |
| First failure | straight to 1 in 14 | | |
| Second failure | straight to 1 in 8 | | |

### Settled bath, up to 1 in 30

| | Path | Tests | Electrodes made |
|---|---|---:|---:|
| Climbing, nothing failing | 8, 12, 18, 27, 30 | 4 | 65 |
| One failure remembered | 8, 12, 18, 19, then it holds | 3 | 38 |
| Two failures remembered | 8, 12, 14, then it holds | 2 | 20 |
| First failure | straight to 1 in 19 | | |
| Second failure | straight to 1 in 14 | | |
| Third failure | straight to 1 in 8 | | |

### Worn bath, up to 1 in 30

| | Path | Tests | Electrodes made |
|---|---|---:|---:|
| Climbing, nothing failing | 8, 10, 12, 15, 19, 24, 30 | 6 | 88 |
| One failure remembered | 8, 10, 12, 15, 19, then it holds | 4 | 45 |
| After the failure is forgotten | 19, 24, 30 | 2 | 43 |
| First failure | straight to 1 in 19 | | |
| Second failure | straight to 1 in 8 | | |

The rungs in between the ceiling and the floor are not chosen by hand. Each
step down halves whatever is left of the way to 1 in 8, which is where 19 and
14 come from.

Once a vat is at 1 in 8 it stays there for at least 64 electrodes, because
that is how long it takes for 8 tests at that rate to push the failures out of
its memory.

## The dump

A freshly dumped vat starts at 1 in 8. It has proved nothing yet, so it is
given nothing.

No table records that. The rule only ever counts the verdicts made **since the
last dump on record**, so a vat that was dumped this morning has nothing in its
memory and therefore sits at the floor, and the first electrode made after a
dump is tested.

This also means a dump logged a few days late repairs itself: the moment it is
entered, the verdicts before it stop counting, the memory is empty again and
the rate falls back to 1 in 8 at the next refresh. The sooner a dump is logged,
the sooner QC tightens, which is the one thing the operators need to know.

## What it will not do

- It will never test wider than the band's ceiling, whatever the history says.
- It will never test tighter than one in 8. A tighter rate than that is a
  decision for a person, not for an arithmetic rule.
- It will never move the rate on its own for a vat whose switch is off.
- It cannot drift. The interval is worked out from the recorded verdicts every
  time, from the floor the dump put it on, rather than nudged up and down from
  whatever it was last time. Two machines looking at the same history always
  arrive at the same number, and a result that landed while the application was
  closed is not missed.

## What is switched on today

Two separate switches. Both are stored in the database, so a choice survives a
restart and the machine next door reads the same one.

1. **Rate decided by**, at the top of the QC Sampling tab. This release starts
   on Adaptive. While it says Statistical, the adaptive method still works out
   what it would do and shows it, and changes nothing.
2. **Adjust automatically**, on each vat's card. This starts off for every vat,
   so the suggested figure appears beside an Apply button and waits for a
   person.

Only with both on does the application write the interval itself.

## Changing the numbers

Everything above comes from `config/config.json`, under
`sampling.adaptive_ladder`: the floor, how many tests are remembered, and for
each band its age limit, its ceiling, how fast it climbs and how many failures
take it to the floor. Changing a ceiling moves the rungs under it
automatically. No new version of the application is needed.

The rule itself is `src/data_access/sampling/adaptive.py`, the bath ages come
from `src/data_access/sampling/bath_age.py`, and the agreed ladders above are
asserted in `src/data_access/tests/test_adaptive.py`, so a tuning change that
moves them is noticed.
