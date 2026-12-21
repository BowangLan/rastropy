# Do two halves of a WISE visit give the same alert?

Only **5 of 16** [additional alerts](../infrared_alerts/README.md)
repeated when we put alternating exposures in two separate light
curves. Both halves had to select the original visit. The full-data
alerts had matched **15** published dates within 90 days. Matching
a date and surviving a change to the measurements test different things.

<picture>
  <source media="(max-width: 640px)" srcset="matrix-mobile.svg">
  <img src="matrix.svg" alt="Five of 16 alerts repeated with alternating exposures, six when split by time. Four hosts repeated across all 32 random splits and three across none.">
</picture>

[Download the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/wise_split/compare.html)
and open it locally. Select a host and switch how the exposures
are assigned. The plotted points show actual W1 and W2 measurements.
[All results](REPORT.md) · [Design](METHOD.md) · [Data credits](../infrared_controls/METHOD.md#data-credit)

## Where did the other alerts go?

We started with 10,723 visits across 582 published hosts and
582 nearby sources. To form two groups of at least three exposures
we retained 8,342 visits containing 109,672 exposures.

1. **All 16 target visits were available.** Removing shorter visits
   elsewhere changed four decisions. With all measurements on the
   retained dates, 12 original alerts remained.
2. **Alternating exposures** recovered five of the original 16.
   One more visit was bright in both halves but lost to another visit.
3. **Earlier versus later** recovered six. With 32 different random
   partitions the median was six, ranging from four to nine. These
   splits share measurements. They cannot supply 32 independent
   confirmations.

For J141548.80+090354.8, both halves marked the target bright in
both bands in 27 of 32 random splits. Only six selected it for
review on both sides. Another bright visit or a longer run can
change which peak the program reports.

[All 16 targets](hosts.csv) · [Every split](outcomes.csv) ·
[Other alerts on the same objects](cohorts.csv) · [Counts](splits.csv)

## What can this prove?

For a visit of size `m ≥ 6`, choose exactly `ceil(m/2)` positions
for A and put the complement in B. The minimum size of either
group is `floor(m/2) ≥ 3`. Alternating positions, a consecutive prefix,
and a prefix of a permutation all have the required size. We verify
that sorted group positions give each original exposure exactly once.
We also check group sizes within every original visit. Both passbands
remain together. The [coaddition code](inputs.py) uses positions from
one side only. The original visit limits and source association are
common to both halves.

Labels retain the visit's original position. This matters when two
retained visits become neighbors after a shorter one is removed.
The detector uses adjacency in the **retained** sequence. The review
comparison uses the **original** ID. Testing just for two close
median dates could score a different visit.

The [workers](measure.py) ran in separate processes with Astropy 7.2.4
and the [public preview](https://github.com/BowangLan/rastropy/releases/tag/preview-20261221-c4cadf2)
on Linux x86-64 with CPython 3.12.16. They produced identical records
and matching hashes of **105,876 fitted arrays** containing 569,696
edge values. All calls to the accelerated function ran in Rust.
The [verifier](verify.py) checks the recorded builds, input and output
hashes, bright masks, selected runs, review dates and exposure identities.
A scalar calculation reproduced the dates and fluxes. Its maximum
relative error difference was below 4.2 × 10⁻¹⁶ against a 10⁻¹² limit.
These empirical checks assume the integrity of the archives and hashes.

This study checks how decisions depend on the exposure sample. It
provides no timing estimate, survey completeness, independent event
labels or general proof of numerical equivalence. Splitting can
increase noise, and either side can share the same calibration or
background error.

## Reproduce the result

Use the [locked project environment](../../../README.md#install-with-uv).
The first command replays assignments and the archived decisions and
regenerates all nine files in memory. It also independently recomputes
the individual coadds. The next commands refit all light curves in
fresh processes and compare the uncompressed records.

```sh
uv run --locked --no-sync python -B -m docs.benchmarks.wise_split.charts --check --scalar
out=$(mktemp -d)
uv run --locked --no-sync python -B -m docs.benchmarks.wise_split.measure "$out/stock" --scalar
uv run --locked --no-sync python -B -m docs.benchmarks.wise_split.measure "$out/rust" --rust
cmp "$out/stock/groups.jsonl" "$out/rust/groups.jsonl"
xz -dc docs/benchmarks/wise_split/evidence/groups.jsonl.xz | cmp - "$out/stock/groups.jsonl"
uv run --locked --no-sync python -m pytest -q tests/test_wise_exposure_split.py
```

[Archive](evidence/groups.jsonl.xz) · [Manifest](evidence/index.json) ·
[Astropy](evidence/stock.json) · [Rastropy](evidence/rust.json) ·
[Saved photometry conversion](power.json)

The shared archive stores decisions, individual review scores, labels,
high masks, and digests for the full arrays and baseline summaries.
Its 70 rows contain the original search, the restricted search and
both halves for each of 34 partitions. Use the refit commands to
regenerate the edges from the [observation archive](../infrared_controls/README.md).
