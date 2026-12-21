# How fast can Bayesian Blocks find a change in a quiet star?

On a quarter of lower-scatter **Kepler-69** observations, reading the
FITS file, finding changes in brightness and saving the intervals took
**264 ms with Astropy, 8.36 ms with the previous Rust solver and 7.30 ms
with the new one**. All three returned the same 19 blocks. The new
solver was 36.16× as fast as Astropy across twelve paired CPU measurements
(95% interval 35.49–36.30×). The fit alone was 240.62× as fast. Much of
the remaining time went to work outside the fit.

<picture>
  <source media="(max-width: 640px)" srcset="cost-mobile.svg">
  <img src="cost.svg" alt="Full jobs compared with Astropy. The four Kepler quarter speedups ranged from 15.05× to 36.60×. The GJ 1243 flare search was 223.03× faster. The five Gaussian simulations ranged from 227.16× to 979.13×. Open circles show the earlier Rust solver.">
</picture>

[Download the interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/gaussian_pruning/compare.html)
and open it locally. Switch between observations and simulations,
compare either Rust solver to Astropy, or compare the two Rust solvers
directly. Each row includes the paired measurements, repeat checks,
peak memory and scientific results.

[All measurements](REPORT.md) · [Comparison plan](METHOD.md) ·
[Algorithm and rounding assumptions](PROOF.md) · [Source light curves](../populations/METHOD.md)

## Does the same solver work on one million observations?

For this particular noisy time series, **all four returned boundaries
matched**, including the exact binary64 edge times. We added a dip to
180 observations. Both solvers excluded the first and last injected
observations in the million-point case. Their agreement with each other
is stronger than their agreement with the injected boundaries.

| Simulated curve | Injected indices | Astropy and Rastropy | Dip samples retained |
|---|---|---|---:|
| [100,000 measurements](pilot.json) | [47000, 47180) | [47010, 47180) | 170 / 180 |
| [1,000,000 measurements](million.json) | [470000, 470180) | [470001, 470179) | 178 / 180 |

Indices start at zero and exclude the end of the interval. These are
two separate draws. Each produced exactly three blocks. Neither curve
estimates the population recovery rate. The [replay](challenge.py)
compares input hashes, array shape, ownership, layout, exact edges
and indices. It also reconstructs the cell boundaries independently.
The public Linux x86-64 wheels used Rust and matched both CPython 3.12
Astropy records on Python 3.11, 3.12 and 3.13.

```sh
uv run --locked --no-sync python -m docs.benchmarks.gaussian_pruning.challenge
```

The [original stock script](million.py) ran without importing Rastropy.
An interrupted attempt at one million exited with status 143 after
about 37 minutes and produced no record. A fresh invocation of the
same program completed in 18,253 elapsed seconds (17,662 CPU seconds)
with a peak of 182 MiB on the development machine. The single completed
stock run is a correctness check. The [separate timing study](../long_curve/README.md)
used fresh processes and a public wheel. It reports all 27 measurements
across the two sizes. The repeat timings varied too much to quote a speedup.

## What did we gain?

In the [original experiment](../populations/README.md) pure noise was
particularly expensive. Often the best explanation for a quiet curve
is one long block. The previous solver could test every possible start
even when it ultimately returned no internal boundaries. The new solver
tracks which mean brightnesses could still let each start win. It can
rule out starts scattered across the whole curve. When a choice is too
close to certify, it resumes the previous search.

| Workload | Earlier Rust / new Rust, CPU time | Did the forward pass help? |
|---|---:|---|
| Kepler-69, one quarter | 1.14× [1.13, 1.15] | Yes, about a millisecond for the full job |
| Ten quiet curves of 5,000 points | 23.48× [23.28, 23.64] | Yes, both solvers returned one block per curve |
| One 50,000-point quiet curve | 150.67× [150.51, 151.93] | Yes, from 2.04 s to 13.52 ms |
| One 50,000-point dip | 74.53× [73.89, 75.47] | Yes, from 1.02 s to 13.64 ms |
| Frequent changes every 50 samples | 1.00× [0.99, 1.02] | No clear gain, both used the reverse scan |

All rows below Kepler-69 in this table are simulations. In the
[50,000-point quiet case](quiet50.json), Astropy needed 13.20 s
to generate the data, fit the model and write the intervals. The
paired gain was **979.13×** [976.23, 981.49]. Peak memory was
109.35 MiB with Astropy and 109.93 MiB with Rastropy, taking the
larger reading across the two workers for each implementation.
The [independent replay](work.py) counted 601,630 candidate scores
for the new solver, including 73,536 before switching strategies.
Both Astropy and the earlier Rust solver considered 1,250,025,000.
A forward score costs more than a reverse score. Work counts help
explain timing but cannot replace it.

The four observed long-cadence Kepler workloads each use just
one quarter. We also repeated the short-cadence **GJ 1243 flare
search** over 434,164 measurements. Astropy took 30.46 s and Rastropy
took 137.58 ms (223.03×, 95% interval 219.84–226.87×).
On this star, the earlier solver was already effective. It averaged
about 29 candidate starts per observation, and the new solver never
needed the forward pass. The two Rust timings differed too little
to claim a further improvement. The earlier population study used
other machines and a different schedule. Use the paired runs here
to compare implementations.

## Did the scientific answer change?

No observed output differed across the three implementations on
these ten workloads. Neither agreement nor speed establishes that
a fitted change represents an astrophysical event.

* On [GJ 1243](gj1243.json) all solvers found 5,974 flare candidates.
  The detector matched 4,527 of 6,107 catalog entries by overlap,
  but only 1,347 under the stricter rule. A shifted control still
  matched 1,851. See the [detector comparison](../populations/README.md#are-the-flare-detections-useful)
  and [Davenport et al. (2014)](https://arxiv.org/abs/1411.3723).
* The [50,000-point simulation](long.py) dims samples 23,500 through
  23,679 inclusive. Every solver placed the start at index 23,500 and
  the end at index 23,688, **eight samples late**. There were no other
  internal boundaries. Removing the dip from the same draws left a
  single block. A single injection cannot estimate completeness.
* All 20 exact changes in the ten bright-excursion simulations were
  recovered. In the frequent-change set, all 990 exact changes were
  recovered alongside five extra boundaries. The noise-only set gave
  no internal boundaries. These experiments assume independent errors.

## Use the two calls

```python
from astropy.stats import bayesian_blocks as original
from rastropy.stats import bayesian_blocks as accelerated

# t, flux and uncertainty are matching one-dimensional NumPy arrays.
edges = original(t, flux, uncertainty, fitness="measures", p0=0.05)
fast = accelerated(t, flux, uncertainty, fitness="measures", p0=0.05)
```

Use [dispatch diagnostics](../../scripts.md#why-did-astropy-handle-this-call)
to verify which calls ran in Rust. Both Rust strategies share the
`measures` label. The [numerical argument](PROOF.md) is conditional.
Eight symbolic checks cover specified inequalities. Differential tests
and measured agreement give empirical evidence on finite inputs.
There is no guarantee of a particular speed, and the worst case
is still quadratic. See also [two million sparse light curves](../variability/README.md)
and [photon arrival times](../populations/README.md).

## Reproduce the comparison

From the repository root with the full Git history, run

```sh
uv sync --locked --python 3.12.16 --extra timeseries
uv run --locked --no-sync python -m docs.benchmarks.gaussian_pruning.charts --check --git
uv run --locked --no-sync pytest -q tests/test_gaussian_pruning.py tests/test_pruning_*.py
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python docs/benchmarks/gaussian_pruning/prove.py
```

To check every saved answer using the current implementation, download
the pinned files using [the archive recipe](../populations/archive.py).
The final command also recomputes every reverse and forward decision
in Python and NumPy and compares every certified predecessor, including
those outside the returned path.

```sh
data=$(mktemp -d)
for sample in low flare binary agn gj1243
do
  uv run --locked --no-sync python -m docs.benchmarks.populations.archive "$data" "$sample"
done
uv run --locked --no-sync python -m docs.benchmarks.gaussian_pruning.verify --replay "$data"
uv run --locked --no-sync python -m docs.benchmarks.gaussian_pruning.work "$data"
```

The [hosted run](https://github.com/BowangLan/rastropy/actions/runs/50675928400)
compared [dbea6ac](https://github.com/BowangLan/rastropy/tree/dbea6ac00e8c70537d7c09e3a935498d5f30756c)
against [42fe879](https://github.com/BowangLan/rastropy/tree/42fe87920c882906e79be1a7551668c23a8d4e97)
and unmodified Astropy 7.2.4. To collect fresh measurements use a
clean checkout of dbea6ac and the [workflow](../../../.github/workflows/gaussian-pruning.yml).
Each job builds both wheels and alternates among six independent
workers on one logical CPU. For example, use
`bash docs/benchmarks/gaussian_pruning/measure.sh /tmp/quiet-comparison quiet50`
with a fresh output path. Each [raw record](REPORT.md#complete-job-cpu)
keeps every warmup, batch member, dispatch count and timing in order.

Kepler observations are from NASA's Kepler mission and the Mikulski
Archive for Space Telescopes. See the [original credits and sources](../populations/METHOD.md)
for the long-cadence light curves and the GJ 1243 data and flare list.
