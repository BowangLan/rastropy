# What would reviewing a single WISE visit add?

[Design](METHOD.md) · [Proof and limits](PROOF.md) ·
[All host and field outcomes](observed.csv) · [Every injection](injections.csv)
· [Rates](rates.csv) · [Interactive charts](compare.html)

## How much extra work would a reviewer see?

Among **582 published hosts**, the original rule selected
**116** candidates. A separate list added **16**.
The new rule left the first list unchanged. Of the added peaks,
**15** were within 90 days of the published dates. This raised the
number of date matches from **109 to 124**. The other alert,
**J141548.80+090354.8**, occurred 179.506 days
later than the reference date. The catalog and
the search use related WISE measurements. This comparison checks
consistency with the catalog.

| Sample | All | Fit possible | Two visits | Added | Added / all (95%) | Added / fitted |
|---|---:|---:|---:|---:|---:|---:|
| Hosts | 582 | 565 | 116 | 16 | 2.75% (1.55% to 4.12%) | 2.83% |
| Nearby fields | 582 | 278 | 0 | 0 | 0.00% (0.00% to 0.00%) | 0.00% |

Among the **582 nearby sources**, 0 original and
0 extra peaks matched the paired host date. The added review
burden was **0 per 1,000**. With no events, a bootstrap can
only return zero. A 95% Wilson interval for the fraction in this
sample extends to **0.656%** (6.56 per 1,000)
under independent Bernoulli sampling. Only 278 had even two
visits to fit. The field sources have unknown variability. We cannot
use this result as a general false-alarm rate.

## What would a random start date look like?

We injected **90-day** pulses into the field measurements. Each
pulse adds **50% of the median flux** in each band. Every source has
the same weight, including the **270** with no usable visit. The
date is uniform within the range where the pulse would fit.

* **12.79%** of starts had exactly one visit inside and at least
  one outside (95% interval 11.50% to 14.12%).
* The review list recovered **9.57% of all starts** (95% interval
  8.42% to 10.77%), or **74.81% of eligible starts**.
  Counting even pre-existing alerts gives 9.57% of all starts.
* For 3.2142% of all starts the coverage was right but there was
  no alert. For another 0.0063% a run of at least two bright visits
  took priority. Alerts elsewhere account for 0.0000%.

The first two intervals and the alert intervals above use 10,000
paired bootstrap draws of the 582 host and field pairs.
They describe variation within this chosen sample. Selection,
correlated errors and real source variability can affect any
extrapolation.

![Fraction recovered by the two rules](recovery.svg)

### At +50% flux, how much comes from each rule?

The [two-visit credit](../infrared_cadence/REPORT.md) requires at
least two injected visits, at least one visit outside and a matching
selected run. “Eligible” below means eligibility for **one** injected
visit with a separate baseline. “Added” requires a new review at
that visit. Only “If eligible” changes the denominator. “Total”
adds the two disjoint fractions. “Ever added” counts sources with
at least one start interval of positive length earning extra credit.

| Days | Two visits | Eligible | Added | If eligible | Total | Ever added |
|---:|---:|---:|---:|---:|---:|---:|
| 30 | 0.00% | 4.29% | 3.21% | 74.80% | 3.21% | 241 |
| 90 | 0.00% | 12.79% | 9.57% | 74.81% | 9.57% | 241 |
| 180 | 0.71% | 23.72% | 17.67% | 74.47% | 18.38% | 241 |
| 270 | 8.45% | 17.64% | 12.35% | 70.00% | 20.79% | 239 |
| 365 | 17.34% | 9.27% | 5.13% | 55.28% | 22.46% | 232 |
| 540 | 20.04% | 7.83% | 4.15% | 53.02% | 24.19% | 225 |
| 730 | 22.06% | 7.41% | 3.82% | 51.55% | 25.88% | 219 |

### How often did the review list add an alert?

Every entry is a fraction of **all** starts. In the first five columns
we change both bands. Percentages refer to median flux and “errors”
to multiples of the median reported visit error, separately by band.
The last two columns change only one band by half its median flux.

| Days | +25% | +50% | +100% | +4 errors | +8 errors | W1 only | W2 only |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 30 | 0.7092% | 3.2105% | 4.1923% | 0.0171% | 2.1429% | 0.0197% | 0.0000% |
| 90 | 2.1147% | 9.5663% | 12.4947% | 0.0461% | 6.3747% | 0.0598% | 0.0000% |
| 180 | 3.8571% | 17.6665% | 23.1746% | 0.0812% | 11.8648% | 0.1062% | 0.0000% |
| 270 | 2.3549% | 12.3451% | 17.1352% | 0.0661% | 9.0009% | 0.0662% | 0.0000% |
| 365 | 0.4449% | 5.1255% | 8.8119% | 0.0519% | 5.0622% | 0.0078% | 0.0000% |
| 540 | 0.4538% | 4.1534% | 7.2982% | 0.0540% | 4.2966% | 0.0078% | 0.0000% |
| 730 | 0.4752% | 3.8201% | 6.7691% | 0.0569% | 3.9740% | 0.0082% | 0.0000% |

## Can a one-band change trigger a two-band alert?

Yes. With only W1 changed, **0.0598%** of 90-day starts
triggered a new alert. With only W2 changed the rate was
**0.0000%**. All new alerts in those control experiments
come from one source, **J064736.51+394840.0**. Its W2 fit already marked
18 of 20 visits high. Increasing W1 at any one of
those 18 visits triggered a review. The [interactive
display](compare.html) shows the measurements before and after
each change. No true classification is available for this source.

## Recompute the primary result

The [injections](injections.csv) list every one of the
3,962 field visits that have an outside visit. Indexing
starts at zero. For each row with `flux50 = added` sum `days90_ticks`.
The numerator is **35,620,393,059,102,044**. Divide by
`582 × (59945 − 55200 − 90) × 2³⁷`
(**372,350,987,135,877,120** ticks) for the unconditional result,
or by the sum of that column over all rows
(**47,611,944,143,060,213**) for conditional recovery. Use integer
arithmetic until the division. Some spreadsheets round large
integers on import.

Each row uses one set of fits for all durations because the same
single visit is changed. For each brightness, `none` means no alert,
`run` gives priority to the older list, `elsewhere` indicates a
different visit and `existing` repeats an unaltered alert at that
date. See [the exact integration argument](PROOF.md).

## Which results agree?

Astropy 7.2.4 and the [full public preview](https://github.com/BowangLan/rastropy/releases/tag/preview-20261221-c4cadf2)
agreed on **57,154 fits** (1,686 observed,
55,468 injected) on CPython 3.12, Linux x86-64.
A separate dispatch check recorded every fit in Rust. The
[archived answers](evidence/stock.json.xz) cover **312,679 edge
values**. The [independent checks](audit.py) reproduce the masks,
selections, scores and calendar weights. This is an empirical
comparison on fixed inputs and carries no timing claim.
