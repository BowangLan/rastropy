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
in the unmodified Astropy results. This records a difference in the
array. Digests alone cannot give its size or locate individual changed
entries. These checks do not compare speed across hosts.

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

[run.py](run.py) checks an installed wheel against its file contents,
then repeats both ranges for each of the
[33 known binaries](../bls_screen/README.md) and the
[64 Gaia stars](../eclipse_selection/METHOD.md) with their original
photometry. Each completed source adds one row to a new journal.
Check all 97 before reporting a result. The second study ignores
only Astropy's six unwritten entries at a trial without a valid fit
and checks the exact indices of those trials. All applicable
whole-band fallbacks remain part of the run.

This run is for checking answers. For paired measurements use the
[three-way comparison](../bls_screen/REPORT.md) or the
[CSV budget protocol](../eclipse_budget/METHOD.md).
