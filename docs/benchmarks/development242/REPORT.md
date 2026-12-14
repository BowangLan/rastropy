# CCDProc · building a master bias from six exposures

With clipping enabled and CCDProc's default reducers, reading six FITS
files and combining them took **7.53 s with Rastropy versus 10.10 s with
Astropy**. The median speedup was **1.34×** with a 95% bootstrap interval
of **1.28–1.42×**. The fastest full-image configuration used named mean
and standard deviation with Rastropy. It took 6.68 s. None of the 18
comparisons cleared the 100× threshold.

[All measurements](METRICS.md) · [Interactive timings](timings.html) ·
[Parity and failures](PROOF.md) · [Offline verification and replay](REPRODUCE.md) ·
[Audit](AUDIT.json)

## How to use the original imports

The [CCDProc combine interface](https://ccdproc.readthedocs.io/en/latest/api/ccdproc.combine.html)
accepts a sequence of images. If `frames` contains the six CCDData
objects, wrap the existing call in the public context.

```python
import ccdproc
from rastropy import accelerate_sigma_clip

with accelerate_sigma_clip() as run:
    master = ccdproc.combine(
        frames,
        method="average",
        sigma_clip=True,
        sigma_clip_low_thresh=2.0,
        sigma_clip_high_thresh=2.0,
        mem_limit=400_000_000,
    )
print(run.stacks)
```

Each eligible tile uses the new leading-axis Rust implementation.
CCDProc retains ownership of image subdivision, averaging, uncertainty
propagation and final assembly. The [standalone example](../../sigma-clip.md#exposure-stacks)
uses an existing `SigmaClip` instance. `rastropy.stats.sigma_clip` uses
the same guarded implementation directly. No application patch runs
on package import.

## Why test two implementations in Astropy?

The [Astropy CCD guide](https://www.astropy.org/ccd-reduction-and-photometry-guide/v/dev/notebooks/01-06-Image-combination.html)
describes combining images. In
[CCDProc 2.5.1](https://github.com/astropy/ccdproc/blob/2.5.1/ccdproc/combiner.py),
enabling clipping in `combine` passes NumPy's masked mean and standard
deviation functions. Calling `Combiner.sigma_clipping` directly defaults
to the strings `"mean"` and `"std"`, which select Astropy's compiled
algorithm. Both do one pass by default. In the measured named variant
we supplied the two strings to `combine`, keeping the rest of the
driver identical.

On a six-frame 512 by 1,024 crop the [stock profile](raw/pilot.log)
attributed 0.245 s of a 0.672 s default combination to the Astropy
call. Changing to the named functions took 0.072 s for the clipping
part of a 0.521 s call. This exploratory profile used 1.8 sigma. It
motivated keeping the faster compiled reference as a separate comparison.
No profile observation contributes to the timing results.

The [new kernel](../../../rust/src/sigma_axis.rs) computes means and
squared deviations across exposures in frame order. It works on tiles
of 512 independent detector positions. For iterative named calls it
revisits only stacks where a sample was rejected. The
[adapter](../../../src/rastropy/_sigma_axis.py) retains the distinct
mask ownership, returned bound shapes, state updates and `copy=False`
behavior of each API. Finite native C-order arrays qualify under
[specific size, precision and floating-point limits](../../sigma-clip.md#exposure-stacks).
Other callbacks and unsupported inputs follow Astropy.

## Data and estimates

We used the first six bias frames from
[Tollerud and Craig's Palomar LFC archive](https://doi.org/10.5281/zenodo.3254683),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), with ADU
as the input unit. The [plan](design.md) specifies two crops and the
full untrimmed detector, the two-sigma threshold and the six-role
schedule. This is a benchmark choice. It does not prescribe a bias
calibration procedure. Every file call opens all six originals, so
even a small crop pays their read cost.

| Six full frames | Original | Scoped | Speedup and 95% interval |
|---|---:|---:|---:|
| File to master, default callbacks | 10.100 s | 7.527 s | 1.342× [1.282, 1.424] |
| File to master, named functions | 7.701 s | 6.677 s | 1.153× [1.074, 1.259] |
| Standalone clip, default callbacks | 6.527 s | 1.409 s | 4.634× [3.882, 5.190] |
| Standalone clip, named functions | 1.547 s | 0.560 s | 2.761× [2.146, 3.314] |

The original named file workflow and scoped default callbacks were
close, at 1.023× [0.941, 1.131]. For the 1,024-square crop the default
file workflow improved by 1.275× [1.054, 1.363]. The named result at
that size and both 256-square file results were inconclusive under
the control and interval rules. The [complete tables](METRICS.md)
include the time from loaded images, repeats of both stock configurations
and the smaller crops.

The standalone call clips one prepared cube. CCDProc splits the full
images into six tiles and also builds the combined data, mask and
uncertainty. Subtracting standalone times from file times would give a
misleading estimate of the other costs.

To locate the remaining work, a [separate diagnostic](profile_after.py)
profiled one accelerated file call per configuration. In the
[default call](raw/profile.log), CCDProc's `average_combine` took
4.56 s cumulatively, including 1.91 s in `nanstd` and 1.36 s in
`nanmean`. Clipping took 1.67 s. The named call spent 3.53 s in
`average_combine` and 0.92 s clipping. Each call used six native
tiles and passed the master image and state checks. Profiling and
dispatch tracing add overhead. These two calls help identify work
remaining in the combination step and contribute no timing samples.

Each size uses one warmup per role followed by 12 rounds. Stock and
repeat controls run identical code. The worker uses one logical CPU,
limits numerical pools to one thread and disables tracing in timed
calls. File timings exclude download, import, digest comparisons and
forced collection. Files can be page-cached. Intervals resample
complete rounds 10,000 times. They describe this host, software and
sample only. The process peak includes prior roles and validation.
The input sizes overlap and loaded-image timings sit inside file timings.

## Correctness and release status

Across the full 51,517,440 observations, **1,788,591** fell outside
their two-sigma intervals. The independent integer oracle found 7,057
nonconstant ties. All remained included. The [oracle](oracle.py)
reads the original FITS pixels without Astropy or CCDProc. It computes
the expected rejection mask, low and high bounds, master, uncertainty
and bad-pixel planes. The [proof notes](PROOF.md) distinguish the 17
local solver results from empirical comparisons and assumptions about
floating arithmetic and NumPy reduction order.

All **216 timed pairs and 18 warmup pairs** matched the [separate
stock process](raw/reference.jsonl) and the independent image checks.
Each pair includes one standalone clip and a separate CCDProc file call.
The [journal](raw/measure.jsonl) retains array and metadata digests,
mask ownership, bounds, iteration state, input state and the ordered
six FITSFixedWarning messages per file call. The [audit and replay
tests](raw/verifier.log) passed all 257 cases.

[194 Rust tests](raw/rust.log), [1,804 focused Python tests](raw/focus.log)
and [134 upstream tests](raw/upstream.log) per mode passed. Two upstream
Bottleneck tests were skipped in each mode. The [whole package suite](raw/complete.log)
had **16,977 passes and two failures** in time-series guard state. That
issue remains unresolved. A [separate guard experiment](PROOF.md#when-does-the-state-change)
recorded changes at more than one point in the call. The [strict suite check](raw/strict.log)
rejects this development build.

The [source distribution](rastropy-0.13.0.tar.gz) rebuilt to the same
[68 installed package files](raw/rebuild.json) as the
[measured wheel](rastropy-0.13.0-cp312-cp312-manylinux_2_38_x86_64.whl).
The [source snapshot](source.json) and [test snapshot](tests.json)
pin the inputs. The [first inventory failure](raw/before-inventory/focus.log)
and interrupted run remain available for review.

This exercise covers image combination in a public downstream package.
The [CCDProc recipe](../../workflow-mix.md) includes other calibration
steps and requires a separate complete replay. No new project qualifies
at 100×. The score remains **0 of 10** for a target of nine. The
[103-entry inventory](../../api-inventory.md) remains at 39 guarded,
29 partial and 35 reference entries. The new calls extend existing
functions. These counts cannot establish population coverage.
