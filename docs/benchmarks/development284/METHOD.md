# CCD reduction and propagation experiment

Use a clean full clone on Linux x86-64, with Rust, uv, curl and unzip available.
For one host use the same new directory for all four invocations. Set `CPU`
to pin a different available logical CPU. The public jobs use separate hosts
per tier. Compare processes within a tier only.

```sh
study=docs/benchmarks/development284
out=$(mktemp -d)
for case in guide medium large super
do
    bash "$study/measure.sh" "$out" "$case"
done
```

## Work and population

One whole workflow from the existing ten-project panel is in scope. Use the
[CCDProc reduction toolbox](https://github.com/astropy/ccdproc/blob/f078a443076ad87ba4bf9250d525f0c9ff68c3cf/docs/reduction_toolbox.rst#L39-L339)
and the [original source and output contract](../development267/README.md).
This runs 31 statements, including both cosmic ray algorithms, with pinned
random inputs. Do not change the input size to favor the accelerated part.

Also time the existing reduction of Palomar LFC exposure `ccd.043.0.fits`
from [Zenodo 3254683](https://doi.org/10.5281/zenodo.3254683), including
deviation, gain, median cleaning, overscan and trim. Select 512 × 544,
1536 × 1568 and the full 4128 × 2080, retaining the rightmost 32 overscan
columns. The optional `LFC_FRAME` environment variable can point at a cached
copy. The worker validates the SHA-256, FITS geometry and gain in either case.
These nested views of one detector are correlated. They contribute no new
votes. Separately time just `ccdproc.gain_correct` on the same inputs with
the error plane precomputed using `create_deviation` and a 5 electron
read-noise assumption. This isolates one public downstream operation.

## Design fixed before measurement

* Use the locked CCDProc 2.5.1 consumer with Python 3.12.16. Each arm runs
  in its own long-lived interpreter, on one logical CPU with thread pools
  limited to one. Only one worker does work at any time. Stock and control
  never import Rastropy. Compare two Rust release wheels built locally from
  the same Cargo lockfile. Previous runs the CCDProc scope at `f6b421c`.
  Current runs that scope plus the new uncertainties scope. Check dispatch
  and restoration on every call. The comparison estimates the joint effect.
* One full warmup batch per arm. Use the [fixed balanced order](../development275/schedule.py)
  with 32, 16, 12 and 8 measured rounds respectively. Each visit has three
  guide calls or one detector reduction followed by five, two or one gain
  calls from medium to super. Use the arithmetic mean wall time of a batch as
  one observation. Preserve process CPU times and cumulative peak worker RSS
  in KiB, including setup and verification. RSS cannot be attributed to gain
  alone. No timing outlier removal or post hoc choice of round count.
* Include scope entry and exit, computation and the original reduction
  observer's output copies. For the isolated gain call stop after scope exit,
  before copying results. Exclude interpreter startup, file reads, compilation,
  explicit garbage collection, allocator trimming between visits and digest
  comparisons. Compare each call including warmups with the first stock
  observation on that host. Require exact hashes for every named NumPy file,
  including the serialized state, and matching warning classes and text.
  Unchanged inputs and method bindings are checked independently.
* Primary speed is the median of within-round stock/current wall ratios.
  Also report stock/control and previous/current. Resample whole rounds
  with replacement 10,000 times, using NumPy default_rng seed 2842026,
  and report the 2.5 and 97.5 percentiles of the median. Require the entire
  stock/control interval inside 0.95 to 1.05 for a controlled conclusion.
  Call a gain only for median above 1.05 with lower bound above 1, and
  a regression only for median below 0.95 with upper bound below 1.
  Only a controlled guide lower bound of at least 100 can qualify.
  These descriptive intervals omit between-host variance, temporal
  autocorrelation and multiplicity. They do not estimate adoption.
