# How many infrared flares does a faster search locate?

For 823 known flare hosts, **Astropy and Rastropy matched the same 225
peak dates** within 90 days. Switching the Bayesian Blocks function
saved a median 712 ms per run from opening a local FITS file to closing
the candidate CSV. The **4.42×** gain includes selecting and stacking
317,755 real exposures. The **80.48×** gain applies to fitting alone.

[Paired comparisons and memory](REPORT.md) ·
[All 823 outcomes](recovery.csv) · [Every visit](visits.csv) ·
[Raw timings](times.csv) · [Study design](METHOD.md) ·
[Search code](../../../examples/infrared_search.py)

<picture>
  <source media="(max-width: 640px)" srcset="speed-mobile.svg">
  <img src="speed.svg" alt="One CPU, 36 paired rounds. Astropy took 920 ms and Rastropy 208 ms for the complete job. The 1,610 Bayesian Blocks fits took 722 ms and 8.95 ms respectively.">
</picture>

[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/infrared_survey/compare.html)
and open it locally. Select a catalog ID to see the observations,
uncertainties, selected interval and date residual in W1 and W2.
You can also inspect the 13 cases outside the date tolerance and the
585 hosts with no candidate. The file contains all plot data.

## What changed in Python?

The [measured worker](worker.py) supplies the same visit arrays to the
[same loop](../../../examples/infrared_search.py). Each band uses
`fitness="measures"` with the same measurement errors, times and prior.
The direct variant changes the import. The scope variant preserves it.

```python
from examples import infrared_search as survey
from astropy.stats import bayesian_blocks
from rastropy.stats import bayesian_blocks as fast_blocks
import rastropy as rt

def compare(fits_path):
    visits, _ = survey.prepare(*survey.read(fits_path))
    original = survey.fit(visits, bayesian_blocks)
    direct = survey.fit(visits, fast_blocks)
    with rt.accelerate_bayesian_blocks():
        scoped = survey.fit(visits, bayesian_blocks)
    return original, direct, scoped
```

| Median elapsed time | Astropy | Direct Rust | Original imports under a scope |
|---|---:|---:|---:|
| Prepare from FITS | 142.19 ms | 141.62 ms | 141.58 ms |
| Bayesian Blocks | 721.67 ms | 8.95 ms | 9.54 ms |
| Detect and write | 56.73 ms | 57.46 ms | 57.05 ms |
| **Complete job** | **920.39 ms** | **207.88 ms** | **208.23 ms** |

The scope includes entering and restoring the bindings once around
the whole loop. Both variants reached Rust on every eligible fit.
All six processes reported a peak of 211.14 MiB, including setup and
validation. This reading cannot resolve a memory difference between
solvers. Times exclude downloads and the initial FITS assembly.
Independent repeats passed the [timing checks](REPORT.md#repeatability).
The primary estimate uses paired ratios with a 95% bootstrap interval
of **4.417–4.431×** on this host. The remaining time is mostly reading
and preparing the visits. Fitting accounts for about 4% of the
accelerated job.

## What can the detections tell us?

We used the corrected [Necker et al. catalog](https://doi.org/10.26093/cds/vizier.36950228)
and public AllWISE and NEOWISE measurements. An independent detector
looks for at least two consecutive visits above baseline in both bands.
Only after choosing candidates do we compare the dates with the catalog.
The [paper](https://arxiv.org/pdf/2407.01039#page=3) uses different
photometry, identification, cuts and vetting. This comparison measures
the cost and agreement of our specified workflow. It cannot reproduce
the catalog selection or establish the physical nature of a flare.

<picture>
  <source media="(max-width: 640px)" srcset="recovery-mobile.svg">
  <img src="recovery.svg" alt="Date matches by visit count. Eighteen hosts had too few visits. There were 16 matches in 234 hosts with 2 to 8 visits, 29 of 174 with 9 to 15, and 180 of 397 with 16 or more.">
</picture>

- **225/823** hosts met the date criterion. All 238 chosen intervals
  overlapped both published band intervals. Eight candidate dates were
  more than 90 days early and five more than 90 days late.
- **567** hosts had usable fits with no joint run. **18** had fewer
  than two visits. They all count in the primary result. A preliminary
  variability cut would skip 27 additional hosts and 54 fits, with
  no loss of matches in this sample.
- **100 shuffles** kept the dates fixed and moved both fluxes with
  their errors together within each host. They still produced a median
  of 154 candidates but just **10 date matches** (central 95% of the
  draws, 5 to 17). The shuffled observations still contain flare
  measurements. They cannot estimate false detections in quiet hosts.

The hosts were selected from related infrared data and the two
analyses share observations. Visit counts can be related to brightness
and coverage. The experiment cannot assign causality to visit count or
estimate discovery rates in a new population.

## Why can a replay differ on another computer?

The [three-platform comparison](../wise_platform/README.md)
now includes the Apple Silicon conversion and a
[portable visit file](../wise_platform/visits.npz). Use that example
to try both solvers on the same numbers without rebuilding the inputs.

On the measurement host, both solvers produced byte-identical block
edges, decisions and CSVs, including every shuffled control. A second
computer using stock Astropy and the same locked Python packages
reproduced every boundary and every catalog count. **77 of 238**
observed peak scores differed by at most 5.7 × 10⁻¹⁵ in relative terms.
The candidate dates and membership were unchanged. The CSV bytes differed.

We traced this to converting magnitudes to fluxes *before* either
solver runs. The [diagnostic](photometry.py) switches [NumPy CPU
dispatch](https://numpy.org/doc/stable/reference/simd/index.html)
in two fresh stock processes on one machine and records the
[active power implementation](https://numpy.org/doc/stable/reference/generated/numpy.lib.introspect.opt_func_info.html).
Its two sets of visit inputs match the original and independent
measurement hashes exactly.

| Compared values | Different | Largest relative change |
|---|---:|---:|
| Fluxes in both bands for 144,188 clean exposures | 14,093 / 288,376 | 2.22 × 10⁻¹⁶ |
| Visit fluxes | 1,036 / 22,152 | 2.32 × 10⁻¹⁶ |
| Visit uncertainties | 1,564 / 22,152 | 1.40 × 10⁻¹⁴ |

Each changed exposure flux differs by one representable step.
The [saved power table](power.json) maps the exact ordered set of
magnitudes to the flux values computed by each NumPy implementation.
It contains no block fits or labels. It is used only to reconstruct
identical input data during verification. Both timed programs used their
ordinary native NumPy operations. Replaying stock Astropy with the
original flux conversion reproduces the measured file and decisions.

We also ran **stock Astropy with both conversions** on the observed
sequence and every shuffle. All 83,123 host decisions (823 × 101)
agreed, including the variability cut, each visit's high or low state
in each band, and the start, end and peak dates of each candidate.
Of 15,616 peak scores across those draws, 5,044 changed. The largest
relative difference was 6.75 × 10⁻¹⁵ or less. The
[per-draw comparisons](sensitivity.json) cover repeated measurements
of the same hosts. Other data could lie closer to a decision threshold.

The [independent checks](audit.py) also rebuild association, ordering,
quality masks, visit membership and the candidate decisions using
scalar Python. The slower formulas allow a relative difference of
10⁻¹² in coadds and scores. They require the same boolean masks and
peak dates. The within-host Rust comparison always requires exact
fingerprints. This is an empirical validation on these exposures.
See the [numerical assumptions](../variability/PROOF.md) and
[solver limitations](../sparse_dispatch/METHOD.md#what-must-stay-equivalent).

## Reproduce from a clone

Use the [locked release environment](../../../README.md#install-with-uv)
with CPython 3.12.16 for a replay. Run from the repository root. The
[normalized input](exposures.csv.xz) and [parent list](hosts.csv)
are included. The detector reads only IDs and measurements. The
[provenance](provenance.json) lists the acquisition batches and hashes.

```sh
out=$(mktemp -d)
uv run --locked --no-sync python -m docs.benchmarks.infrared_survey.convert "$out/images.fits"
uv run --locked --no-sync python -m examples.infrared_search "$out/images.fits" "$out/stock.csv"
uv run --locked --no-sync python -m examples.infrared_search "$out/images.fits" "$out/rust.csv" --rust
cmp "$out/stock.csv" "$out/rust.csv"
```

Check the hosted record, rebuild the charts and replay all 100
permutations with **stock Astropy**. The commands below use the
frozen conversion to isolate the solver from NumPy dispatch.
The Git check requires the measured commit and the preview commit.

```sh
study=docs/benchmarks/infrared_survey
uv run --locked --no-sync python -m docs.benchmarks.infrared_survey.charts --git --check
uv run --locked --no-sync python -m docs.benchmarks.infrared_survey.replay "$out/replay.json" \
  --reference "$study/full.json" --power-table "$study/power.json"
uv run --locked --no-sync python -m docs.benchmarks.infrared_survey.verify \
  --check-replay "$out/replay.json" --compare "$study/baseline.json"
uv run --locked --no-sync python -m docs.benchmarks.infrared_survey.sensitivity "$out/sensitivity.json"
cmp "$study/sensitivity.json" "$out/sensitivity.json"
```

For a native conversion, omit both replay options and pass the
new file to `verify --compare`. The [independent baseline](baseline.json)
records the second machine's conversion. The exact replay of all 101
datasets had SHA-256 `0b09783a953326cd79986e411bda016f87136f77e98625de65498d58b8be5de5`.
A fresh timing run uses
`bash docs/benchmarks/infrared_survey/measure.sh "$out/job" full` in a
clean checkout of the [measured revision](https://github.com/BowangLan/rastropy/commit/76de896598353305edbd04cbc2f1e1f65252ee5b).
The [hosted comparison](https://github.com/BowangLan/rastropy/actions/runs/50690152983)
ran on a single logical CPU. [Data credit and limitations](METHOD.md#data-credit)
apply to the included measurements.
