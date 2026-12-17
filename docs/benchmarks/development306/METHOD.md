# CCDProc detector noise and complete reductions

Use the same [guide and detector observation](../development287/METHOD.md),
[31 guide statements](https://github.com/astropy/ccdproc/blob/f078a443076ad87ba4bf9250d525f0c9ff68c3cf/docs/reduction_toolbox.rst#L39-L339),
[consumer lock](../development267/consumer/uv.lock) and
[observer](../../../benchmarks/ccd_reduction.py). The guide includes both
cosmic ray removal algorithms. Only the complete guide represents CCDProc
in the ten-project comparison. A repeat replaces one measurement.

Use overlapping cuts of [Palomar LFC ccd.043.0.fits](https://zenodo.org/records/3254683),
including 32 overscan columns. Run deviation estimation, gain correction,
11 × 11 cosmic ray cleaning, overscan correction and trimming. Also time
[create_deviation](https://docs.astropy.org/projects/ccdproc/en/latest/api/ccdproc.create_deviation.html)
on the original read-only counts with 1.1 electrons per ADU and 5 electrons
read noise. Include unit construction and both acceleration scopes. No
extra population weight for these cases.

| Size | Image | Pixels | Paired rounds | Reductions per visit | Separate deviation calls per visit |
|---|---|---:|---:|---:|---:|
| Guide | Upstream example | — | 32 | 3 | 0 |
| Medium | 512 × 544 | 278,528 | 16 | 1 | 5 |
| Large | 1536 × 1568 | 2,408,448 | 12 | 1 | 3 |
| Super | 4128 × 2080 | 8,586,240 | 8 | 1 | 2 |

## Protocol fixed before timing

* One single-threaded worker at a time on the same logical CPU for
  each size. Two independent stock processes never import Rastropy.
  Previous (`be2e3f8a663e0480b674f8917a0689b93b27e9a1`) and current
  are isolated release builds with the same compiler and dependency
  locks. Both use `accelerate_ccdproc()` and `accelerate_uncertainties()`.
* Trace one warmup visit per process. Use the [balanced order](../development275/schedule.py)
  for measured rounds. Each visit does reductions then isolated calls.
  Time wall and process CPU from before scope entry through restoration.
  Include reduction observations. Exclude individual deviation observations,
  setup, downloads, imports, builds, collection, heap trimming and checks.
  Report cumulative process peak RSS including observers and earlier calls.
* Require each call including warmup to match the first stock output
  hashes for every named array, serialized state and warning type and
  message. Check scoped counters, restoration, source snapshots and
  isolated output ownership. Retain the [observer limits](../development284/PROOF.md).
  Compare within a host because guide results can vary between machines.
* Use the [paired analysis](../development284/analysis.py). Average
  wall time within a visit. Report medians of within-round ratios with
  95% percentile limits from 10,000 whole-round bootstrap resamples
  (NumPy default_rng seed 2842026). Keep all rounds. Require the entire
  stock/control interval within [0.95, 1.05] for a speed verdict. A gain
  requires median above 1.05 and lower bound above 1. A regression
  requires median below 0.95 and upper bound below 1. Otherwise report
  inconclusive. Only a stable guide with stock/current lower bound at
  least 100 qualifies. Intervals assume exchangeable rounds, exclude
  population and host variation and have no multiple comparison correction.

## Reproduce

Use a full Git clone at the measured revision on Linux x86-64 with AVX2,
uv, Rust, curl, unzip, a C compiler and sufficient memory for four workers.
Optional `LFC_FRAME` points to an existing extracted FITS file. The input
hash is checked in both cases.

```sh
out=$(mktemp -d)
for tier in guide medium large super
do
    bash docs/benchmarks/development306/measure.sh "$out" "$tier"
done
```
