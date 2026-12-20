# Can a CPU search recover a short-period ZTF eclipse?

For repeated timings, use the [eight-round comparison](../eclipse_grid/README.md).
The original exploratory runs below establish the grids and scoring rule.

[Keller et al. (2022), §3.1 and Table 1](https://doi.org/10.1093/mnras/stab3293)
describe a computational bottleneck in a search for eclipsing white dwarf
binaries. Here we test one published binary and two injected signals at
the paper's frequency spacing. The [earlier ZTF timings](../development355/README.md)
used much longer periods and far fewer trials.

## What the search found

For **ZTF J1637+4917**, the first object in Table 1, we searched 6,535,967
periods using 837 observations spanning 363.109 days. Two adjacent trials
tie at the maximum. Both select exactly the same 15 observations.

| Period | Days | Difference from Table 1 | Absolute frequency error in grid steps |
|---|---:|---:|---:|
| Published | 0.04270769 | — | — |
| First maximum | 0.04270772070 | 2.65 ms | 1.22 |
| Next trial, equal power | 0.04270769559 | 0.48 ms | 0.22 |

We count recovery when the **first** maximum in increasing frequency is
within one frequency step of the target. J1637 misses that rule. Keeping
the next tied trial would change the classification without changing a
single in-eclipse observation. This is a diagnostic of the recovery rule.
The published period itself has finite precision.

![Folded J1637 photometry with a dip at phase zero and two adjacent BLS maxima near the published frequency](j1637.png)

The [plot script](fold.py) refits 18 nearby trials with stock Astropy.
The top panel folds the data at the first maximum. Red marks observations
inside its 86.4-second window. The lower panel shows why the grid order
matters.

For the two synthetic sources, the first maximum recovered the injected
period within 0.25 and 0.50 grid steps respectively. Each fitted window
included all the injected points and no others.

| Test | Days injected | Best period in days | Injected observations |
|---|---:|---:|---:|
| Short | 0.00617 | 0.00617000128 | 41 |
| Long | 0.03457 | 0.03456999192 | 6 |

## Cost of a single search

Across all three searches the SHA-256 digests match for the period grid,
all seven result arrays and the winning transit mask. The selected indices
also match. Each row links to the recorded data.

| Case | Periods | Backend | Wall (s) | CPU (s) | Peak RSS (MiB) |
|---|---:|---|---:|---:|---:|
| short | 1,095,001 | [Astropy](astropy-short.json) | 16.77 | 14.18 | 137.0 |
| short | 1,095,001 | [Rastropy](rust-short.json) | 3.83 | 3.41 | 158.6 |
| long | 6,570,001 | [Astropy](astropy-long.json) | 391.26 | 373.09 | 513.0 |
| long | 6,570,001 | [Rastropy](rust-long.json) | 85.18 | 52.18 | 573.1 |
| j1637 | 6,535,967 | [Astropy](astropy-j1637.json) | 483.55 | 466.07 | 515.4 |
| j1637 | 6,535,967 | [Rastropy](rust-j1637.json) | 97.88 | 62.30 | 575.3 |

These are single exploratory runs on a shared three-vCPU Linux x86-64
host. Processes were pinned to one logical CPU each. Some runs overlapped
other searches and tests, especially on the Rust runs. Use the CPU times
to see how much scheduling affected wall time. These measurements cannot
establish a stable speedup or predict the cost of the full survey.

The clock covers scope entry and exit, one call to Astropy's fast likelihood
power method with oversampling 10, the first maximum and its transit mask.
It excludes imports, data preparation, model construction, grid creation
and hashing. Peak resident memory covers the entire process. Each Rust run
requires one accepted call, zero declines and restored bindings. The
[scope](../../transit-search.md) still materializes all seven result arrays.

## Inputs and assumptions

- Equation 1 gives a frequency step of 0.0005 divided by the product of
  maximum period and observed time span, in days. Start at the minimum
  frequency and include the upper endpoint if it falls on the grid. The
  two bands are 0.004–0.01 and 0.01–0.1 days. Starting at 0.0005 days,
  increase duration by 0.1 dex up to the respective ceilings of 0.003
  and 0.008 days. That gives 8 and 13 durations. Neither ceiling is an
  exact grid point. We chose the endpoint convention, objective, weights
  and oversampling for this experiment.
- Each injection uses 300 samples spanning exactly 365 days, with uniform
  random interior times and Gaussian flux noise of standard deviation
  0.01 around unity. Both use seed 421, a box depth of 0.4, a width of
  0.001 days and a center 0.002 days after the start. These deliberately
  strong signals test the code. Two successes cannot estimate completeness.
- The [frozen extract](j1637.csv) comes from the
  [NASA/IPAC IRSA ZTF light curve service](https://irsa.ipac.caltech.edu/docs/program_interface/ztf_lightcurve_api.html)
  at the Table 1 coordinates. We selected unflagged observations within
  365 days of the earliest unflagged HJD and kept only the five columns
  used by the script. Each exposure appears once. We aligned the g, r
  and i medians to the r median as in §3.1, negated magnitudes so
  eclipses are dips and used equal weights. We used relative HJD,
  without a time-scale conversion or epoch comparison.
- The live archive may change. The original response had SHA-256
  `3c5ffbec726ac0145bb040d5a6a8de394f231e0b4900113db68e5321e076bc4a`.
  The [original query](https://irsa.ipac.caltech.edu/cgi-bin/ZTF/nph_light_curves?POS=CIRCLE+249.43121+49.294556+0.000416667&FORMAT=CSV&BAD_CATFLAGS_MASK=32768)
  used a 1.5 arcsec radius. The frozen extract gives the same input
  hash as the original response after preparation.

This tests the period search on a selected object in its published band.
It does not recreate the DR3 selection, survey-wide filtering, visual
vetting or observing cadence of the original sample. There was no CUDA
device for a cuvarbase comparison. A survey decision needs a larger
known-binary sample, realistic injections in both retained and excluded
light curves, null controls, explicit tie and harmonic rules, and repeated
timings under fixed resource budgets.

## Reproduce

From the repository root in the locked Linux environment with a release
build, run the [driver](../../../benchmarks/keller_bls.py) in separate
processes. Use an available CPU number on your machine.

```sh
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
study=docs/benchmarks/keller-bls
out=$(mktemp -d)
for backend in astropy rust; do
  for band in short long; do
    taskset -c 0 python -m benchmarks.keller_bls "$backend" "$band" > "$out/$backend-$band.json"
  done
  taskset -c 0 python -m benchmarks.keller_bls "$backend" long \
    --j1637 "$study/j1637.csv" > "$out/$backend-j1637.json"
done
python "$study/verify.py" "$out"
python -m pytest -q tests/test_keller_bls.py
PYTHONPATH="$PWD" uv run --no-sync --with matplotlib==3.11.2 python "$study/fold.py"
```

For a fast synthetic smoke test add `--baseline 1` to an injection command.
Changing the baseline changes the sample and grid. The tests check the
archived pairs and independently recompute the tied windows.
