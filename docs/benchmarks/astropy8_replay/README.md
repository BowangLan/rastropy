# Checking two time-series methods against Astropy 8.0.3

This is a separate compatibility experiment for
[Bayesian Blocks](https://docs.astropy.org/en/v8.0.3/api/astropy.stats.bayesian_blocks.html)
and the [fast box least squares periodogram](https://docs.astropy.org/en/v8.0.3/api/astropy.timeseries.BoxLeastSquares.html).
The [full release](../../wheels.md) targets Astropy 7. The optional
build has the same package name and public entry points for the two
methods. It uses Astropy 8.0.3 for the rest of the Astropy interface.
Use a separate environment for each build.

## Try the Astropy 8 preview

Download a [compiled wheel](https://github.com/BowangLan/rastropy/releases/tag/timeseries8-20261221-7e4200f)
with uv in an empty directory. No local Rust installation is needed.
Use standard CPython 3.11, 3.12 or 3.13 on Linux x86-64, Linux ARM64 or
Apple Silicon. Check [platform requirements](../../wheels.md#check-your-platform).

```sh
uv venv --python 3.12
uv pip install --only-binary :all: -r https://github.com/BowangLan/rastropy/releases/download/timeseries8-20261221-7e4200f/timeseries.txt
.venv/bin/rastropy doctor
```

Run the [same example](../../wheels.md#check-the-selected-implementation)
with `.venv/bin/python` or check your existing script with
`.venv/bin/rastropy profile --scope transit-search my_analysis.py`.
Profiling executes the script. Use `--scope bayesian-blocks` for Blocks.
Keep the [nine URLs and hashes](../../releases/timeseries8-20261221-7e4200f/builds.json)
with your analysis. A local version label, `0.13.0+astropy8`, distinguishes
the preview. Installing it replaces a full installation in the same
environment.

## What did the builds agree on?

Every [native build job](https://github.com/BowangLan/rastropy/actions/runs/50724058338)
compared an installed wheel with its own Astropy 8.0.3. Each link below
opens the machine-readable comparison. Counts refer to the tests run
on **one** interpreter. x86-64 also exercises the vectorized window
filter and additional binding tests.

| Host | Python 3.11 | Python 3.12 | Python 3.13 | Tests passed per build |
|---|---|---|---|---:|
| Linux x86-64 | [3.11.18](x86311.json) | [3.12.3](x86312.json) | [3.13.18](x86313.json) | 2,113 |
| Linux ARM64 | [3.11.18](arm311.json) | [3.12.3](arm312.json) | [3.13.18](arm313.json) | 1,539 |
| Apple Silicon | [3.11.9](apple311.json) | [3.12.10](apple312.json) | [3.13.17](apple313.json) | 1,539 |

On each host both the direct and scoped Blocks calls matched the
reference on 27 synthetic curves. Of 48 BLS grids, Rust processed 46.
Two grids contained a period with no fit. In both cases the **entire
call** went to Astropy. The accelerated searches matched the reference
on all defined fields, the winning period and the eclipse mask.

All nine builds also matched their installed Astropy on **1,610 fits**
for 805 of the 823 infrared sources with sufficient observations. Each
result contained 13,349 edges. Of the two-band fits, 1,538 had at least
one interior change. Each implementation wrote the same prediction file
as the other two on its host. Across hosts we observed one fingerprint
for the block edges but three for the prepared measurements and three
for the output CSV. Agreement within a host does not guarantee identical
files across CPUs. Record the hardware and Python environment along
with your input files.

From the main development checkout, verify the [catalog](catalog.py),
platform and interpreter identities, release file checksums and recorded
scientific comparisons offline with

```sh
uv run --locked --no-sync python -B -m docs.benchmarks.astropy8_replay.catalog
```

To exercise the public downloads on your own system use
`bash docs/benchmarks/astropy8_cost/measure.sh "$(mktemp -d)/check" --install-only`
from a clean checkout. This creates three new virtual environments.
The [installer check](public.py) compares each of 18 installed files
to the archive, excluding the index rewritten by uv. It retains runtime
CPU features separately from the build flags and repeats the comparisons
above. The [paired study](../astropy8_cost/README.md) checked all
nine downloads and timed both workloads separately on Python 3.12.
It includes the repeat checks, CPU and elapsed times, memory and the
largest difference in score between the nine infrared CSVs.

## Why test a separate wheel?

A dependency upgrade can change the implementation that defines correct
behavior. The [builder](../../../scripts/astropy8/stage.py) selects
the two existing scope factories verbatim, the public Blocks function,
the profiling and benchmarking commands and the shared Rust sources.
The full package keeps its existing constraints. No other accelerated
Python wrappers ship with the preview. For example, `rastropy.table`
resolves to the installed `astropy.table` and the profile command
cannot suggest a Rastropy table scope.

The [build instructions](../../../scripts/astropy8/README.md)
cover a source build. The distribution identifies itself as
`0.13.0+astropy8`. It requires Astropy 8.0.3 and NumPy 2.5.5 on
standard CPython 3.12–3.13, NumPy 2.4.6 on CPython 3.11.
The package build fixes the intended reference. Switching the installed
dependency between 7 and 8 cannot turn an unsupported build into an
accelerated one.

## What changed in the reference?

We compared the three official wheel targets in
[Astropy 7.2.4](https://pypi.org/project/astropy/7.2.4/#files)
and [Astropy 8.0.3](https://pypi.org/project/astropy/8.0.3/#files).
Each wheel uses the CPython stable ABI starting at 3.11. The
[archive index](wheels.json) pins the six downloads and individual
members. These comparisons apply only to those files.

| Target | Bytes in BLS machine code section | Equal section bytes | Equal complete extension |
|---|---:|:---:|:---:|
| Linux x86-64 | 41,319 | Yes | No |
| Linux ARM64 | 38,344 | Yes | No |
| macOS Apple Silicon | 31,184 | Yes | No |

We checked the [Bayesian Blocks implementation](https://github.com/astropy/astropy/blob/v8.0.3/astropy/stats/bayesian_blocks.py)
and the BLS files `core.py`, `methods.py` and `_impl.pyx`. All four
sources are byte-for-byte identical across the six wheels.
The two releases’ [bls.c](https://github.com/astropy/astropy/blob/v8.0.3/astropy/timeseries/periodograms/bls/bls.c)
differ, including changes to braces and whitespace. Their compiled
`.text` or `__TEXT,__text` sections have identical bytes within
each target. The [reader](audit.py) selects those sections without
executing any code from the downloads.

In a checkout with uv, the following downloads missing reference
wheels into a local cache and checks every digest. It uses only the
Python standard library.

```sh
cache=$(mktemp -d)
uv run --no-project --python 3.12 python -IS docs/benchmarks/astropy8_replay/audit.py "$cache"
```

At runtime the preview [checks](../../../src/rastropy/_timeseries_checks.py)
the complete installed BLS extension against its platform-specific
8.0.3 digest. It also checks the installed BLS Python sources or the
Bayesian Blocks source, as appropriate. Installed files and the
import machinery are assumed stable within a process. Thread-local
floating-point controls and the existing method binding checks still
apply to calls. A mismatch delegates to the installed Astropy.
Use `rastropy doctor` and `capture_dispatch(details=True)` to see
why a particular call did or did not reach Rust.

## What must the installed wheel reproduce?

The [workflow](../../../.github/workflows/preview-wheels.yml) builds
the same Rust kernels with the preview’s version label. Each worker
verifies the sdist against the staged source and the installed wheel
against its recorded files, architecture and release flags. We require
a clean virtual environment for every combination of interpreter and
platform.

1. Compare a [ZTF script](../../../examples/ztf_blocks.py) with a
   scoped profile, including the output file, fallback count and
   all 3,346 edges. Check two 4,096-point simulations. Test a BLS
   search crossing the 100,000-period chunk boundary and a second
   one requiring delegation of the entire call.
2. Run the [same-host comparison](probe.py) on 27 quiet, dimming
   and event curves and 48 BLS grids with both objectives, including
   edge cases. Compare the direct and scoped Blocks calls, dtype,
   shape, strides, flags, owners, array bytes and saved inputs.
   For BLS compare the defined fields, selected index and mask.
   At a no-fit period check the period and negative-infinite power.
   The remaining six values are undefined in the original kernel.
   Keep fallback counts separate from native results.
3. Rebuild the [infrared sample](../infrared_survey/README.md)
   of 317,755 exposures around 823 flare hosts. Require the two
   application routes to match the installed Astropy on all prepared
   visits, partitions, decisions and the full output CSV. The
   magnitude conversion can vary across hardware. Use the same
   prepared inputs for each implementation on a host.
4. Check the [preview surface and refusal cases](../../../scripts/astropy8/test_installed.py)
   and the shared numerical, state-restoration, profiling and
   benchmarking suites. Tests for accelerated FITS, cosmology,
   image and Quantity calls belong to the full build.

## What follows from agreement?

The scope selection and archive checks are directly reproducible.
The [Gaussian pruning inequalities](../gaussian_pruning/PROOF.md),
[likelihood screen](../bls_screen/PROOF.md) and
[ARM floating-point analysis](../arm_timeseries/README.md) have
separate arithmetic assumptions. Identical instruction sections
cannot establish equality of dynamically linked code, constants,
environment or every NumPy operation. A common Python source cannot
establish identical behavior on every input either. We require
new numerical comparisons against the installed reference on each
platform. Equivalent treatment of every valid input and future
Astropy releases remains unproved. The Astropy 7 timing figures
in the main README apply to the builds identified in each study.
