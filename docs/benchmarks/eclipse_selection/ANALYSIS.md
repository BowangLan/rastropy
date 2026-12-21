# Reading the selection comparison

[Study plan](METHOD.md) · [Pairing](RUN.md) · [Interrupted searches](completion/README.md)

These are reporting choices for the planned outcomes. We specified them
during data collection, after seeing individual records and the interrupted
group, before aggregating recovery over the sample. The original endpoints,
sample, seeds and decision rules stand. We report the original route
failure separately.

## Record audit

The [job index](records.json) includes fifteen complete groups,
18 preserved pairs from [group 4](completion/cohort04.jsonl) and the
[six remaining pairs for source 19](finish19.json). All 384 comparisons
are present. The [original run](https://github.com/BowangLan/rastropy/actions/runs/50666811563)
shows a failure because it required native execution everywhere.
The summary code rejects incomplete panels.

At source 19 the [supplementary job](https://github.com/BowangLan/rastropy/actions/runs/50687751547)
sent seven of twelve bands back to Astropy. Those bands contain
22,828,832 trial periods and 14,528 no-fit trials. We independently
refit all these no-fit periods and all 8,888,137 tied maxima across
the twelve bands with stock Astropy. Every mask agreed and every
no-fit power was again negative infinity. The original worker
failure and its [first, incomplete follow-up](completion/attempt-446b377.jsonl)
remain in the record.

For example, the **observed** curve of Gaia DR2 1187117793700269952
has 177 epochs. The table includes grid creation. Each cell represents
one visit, so these times show the cost of this case without establishing
a repeatable speedup.

| Period range | Astropy CPU | Rastropy CPU | How Rastropy handled the band |
|---|---:|---:|---|
| 0.004–0.01 days | 8.76 s | 8.82 s | Astropy after a decline, 2,398 no-fit trials |
| 0.01–0.1 days | 286.89 s | 38.99 s | Rust, all trials finite |

Run the [audit](verify.py) in a full clone from the repository root.
Omit `--refit` to skip the slow refits of the compressed masks and
no-fit trials. Omit `--grids` to check winning periods without
reconstructing complete grids.

```sh
uv run --locked --no-sync python -m docs.benchmarks.eclipse_selection.charts --check --git --grids --refit
uv run --locked --no-sync pytest -q tests/test_eclipse_outcomes.py tests/test_eclipse_folds.py tests/test_eclipse_selection_results.py
```

## Which searches pay off?

Compare two ways to use the **same** completed searches. For the first,
count time and results only when the light curve under test passes all
three initial cuts. For the second, count every eligible search. The
increment is the set of eligible curves failing one or more initial cuts.
It includes every miss. For each strategy sum the recorded CPU and elapsed
times separately for Astropy and Rastropy. Use the same visits for curves
common to both. Include the full cost when a band goes back to Astropy.
A sum of elapsed times describes serial work across multiple machines.
It is different from the time spent waiting for a parallel job to finish.
Show the maximum RSS **per process**, including verification.

There are 64 opportunities per scenario. A curve losing eligibility in
the limiting-magnitude experiment contributes no search time or recovery
and remains in that denominator. Its missing clocks stay blank. Count
measurements removed in both windows and compare which individual
recoveries are gained or lost relative to the ordinary 4× injection.

For each injected signal, a hit requires the first peak within one
frequency step and all post-search cuts. For observed and shuffled
measurements, count leads passing post-search cuts, without a known
period. Evaluate the later phase independently for every eligible
winning peak. Count support only for hits or leads, as applicable.
An exact tie nearer the injection and a match at twice or half the period
are diagnostics. None changes a decision.

## Descriptive subgroups and uncertainty

Report the four assigned period and duration combinations. Also group by
the number of discovery exposures overlapping the geometrical event,
including partial overlap, before removing any faint points. The groups
are **0–4**, **5–9** and **10 or more**. Five is the minimum membership
of a fitted transit. The injected event and fitted mask need not have
the same members. Keep the original geometry for comparisons of faint
point loss. No group-specific thresholds or searches.

Draw all 10,000 samples for each period and duration group in the
[recorded order](signals.py), using ascending source indices within
each group. Concatenate four 10,000 × 16 arrays column-wise. Apply
each row to the same 64 stars across all scenarios. Compute the
percentage-point increment from the count of extra hits divided by
64 in each draw. Report descriptive 2.5th and 97.5th percentiles.
No interval for a stable speedup is supported by these single visits.

## Reading the checks

The [plot data](folds.py) are for display. Phase uses signed units
of 1/65,534 of a cycle and relative magnitude uses millimagnitudes.
Each seven-byte point contains three little-endian signed 16-bit
integers for phase at the fitted peak, phase at the injected period
(zero on controls) and magnitude relative to the window median.
The last byte stores the filter in bits 0–1 (g, r, i as 0, 1, 2),
fitted membership in bit 2, injected mid-exposure membership in
bit 3, any and partial overlap in bits 4 and 5, and the presence
of quality flags in bit 6. The flag tests and phase statistics use
the unrounded measurements. A point drawn just on a window edge
can still be inside it.

The original measurement required native execution in both bands.
The [supplementary comparisons](completion/README.md) are separate
observations of the original public API, with delegation allowed only
on bands containing documented negative-infinite powers. The replay
checks the original source tree, file hashes, order, distinct process
IDs within each job, complete pairs, route and state, and refits
recorded maxima in Astropy. Reconstructing every input grid checks
its exact fingerprint. An optional slow refit checks every compressed
mask and every no-fit index. The checks cannot independently reconstruct
unarchived values away from the maxima. Their equality relies on
the original full-array comparisons. Neither cryptographic fingerprints
nor observed agreement prove equality for other inputs or builds.
