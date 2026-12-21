# Which WISE visits changed the answer?

We replayed **8,989 decisions** in time order within
each source. [Two baseline choices](METHOD.md) used identical
two-band measurements and uncertainty estimates. One models all
earlier visits as a single state. The other uses Bayesian Blocks
to choose a low-flux baseline. Neither uses the current flux to
set its own threshold.

## Did the code change any decisions?

The [hosted job](https://github.com/BowangLan/rastropy/actions/runs/50837628815)
ran on one logical CPU of an AMD EPYC 7763 64-Core Processor. Astropy, a Rastropy import and an
unchanged Astropy call inside a Rastropy scope matched on all
**81,398 boundaries** from 17,978 fits.
All three produced the same means, scatters, propagated errors, masks,
individual band decisions and joint alerts. The two diagnostic runs
reported Rust for every fit. We traced the untimed calls and checked
the hashes on all timed passes.

[Archive](record.json) · [Original Astropy boundaries](evidence/edges.json.xz)
· [Bayesian Blocks decisions](evidence/astropy.csv)
· [Single baseline decisions](evidence/plain.csv) · [Run journal](evidence/journal.jsonl)

The two implementations also agreed on this dataset in a separate
local check. Agreement on these visits is empirical. The
[calendar argument](METHOD.md#why-simulated-starts-need-no-extra-fits)
only justifies reusing the history up to the first affected visit.
See the [solver assumptions](../variability/PROOF.md) and
[adversarial calendar tests](../../../tests/test_wise_history_calendar.py).
This exercise does not establish equivalence for arbitrary input arrays.

## What took time?

Each row compares Astropy and Rastropy performing the same work, from
prepared visits through a closed CSV. The single baseline bypasses the
solver and is excluded. Stage rows show the separate costs. The trial
includes input checks and scope entry and exit. No row includes imports,
photometry, simulated pulses, the independent audit or report generation.

| Clock | Stage | Call | Astropy s | Rastropy s | Paired ratio | Seconds saved |
|---|---|---|---:|---:|---:|---:|
| CPU | Full replay | Import | 13.9576 | 0.9842 | 14.32 (14.05 to 14.46) | 12.9713 (12.9343 to 13.1451) |
| CPU | Full replay | Scope | 13.9576 | 1.0030 | 13.99 (13.78 to 14.10) | 12.9495 (12.9104 to 13.1213) |
| CPU | Check and fit | Import | 13.1715 | 0.1883 | 69.93 (69.22 to 71.35) | 12.9846 (12.9387 to 13.1564) |
| CPU | Check and fit | Scope | 13.1715 | 0.2133 | 62.23 (60.86 to 63.25) | 12.9555 (12.9126 to 13.1287) |
| CPU | Classify | Import | 0.7713 | 0.7781 | 1.00 (0.98 to 1.01) | -0.0015 (-0.0160 to 0.0053) |
| CPU | Classify | Scope | 0.7713 | 0.7721 | 1.00 (0.98 to 1.00) | 0.0003 (-0.0148 to 0.0026) |
| CPU | Write CSV | Import | 0.0181 | 0.0189 | Withheld | -0.0008 (-0.0014 to -0.0000) |
| CPU | Write CSV | Scope | 0.0181 | 0.0176 | Withheld | 0.0005 (-0.0002 to 0.0012) |
| Elapsed | Full replay | Import | 13.9597 | 0.9844 | 14.32 (14.05 to 14.46) | 12.9733 (12.9375 to 13.1496) |
| Elapsed | Full replay | Scope | 13.9597 | 1.0031 | 14.00 (13.78 to 14.10) | 12.9515 (12.9136 to 13.1258) |
| Elapsed | Check and fit | Import | 13.1734 | 0.1884 | 69.92 (69.23 to 71.36) | 12.9865 (12.9419 to 13.1597) |
| Elapsed | Check and fit | Scope | 13.1734 | 0.2134 | 62.23 (60.87 to 63.25) | 12.9573 (12.9158 to 13.1320) |
| Elapsed | Classify | Import | 0.7715 | 0.7782 | 1.00 (0.98 to 1.01) | -0.0003 (-0.0160 to 0.0053) |
| Elapsed | Classify | Scope | 0.7715 | 0.7722 | 1.00 (0.98 to 1.00) | 0.0003 (-0.0147 to 0.0027) |
| Elapsed | Write CSV | Import | 0.0181 | 0.0189 | Withheld | -0.0008 (-0.0014 to -0.0000) |
| Elapsed | Write CSV | Scope | 0.0181 | 0.0177 | Withheld | 0.0005 (-0.0002 to 0.0012) |

The [timing plan](TIMING.md) used 12 scored rounds. Time columns are
separate medians. Ratios and savings use paired rounds with whole-round
resampling. Ranges are 95% percentile intervals. A withheld ratio means
at least one set of repeat controls fell outside the 5% tolerance.
[Timings](timings.csv) include the six excluded warm-ups and
72 scored runs. [Stage estimates](costs.json) retain both sets of
repeat medians and control intervals. The machine was shared.

Peak resident memory across scored executions in MiB, including setup,
was astropy 85.0 · direct 95.0 · scope 95.0 · astropy_repeat 84.9 · direct_repeat 95.0 · scope_repeat 95.1.

## First alerts versus repeated alerts

Every row except flagged visits and repeats counts **sources** out of
582 per population. A match is within 90 days, inclusive, of the
catalog date. Each field uses the paired host's date. First means the
earliest alert anywhere in that source's archived history. A source can
have a matching alert later and miss on the first. An earlier alert
might itself be astrophysical. These are selected hosts with related
photometry. Agreement with the catalog is a consistency check.

| Population | Count | All earlier | Blocks | Change with 95% interval |
|---|---|---:|---:|---:|
| Flares | Flagged visits | 258 | 1180 | 922.00 (792.00 to 1059.00) |
| Flares | Flagged sources | 216 | 236 | 20.00 (12.00 to 29.00) |
| Flares | Repeat alerts | 42 | 944 | 902.00 (772.00 to 1038.00) |
| Flares | First near date | 77 | 82 | 5.00 (0.00 to 10.00) |
| Flares | Any near date | 100 | 203 | 103.00 (85.00 to 122.00) |
| Flares | Near but earlier alert | 23 | 121 | 98.00 (80.98 to 116.00) |
| Field | Flagged visits | 0 | 1 | 1.00 (0.00 to 3.00) |
| Field | Flagged sources | 0 | 1 | 1.00 (0.00 to 3.00) |
| Field | Repeat alerts | 0 | 0 | 0.00 (0.00 to 0.00) |
| Field | First near date | 0 | 0 | 0.00 (0.00 to 0.00) |
| Field | Any near date | 0 | 0 | 0.00 (0.00 to 0.00) |
| Field | Near but earlier alert | 0 | 0 | 0.00 (0.00 to 0.00) |

The contrasts resample whole source positions with replacement. The
paired counts make it possible to see changes in both directions.
The visit rows have 5,583 and 3,406 decisions respectively. All other
rows retain all 582 positions per population, including short and
empty records. See [all sources](sources.csv).

| Sample | Decision | Both | Blocks only | All earlier only | Neither |
|---|---|---:|---:|---:|---:|
| Flares | Visit alert | 258 | 922 | 0 | 4403 |
| Flares | First near date | 76 | 6 | 1 | 499 |
| Flares | Any near date | 100 | 103 | 0 | 379 |
| Flares | Ever flagged | 216 | 20 | 0 | 346 |
| Field | Visit alert | 0 | 1 | 0 | 3405 |
| Field | First near date | 0 | 0 | 0 | 582 |
| Field | Any near date | 0 | 0 | 0 | 582 |
| Field | Ever flagged | 0 | 1 | 0 | 581 |

For **J120355.27+581945.3** the single baseline first triggered at
MJD 58808.66, near the reference MJD 58808.05. Bayesian Blocks had
already triggered at MJD 56984.63. It still flagged the matching visit.
This explains the one lost first-date match. No joint alerts on
unaltered visits were lost in this sample. That nesting is empirical.

## Can the first observation catch a flare?

The primary simulation adds 50% of each band's median flux on 582
field sources for 90 days. A hit requires a new two-band alert at
the **first affected visit**. We retain all possible start dates in
the denominator and report the conditional rates separately.

| Outcome | Share of all starts in % with 95% interval |
|---|---:|
| No visit | 87.1067 (85.8192 to 88.3867) |
| Too little history | 1.7405 (1.6023 to 1.8762) |
| Eligible but no new alert | 2.1973 (1.8165 to 2.6020) |
| Both | 8.9255 (7.8702 to 9.9968) |
| Only Blocks | 0.0266 (0.0100 to 0.0465) |
| Only all earlier visits | 0.0033 (0.0000 to 0.0100) |

Of all starts, **11.153%** had an affected visit
with at least two earlier observations. The single baseline recovered
8.929 (7.872 to 10.003) percent of all starts. Blocks recovered
8.952 (7.891 to 10.029) percent. The paired change was
**0.0233 (0.0066 to 0.0432) percentage points**. Conditional on eligible
starts, recovery went from 80.059% to
80.268%, a change of 0.209 (0.065 to 0.372)
percentage points.

8 field sources gained some start time and
1 lost some. The loss was on **J182419.03+430949.5**.
The unmodified visit had already triggered a Blocks alert. At that
visit adding flux could therefore earn credit only for the single
baseline. A different visit of this same source gained credit with
Blocks. [Per-visit weights](first_visits.csv) keep every field visit,
including dates with no eligible start. An existing alert gets no
credit, even if the source is still brighter after injection.

## All durations and amplitudes

| Days | Added signal | Eligible % | All earlier % | Blocks % | Difference in points |
|---:|---|---:|---:|---:|---:|
| 30 | +25% flux | 3.707 | 0.722 | 0.733 | 0.011 (0.004 to 0.020) |
| 30 | +50% flux | 3.707 | 2.968 | 2.976 | 0.008 (0.002 to 0.014) |
| 30 | +100% flux | 3.707 | 3.696 | 3.695 | -0.001 (-0.003 to 0.000) |
| 30 | +4 × median error | 3.707 | 0.056 | 0.059 | 0.003 (0.000 to 0.008) |
| 30 | +8 × median error | 3.707 | 1.862 | 1.890 | 0.027 (0.010 to 0.054) |
| 30 | +50% in W1 only | 3.707 | 0.001 | 0.002 | 0.001 (-0.003 to 0.007) |
| 30 | +50% in W2 only | 3.707 | 0.005 | 0.015 | 0.010 (0.003 to 0.019) |
| 90 | +25% flux | 11.153 | 2.180 | 2.214 | 0.033 (0.013 to 0.060) |
| 90 | +50% flux | 11.153 | 8.929 | 8.952 | 0.023 (0.007 to 0.043) |
| 90 | +100% flux | 11.153 | 11.120 | 11.116 | -0.003 (-0.010 to 0.000) |
| 90 | +4 × median error | 11.153 | 0.169 | 0.179 | 0.010 (0.000 to 0.023) |
| 90 | +8 × median error | 11.153 | 5.604 | 5.687 | 0.083 (0.030 to 0.163) |
| 90 | +50% in W1 only | 11.153 | 0.003 | 0.007 | 0.003 (-0.010 to 0.020) |
| 90 | +50% in W2 only | 11.153 | 0.017 | 0.047 | 0.030 (0.010 to 0.056) |
| 180 | +25% flux | 21.632 | 4.215 | 4.279 | 0.065 (0.025 to 0.117) |
| 180 | +50% flux | 21.632 | 17.311 | 17.357 | 0.046 (0.014 to 0.084) |
| 180 | +100% flux | 21.632 | 21.566 | 21.559 | -0.007 (-0.020 to 0.000) |
| 180 | +4 × median error | 21.632 | 0.343 | 0.363 | 0.020 (0.000 to 0.046) |
| 180 | +8 × median error | 21.632 | 10.923 | 11.089 | 0.166 (0.060 to 0.323) |
| 180 | +50% in W1 only | 21.632 | 0.007 | 0.009 | 0.003 (-0.020 to 0.028) |
| 180 | +50% in W2 only | 21.632 | 0.034 | 0.094 | 0.060 (0.020 to 0.113) |
| 270 | +25% flux | 24.479 | 4.599 | 4.666 | 0.068 (0.026 to 0.123) |
| 270 | +50% flux | 24.479 | 19.416 | 19.465 | 0.049 (0.016 to 0.090) |
| 270 | +100% flux | 24.479 | 24.404 | 24.398 | -0.007 (-0.021 to 0.000) |
| 270 | +4 × median error | 24.479 | 0.443 | 0.464 | 0.021 (0.000 to 0.049) |
| 270 | +8 × median error | 24.479 | 12.668 | 12.846 | 0.178 (0.064 to 0.345) |
| 270 | +50% in W1 only | 24.479 | 0.007 | 0.007 | 0.000 (-0.021 to 0.022) |
| 270 | +50% in W2 only | 24.479 | 0.048 | 0.112 | 0.064 (0.021 to 0.120) |
| 365 | +25% flux | 26.372 | 4.801 | 4.870 | 0.069 (0.026 to 0.125) |
| 365 | +50% flux | 26.372 | 20.721 | 20.772 | 0.051 (0.016 to 0.092) |
| 365 | +100% flux | 26.372 | 26.292 | 26.285 | -0.007 (-0.021 to 0.000) |
| 365 | +4 × median error | 26.372 | 0.545 | 0.567 | 0.022 (0.000 to 0.051) |
| 365 | +8 × median error | 26.372 | 13.994 | 14.176 | 0.182 (0.065 to 0.352) |
| 365 | +50% in W1 only | 26.372 | 0.007 | 0.006 | -0.001 (-0.021 to 0.019) |
| 365 | +50% in W2 only | 26.372 | 0.064 | 0.130 | 0.065 (0.021 to 0.122) |
| 540 | +25% flux | 28.348 | 5.222 | 5.294 | 0.072 (0.027 to 0.130) |
| 540 | +50% flux | 28.348 | 22.227 | 22.280 | 0.053 (0.016 to 0.096) |
| 540 | +100% flux | 28.348 | 28.270 | 28.263 | -0.007 (-0.022 to 0.000) |
| 540 | +4 × median error | 28.348 | 0.725 | 0.748 | 0.023 (0.000 to 0.053) |
| 540 | +8 × median error | 28.348 | 15.569 | 15.758 | 0.189 (0.068 to 0.367) |
| 540 | +50% in W1 only | 28.348 | 0.007 | 0.007 | -0.001 (-0.022 to 0.020) |
| 540 | +50% in W2 only | 28.348 | 0.096 | 0.164 | 0.068 (0.022 to 0.127) |
| 730 | +25% flux | 30.333 | 5.664 | 5.736 | 0.073 (0.026 to 0.131) |
| 730 | +50% flux | 30.333 | 23.866 | 23.921 | 0.055 (0.017 to 0.100) |
| 730 | +100% flux | 30.333 | 30.262 | 30.254 | -0.008 (-0.023 to 0.000) |
| 730 | +4 × median error | 30.333 | 0.938 | 0.962 | 0.024 (0.000 to 0.055) |
| 730 | +8 × median error | 30.333 | 17.207 | 17.406 | 0.198 (0.071 to 0.384) |
| 730 | +50% in W1 only | 30.333 | 0.008 | 0.007 | -0.001 (-0.023 to 0.021) |
| 730 | +50% in W2 only | 30.333 | 0.133 | 0.204 | 0.071 (0.023 to 0.133) |

The [full grid](settings.csv) stores integer units of 2⁻³⁷ day,
percent recovery for all and eligible starts, paired differences in
percentage points and percentile intervals. A one-band control can
trigger if the other band already exceeded its cutoff. These simulations
hold errors fixed and assume a rectangular pulse. They do not establish
a survey discovery rate or a false-positive rate.

Each interval in the science comparison uses the same 10,000 draws
of the 582 source positions. They describe this source mix, with no
adjustment for making multiple comparisons. Only 90 days at +50% in
both bands was the primary contrast. The analysis is conditional on
prepared visits, the selected pairs and the published dates.
