# Combining six detector exposures with Rust, Astropy and CCDProc

The full 51.5-million-sample file workflow took **3.67 seconds**
with the new combined scope and **9.60 seconds** with stock CCDProc.
That is a **2.61× speedup**, with a paired 95% bootstrap interval of
**2.35–2.85×**. On the prepared cube, the direct clipped statistics
function ran **3.96× faster** than Astropy. No measured case passed
the 100× criterion.

[All measurements](METRICS.md) · [Interactive comparison](timings.html) ·
[API and examples](../../exposure-reductions.md) · [Proof and limits](PROOF.md) ·
[Reproduce with uv](REPRODUCE.md) · [Audit](AUDIT.json)

## What changed

A [profile of the previous implementation](../development242/raw/profile.log)
showed that CCDProc spent more time in the mean and uncertainty calculation
than in clipping. The two NumPy calls allocated and scanned missing-data
buffers separately. The [new Rust code](../../../rust/src/exposure.rs)
reads a leading-axis stack and an optional byte mask. It computes sums
and counts in exposure order, reuses the means in its variance pass and
returns independent image planes. It can also select per-pixel medians.
No image values are cached between calls.

For [CCDProc](https://docs.astropy.org/projects/ccdproc/en/latest/api/ccdproc.Combiner.html),
wrap existing analysis in the new context. The two-sigma cut used here
is a benchmark choice for six frames. Clipping in `combine` must be
explicitly enabled. Its default functions then use NumPy masked statistics.

```python
import ccdproc
import rastropy

with rastropy.accelerate_ccdproc() as run:
    master = ccdproc.combine(
        frames, method="average", sigma_clip=True,
        sigma_clip_low_thresh=2.0, sigma_clip_high_thresh=2.0,
        mem_limit=400_000_000,
    )
print(run.stacks, run.combinations)
```

The scope includes accelerated clipping and covers unweighted means
and sums with default uncertainty. Original CCDProc and Astropy keep
the image classes, file handling and returned metadata. For an already
loaded cube, use `rastropy.stats.sigma_clipped_stats(cube, axis=0)` or
wrap original Astropy code in `rastropy.accelerate_sigma_clip()`.
The [adapter](../../../src/rastropy/_exposure.py) uses different
paths for fused summaries and calls on mutable objects.

## Measured workflows

The [Astropy CCD guide](https://www.astropy.org/ccd-reduction-and-photometry-guide/v/dev/notebooks/02-04-Combine-bias-images-to-make-master.html)
describes the master-bias workflow. The [Palomar data](https://doi.org/10.5281/zenodo.3254683)
come from Tollerud and Craig, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The main study uses the six original bias exposures, 001–006, at
three overlapping sizes. Each file job opens all six FITS files,
crops, clips and builds the mean image, uncertainty and mask.
The second job starts from the float64 cube and returns clipped
means, medians and standard deviations in 256-row strips. Both apply
one mean/std clipping pass at two standard deviations. The statistics
job uses Astropy's compiled mean/std implementation as the clipping
baseline. Timings include scope entry and exit. They exclude import,
download, digest checks and forced garbage collection. Files may be
page-cached.

| Full detector | Stock | Original calls in clipping scope | Combined scope or local statistics | Stock / combined or local |
|---|---:|---:|---:|---:|
| Files to master bias | 9.602 s | 7.031 s | 3.673 s | 2.615× [2.353, 2.853] |
| Loaded frames to master bias | 9.319 s | 6.711 s | 3.412 s | 2.731× [2.503, 2.969] |
| Cube to clipped statistics | 6.641 s | 2.105 s | 1.675 s | 3.964× [3.483, 4.421] |

Enabling the new combination step on top of clipping improved the
full file call by **1.914× [1.735, 1.965]**. Both versions ran in the
same balanced measurement. The combined scope improved the 1,024-square
file call by 1.933× [1.682, 2.116] over stock. At 256 square pixels,
the file result was inconclusive. Both smaller loaded-frame comparisons
failed the drift rule. The direct statistics path improved on stock
at all three sizes. The [complete results](METRICS.md) include the
repeat controls, CPU times and cumulative memory high-water marks.

The [design](design.md) specifies four roles, one warmup each and
eight balanced rounds per workflow and size. A and B repeat original
calls, C enables the clipping scope and D uses the combined CCDProc
scope or the direct statistics function. The paired bootstrap resamples
complete rounds 10,000 times. A/B is the repeat control for A/C, A/D
and C/D. These intervals describe the observed draws on a single CPU
on this host. An inconclusive result can have a large point estimate
when the repeated original calls drift. We did not exclude any draws.
The nested clock that starts after loading is part of the file call.

Before timing, [a negative control](raw/threshold/check-tests.log)
caught a floating comparison reporting an improvement for a ratio of
exactly 1.05. The [original checker](raw/threshold/before-measure.py.txt)
subtracted one in binary floating point. The [corrected verifier](verify.py)
compares twice the medians as integer nanoseconds by cross multiplication.
The written criterion stayed unchanged. The [preflight](raw/preflight.log)
passed 168 tests, including exact boundaries and altered observations.
The [premeasurement snapshot](raw/before-measure.py.txt) matches the final
verifier after substitution of the [plan digest](raw/plan.sha256).

## How sensitive are the estimates?

The [secondary calculation](sensitivity.py) uses only Python's standard
library. With eight paired rounds, each resample is one of 8⁸ ordered
draws. Each of the 6,435 sorted multisets is weighted by the number
of its distinct permutations. This gives the full distribution of
16,777,216 ratios of resampled medians per comparison, with no random
draw error. It also records how many individual rounds favor the faster
path. The intervals still depend on the same eight rounds and cannot
account for different hosts or workloads. This check was added after
the measurement design and does not replace its decision rule.

The [exact calculation](raw/sensitivity.json) placed the full file
ratio in [2.356, 2.853] and the statistics ratio in [3.503, 4.414].
The accelerated path finished sooner in all eight full-detector rounds
for each task. The largest change in an interval endpoint over all
comparisons was 0.021× or less. No 100× decision changed.

At the measured stock median, a 100× file run would need to finish
within 96 ms. The accelerated median through scope entry, loading
and cropping alone was 260 ms. If that initial interval stays fixed,
even eliminating every subsequent computation would cap the ratio at
36.9× for this input and reader. This is a conditional bound for the
measured implementation. It does not bound a different I/O strategy.

A [separate profile](raw/profile.log) after timing found 1.76 s inside
CCDProc clipping, 1.22 s constructing tile combiners and 1.02 s in
the combination adapter across six tiles. The direct statistics path
spent 0.96 s in the Rust reduction and 0.41 s copying NumPy data.
The [profile driver](profile_after.py) checks the same scientific
results and routes. Profiling includes tracing and verification overhead
and contributes no timing samples.

## What matched

Across 51,517,440 full-detector samples, the [independent integer and
floating calculations](raw/oracle.json) reject 1,788,591 and include
all 7,057 nonconstant ties. The [separate stock worker](raw/reference.jsonl)
and [qualification worker](raw/gate.jsonl) agree on the master bias,
sum, associated uncertainties and all three statistic planes.
Full-detector traces confirm six accelerated CCDProc tiles per call
and 17 accelerated summaries in the direct statistics path. Trace
collection is disabled during timed calls.

All **192 timed calls and 24 warmups** matched the recorded stock
observations and the corresponding independent checks. The
[journal](raw/measure.jsonl) contains their order, clocks, CPU time,
peak memory, array digests, input records and warnings. The
[verification tests](raw/verification.log) passed 234 cases covering
the audit, replay coordinator and resampling calculation.

A separate [14-image integration](calibration.py) uses centered
1,024 × 1,024 crops that exclude the overscan columns. It builds the
bias, subtracts it from three flats in each of two filters, averages
each set, then subtracts bias and applies the matching flat to VV124
exposures 037 and 043. The resulting g and i images are written and
reopened separately. The [stock](raw/calibration-stock.json),
[accelerated combination](raw/calibration-combine.json) and
[combined FITS and CCDProc](raw/calibration-integrated.json) runs
match on 27 stages, 16 ordered warnings and the hashes of the two
17,841,600-byte FITS files. The [product audit](raw/calibration.json)
checks both reloaded images. This untimed calculation tests integration.
It does not validate the calibration for scientific use, detector
noise model, flat normalization choices or observational suitability.

## Release and scope

The [wheel](rastropy-0.13.0-cp312-cp312-manylinux_2_38_x86_64.whl)
and [source archive](rastropy-0.13.0.tar.gz) are development artifacts.
The [rebuild](raw/rebuild.json) produced the same 69 installed package
files. [Source](source.json) and [test](tests.json) inventories pin
the workspace inputs. The [full test suite](raw/complete.log) passed
17,130 tests and 389 subtests with 11 warnings and one skipped optional
CCDProc module. The separate [consumer run](raw/consumer.log) passed
130 CCDProc and 149 Astropy differential tests. The
[upstream comparison](raw/upstream.log) passed 134 tests per mode
and skipped two Bottleneck cases per mode. The suite also includes
[196 Rust tests](raw/rust.log). Previous intermittent time-series
state failures did not recur. Their cause remains open.

The [proof notes](PROOF.md) distinguish 19 local solver obligations
from the differential evidence and unproved equivalence. The
[103-entry inventory](../../api-inventory.md) still has 39 guarded,
29 partial and 35 delegated entries. This work expands existing
Astropy calls and adds an optional downstream adapter. These
measurements do not qualify the entire [CCD reduction recipe](../../workflow-mix.md)
or establish how frequently astronomers use each operation.
The project count remains **0 of 10** at 100×, with nine required.
