# Does the wheel you download reproduce the searches?

[Install with uv](../../wheels.md) · [Public files](https://github.com/BowangLan/rastropy/releases/tag/preview-20261221-b6811fd)
· [Build checks](https://github.com/BowangLan/rastropy/actions/runs/50703734838)
· [SHA-256 manifest](../../releases/preview-20261221-b6811fd/SHA256SUMS)

## What has been checked

We fetched all nine wheels, `timeseries.txt` and `SHA256SUMS` from the
public download URLs without credentials. All eleven files matched the
build artifacts and local release files byte for byte. On Linux x86-64
we installed the public URLs with uv 0.13.13 on standard CPython 3.11.18,
3.12.16 and 3.13.18. Each interpreter passed `doctor`, the installed
file checks, the [84-series ZTF example](../../../examples/ztf_blocks.py)
and the [long-series and grid checks](../../../scripts/check_timeseries_wheel.py).
One shared consumer lockfile selected the correct wheel on each Python
version. The [build records](../../releases/preview-20261221-b6811fd/builds.json)
identify each [source](https://github.com/BowangLan/rastropy/tree/b6811fd329935f35aeb3ea7221e571f1f678d418),
native job, ZIP archive and public download.

For [J1637+4917 in the first year](../eclipse_grid/README.md), the
Linux x86-64 CPython 3.12 download reproduced the entire
[archived result](../eclipse_grid/j1637.json), including the two
equal peaks on its 6,535,967-period grid and their identical 15-epoch
masks. That comparison uses the earlier Astropy fingerprints.
The separate checks below also run Astropy on the installation host.

## Results from the public downloads

The [fresh install comparison](https://github.com/BowangLan/rastropy/actions/runs/50708239263)
passed all nine combinations. We installed from the public URLs on
each runner, checked the 175 files per wheel and verified all 3,346
boundaries from 84 ZTF series. The two single-epoch series went back
to Astropy as expected. Each platform then ran the entire first-year
J1637+4917 grid twice on Python 3.12, first with Astropy alone and
then with the scoped search.

| Host and job | Python versions tested | All 6,535,967 trials vs. local Astropy | Record |
|---|---|---|---|
| [Linux x86-64](https://github.com/BowangLan/rastropy/actions/runs/50708239263/job/156472609030) | 3.11.18, 3.12.3, 3.13.18 | Match | [JSON](x86.json) |
| [Linux ARM64](https://github.com/BowangLan/rastropy/actions/runs/50708239263/job/156472609246) | 3.11.18, 3.12.3, 3.13.18 | Match | [JSON](arm.json) |
| [Apple Silicon](https://github.com/BowangLan/rastropy/actions/runs/50708239263/job/156472609268) | 3.11.9, 3.12.10, 3.13.17 | Match | [JSON](apple.json) |

Every scoped search took the native route once on one CPU and
restored the original bindings. Both equal maxima (indices 974,220 and
974,221) selected the same 15 detections. The first peak missed the
published period by the one-step rule. The other passed. See the
[period offsets](../eclipse_grid/README.md).

The two ARM hosts agreed with each other. On x86-64 all recorded
scientific fields agreed with the earlier comparison. **Only the
`transit_time` array digest differed across architectures**, including
in the unmodified Astropy results. These checks do not compare speed
across hosts.

### How big was the ARM difference?

In the [reconstruction](rounding.json), **1,224,994 of 6,535,967**
transit times differed. The largest absolute difference was
2⁻⁵⁶ days, about **1.2 picoseconds**. Neither tied maximum changed.
Applying the same Astropy window formula on Linux x86-64 to the two
arrays changed **zero** of 1,025,319,978 membership decisions across
all affected periods and all 837 measurements. This last calculation
holds the mask arithmetic fixed. Only the winning masks were also
compared directly across native hosts. The result does not bound how
large differences can be on other inputs or near strict inequalities.

1. [Regenerate the Linux arrays](clock_arrays.py) with the installed
   CPython 3.12 preview and require the full result to match the
   original x86-64 Astropy record.
2. [Reconstruct each center](rounding.py) from the start bin `i`,
   bin spacing `s`, duration `d` and period `p`. With a zero time
   origin the center is `(i × s + d/2) mod p`. The allowed bins
   satisfy `0 ≤ i ≤ ceil(p/s) + 10 − d/s` with the width in whole
   bins. All centers before the remainder are less than `2p`.
   Try both the reported time and that time plus the period.
   Require a legal integer bin that reproduces the original time
   byte for byte. Inferring wrap solely from `time < d/2` failed on
   9,998 trials because the final padded window can start beyond
   the nominal wrap point.
3. Instead of rounding the product and then the sum, evaluate the
   exact rational sum of products of the binary64 inputs and round
   once before taking the remainder. The reconstructed SHA-256
   equals **both** recorded ARM digests. A [second reconstruction](round_scalar.py)
   using CPython 3.13 `math.fma` per trial gives the same result.
   Thus this change in rounding suffices to account for these
   observations. It does not prove which instructions ran.
4. Recompute the [strict transit masks](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/periodograms/bls/core.py#L629-L630)
   for each changed time. The [tests](../../../tests/test_transit_time_rounding.py)
   include an example where shifting the center really does change a
   membership decision and a wrapped time from this search.

From the checkout, substitute the absolute paths to two environments
installed with the [public requirements](../../wheels.md). Use an
empty temporary directory. This creates about 150 MiB of arrays.

```sh
work=$(mktemp -d)
export PYTHONPATH="$PWD"
module=docs.benchmarks.release_replay
"$PY312" -BPs -m "$module.clock_arrays" "$work/arrays"
"$PY312" -BPs -m "$module.rounding" "$work/arrays" "$work/rounding.json"
cmp "$work/rounding.json" docs/benchmarks/release_replay/rounding.json
"$PY313" -BPs -m "$module.round_scalar" "$work/arrays"
```

## Public install on each platform

The [workflow](../../../.github/workflows/public-wheels.yml) runs on
Linux x86-64, Linux ARM64 and Apple Silicon. The
[installation script](public.sh) compares the public requirements file
with the committed bytes, installs each matching URL without building
from source and checks all 175 files apart from the regenerated RECORD
against a second download of that wheel. The
[verification code](public.py) compares the download digest with the
independently recorded digest. This verifies file identity relative
to the recorded artifacts. It assumes the build and records are trusted.

The pass conditions are fixed before the hosted replay.

- For each Python version, check the runtime, two 4,096-sample
  Gaussian curves, the two 100,009-trial grids and both routes
  of the observed Blocks job. Require the 3,346 original boundaries
  and the two single-epoch delegations among 84 calls.
- On Python 3.12 run stock Astropy in a fresh interpreter without
  importing Rastropy. Run the scoped call separately with the
  installed wheel. Use all unflagged measurements from
  [the same first year](../keller-bls/README.md) and the original
  long-period grid and durations. Require native dispatch, restoration,
  unchanged model and inputs, complete period and fitted field agreement
  by SHA-256, including layouts, decision, winning mask and every
  equally high maximum on that host. Require the published one-step
  score and tied membership from the earlier record.
- Compare the scientific fingerprints between platforms separately.
  The original Astropy binaries can use different rounding on ARM.
  See the [contraction example](../arm_timeseries/README.md).
  A mismatch across processors does not by itself establish a mismatch
  with the installed reference. Do not infer timing or universal
  binary64 equivalence from these checks.

### Why the initial macOS job failed

The [first comparison](https://github.com/BowangLan/rastropy/actions/runs/50706369251)
passed on both Linux hosts. After both macOS searches completed, the
verifier rejected the three platform strings. Python 3.13 appended
`-Mach-O` to the same `macOS-15.8.3-arm64-arm-64bit` reported by
3.11 and 3.12. The [original macOS record](apple-initial.json) retains
all three values. The [Linux ARM64](arm-initial.json) and
[Linux x86-64](x86-initial.json) records come from the same attempt.

The corrected check allows that exact optional suffix on macOS.
It checks the Rust target against the selected wheel, and new runs
record and compare the OS, kernel release and CPU architecture
separately across the three interpreters. The [offline tests](../../../tests/test_public_wheel_replay.py)
replay the initial records under the corrected rule. For this input
all fitted fields agreed with local Astropy. Across processors, the
`transit_time` digest on each ARM host differed from x86-64. Both
maxima, their 15 observations and the first-peak miss were unchanged.
The initial macOS job remains recorded as failed.

## Check many stars on Linux x86-64

**All 97 stars matched the earlier Astropy results.** The Linux
x86-64 CPython 3.12.16 build searched two period ranges per source.
The wheel used in this replay was the build artifact. Its SHA-256 and
bytes matched the public `b6811fd` download. The installed package
matched the archive before and after the run.

| Archived observations | Stars | Periods | Rust grids | Grids sent to Astropy |
|---|---:|---:|---:|---:|
| [Known binaries](../bls_screen/README.md) | 33 | 428,950,215 | 66 | 0 |
| [Gaia candidates](../eclipse_budget/REPORT.md) | 64 | 790,775,640 | 127 | 1 |
| **Total** | **97** | **1,219,725,855** | **193** | **1** |

The [journal](survey.jsonl) records the input hashes, installation,
dispatch and one result digest per source, plus the CSV row digest
for each Gaia candidate. The [verifier](verify.py) compares these
with results from the original, independently measured stock calls.
The checks include power, fitted fields, peak indices and membership
masks. For Gaia DR2 `1187117793700269952`, **2,398** of 1,902,403
short-band trials had no fit. The complete band ran in Astropy.
We check their exact indices and negative-infinite power and exclude
only [the six unwritten values](../../transit-search.md#trials-without-a-valid-fit)
at each such trial.

These checks establish agreement on the archived inputs with this
software and hardware. They cannot establish equality on every
possible light curve. We paused and resumed the same process under
memory pressure. This run contributes no timing estimates. For
paired measurements use the [33-star study](../bls_screen/REPORT.md)
or the [64-star study](../eclipse_budget/REPORT.md).

### Verify the results offline

From a [synced checkout](../../../README.md#install-with-uv), check
the existing records and exercise the [negative tests](../../../tests/test_survey_replay.py).

```sh
uv run --locked --no-sync python -m docs.benchmarks.release_replay.verify
uv run --locked --no-sync pytest -q tests/test_survey_replay.py
```

### Rerun all 194 grids

On Linux x86-64 with glibc 2.28 or newer, start at the repository
root. Allow several gigabytes of free memory. Use a fresh environment
to keep the installed release separate from the development build.
The [runner](run.py) never overwrites a journal.

```sh
out=$(mktemp -d)
url=https://github.com/BowangLan/rastropy/releases/download/preview-20261221-b6811fd
file=rastropy-0.13.0-cp312-cp312-manylinux_2_28_x86_64.whl
curl -fL "$url/$file" -o "$out/$file"
echo "27780a853804d9e98f5abf89cb1096b1d478f8974a103f248be68c7a69535d2c  $out/$file" | sha256sum -c -
uv venv --python 3.12.16 "$out/env"
py="$out/env/bin/python"
uv pip install --only-binary :all: --python "$py" "$out/${file}[timeseries]"
uv pip check --python "$py"
export PYTHONPATH="$PWD"
"$py" -BPs -m docs.benchmarks.release_replay.run "$out/$file" "$out/replay.jsonl"
"$py" -BPs -m docs.benchmarks.release_replay.verify "$out/replay.jsonl"
```

The verifier allows a different host description on this platform.
It requires the pinned Python version, reference modules, wheel,
native code and observation hashes. The original journal also has
a fixed file hash. Use a separate output for a new run.
