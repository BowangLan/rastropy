# Palomar image combination and clipped statistics

**Median combination of six full Palomar exposures took 2.30 s with
Rastropy and 27.63 s with CCDProc, including FITS reads.** The ratio
of median times was 11.99×. The 95% paired resampling interval was
10.89–13.41×. No comparison met the 100× criterion.

[Interactive comparison](timings.html) · [All measurements](METRICS.md) ·
[Parity and open obligations](PROOF.md) · [Reproduction](REPRODUCE.md) ·
[Public API sample](RECURRENCE.md) · [Machine-readable audit](AUDIT.json)

## Using the wheel

[CPython 3.12 wheel for Linux x86-64, glibc 2.38+](rastropy-0.13.0-cp312-cp312-manylinux_2_38_x86_64.whl)
· [Source distribution](rastropy-0.13.0.tar.gz) · [Checksums](SHA256SUMS)

Use a fresh environment to distinguish this development build from
other artifacts carrying version 0.13.0. From the repository root,
run the [small example](example.py) in the pinned CCDProc environment.

```bash
O="$PWD/docs/benchmarks/development244"
C=$(mktemp -d)
cp "$O/consumer.toml.txt" "$C/pyproject.toml"
cp "$O/consumer.lock.txt" "$C/uv.lock"
uv sync --locked --project "$C" --python 3.12.16
uv run --locked --no-sync --project "$C" --with "$O"/*.whl python -B "$O/example.py"
```

The example uses `rastropy.stats.sigma_clipped_stats(cube, axis=0)`
for direct calls. For CCDProc, enter `with rastropy.accelerate_ccdproc():`
and use `ccdproc.combine(frames, method="median", sigma_clip=True)`.
An earlier `from ccdproc import combine` alias continues to use the
original outer loop and can reach accelerated inner methods.
Astropy is a required runtime dependency. See the
[fast-path contract](../../exposure-reductions.md) for layouts and limits.

## Measurement

The [design](design.md) follows the [Astropy CCD reduction guide](https://www.astropy.org/ccd-reduction-and-photometry-guide/v/dev/notebooks/01-06-Image-combination.html)
and CCDProc's [public combination interface](https://docs.astropy.org/projects/ccdproc/en/latest/api/ccdproc.combine.html).
The six [Palomar LFC bias frames](https://doi.org/10.5281/zenodo.3254683)
are from Tollerud and Craig, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The three sizes contain 393,216, 6,291,456 and 51,517,440 actual detector
measurements. The smaller crops overlap the full detector. Summing
the rows would double-count data. The largest case includes 1,788,591
rejected samples and 7,057 nonconstant threshold ties.

| Full 4,128 × 2,080 detector | Stock | Stock repeat | Tile or class methods | Fused | Stock / fused, 95% interval | Control rule |
|---|---:|---:|---:|---:|---:|---|
| FITS to average master | 10.955 s | 9.915 s | 4.286 s | 1.368 s | 8.01× [6.98, 8.38] | Inconclusive |
| Loaded to average master | 10.739 s | 9.709 s | 4.032 s | 1.101 s | 9.75× [8.44, 10.72] | Inconclusive |
| FITS to median master | 27.633 s | 28.801 s | 5.600 s | 2.305 s | 11.99× [10.89, 13.41] | Faster |
| Loaded to median master | 27.225 s | 28.530 s | 5.361 s | 1.982 s | 13.74× [12.69, 14.77] | Faster |
| Clipped statistics on a prepared cube | 7.523 s | 7.743 s | 2.214 s | 1.898 s | 3.96× [3.21, 4.44] | Faster |

The timings are medians over eight balanced rounds on one pinned CPU.
The file measurements include reading six FITS files from the local
filesystem, cropping, clipping, combining, propagating uncertainties,
materializing the result and entering and leaving the scope. Each loaded
interval is inside its corresponding file interval. The statistics job
uses separate contiguous strips of a prepared float64 cube. Imports
are excluded. The page cache can be warm. Each ratio divides medians,
so nested medians need not add up to the overall median.

The [timing journal](raw/measure.jsonl) contains 288 timed calls and
36 warmups. The [plan manifest](raw/plan.sha256) pins source, release
artifacts, reference and admission records, and a verifier template.
All samples are retained. The reference repeat differed from stock by
more than the allowed 5% for full-frame averaging. Both average
estimates therefore remain inconclusive even though the fused method
was faster in every paired round. For statistics the improvement over
stock passed the directional rule. The incremental gain over the
scoped class methods was inconclusive.

The primary intervals resample whole rounds 10,000 times.
A [sensitivity check](raw/sensitivity.json) also enumerates all 16,777,216
ordered eight-round resamples via 6,435 weighted combinations. No strict
100× verdict changed. These intervals measure within-run variability.
They do not establish reproducibility on another machine.

## Where time went

The [separate profile](raw/profile.log) witnessed one Rust call per
full-frame combination, and 17 for the strip-based statistics job.
The fused implementation converts detector samples, clips and reduces
in bounded scratch space, avoiding CCDProc's per-tile object construction.
It still reads every selected pixel, computes uncertainties and returns
ordinary CCDData objects. Routing median combination through the whole
list was 2.43× faster than using the accelerated tile methods alone.

For full-detector averaging, 100× would require 110 ms total. The
observed median before combination alone was 279 ms, including scope
entry and loading. Keeping that part fixed caps the ratio at about 39×
even with instantaneous combination. This conditional bound applies
only to this workload and build. Median combination still spent most
profiled time in the Rust call. FITS acceleration was exercised
separately in the calibration checks.

## Validation and unresolved scope

* The [reference process](raw/reference.jsonl) ran without Rastropy.
  Its 12 observations and [24 candidate observations](raw/gate.jsonl)
  passed the independent detector check. All measured results matched
  on the saved numerical, input, metadata and warning fields. Sum
  combination was checked outside the timings.
* The [14-image check](raw/calibration.json) compared 27 stages,
  16 warnings and two byte-identical, 17,841,600-byte FITS products
  after calibration of g- and i-band crops. It covered stock,
  CCDProc acceleration alone and combined CCDProc and FITS acceleration.
* The [installed-wheel suite](raw/complete.log) passed 17,377 tests
  and 389 subtests. Two CCDProc modules were skipped in the base
  environment. The [consumer suite](raw/consumer.log) ran them with
  772 total passes. Each [upstream run](raw/upstream.log) had 134 passes
  and two optional skips. There were 198 [Rust passes](raw/rust.log).
  The test groups overlap. The [rebuild](raw/rebuild.json) matched all
  70 installed package payloads.
* [Proof obligations](PROOF.md) separate 27 machine-checked lemmas
  from finite tests and unresolved assumptions. The [initial verifier
  test](raw/setup/negative-controls.log) had stale archive counts and
  a placeholder from the previous experiment. Those test expectations
  were corrected before timing. The [preflight tests](raw/negative-controls.log)
  and [266 verification tests](raw/verification.log) passed. There
  was one timing run.
* [85 recurring public names](RECURRENCE.md) passed selected examples
  in both modes. Of these, 70 share the Astropy callable or bound method.
  This does not establish native API coverage. The [engineering
  inventory](../../api-inventory.md) remains at 39 guarded, 29 partial
  and 35 delegated entries. The CCD work measures stages of one family.
  There is no qualifying full-project speed vote. The
  [ten-project target](../../workflow-mix.md) remains open.
