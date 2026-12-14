# Detector binning and count maps

**CCDProc took 490 ms to bin fourteen loaded frames, compared with
1,775 ms for the original code.** The measured ratio was 3.62× with a
paired bootstrap 95% interval of 2.52–4.34× over 12 rounds. The frames
contain 120,207,360 observed pixels. Reading and binning one FITS file
took 28.2 ms against 102.0 ms, or 3.62×. Neither result qualifies a
complete project workflow at 100×.

Across nine observed and twelve simulated cases, 13 passed the local
speed screen and eight were inconclusive. Six of those eight had more
than 5% drift between two runs of the untouched reference. All cases
passed the value checks. The fastest accepted comparison was a 13.54×
speedup on a **simulated** 2048² integer image. The same operation on
4096² measured 3.49×. Extrapolation from one size would be misleading.

[All medians, intervals and memory](METRICS.md) · [Interactive comparison](timings.html) ·
[Machine-readable audit](AUDIT.json) · [Parity evidence](PROOF.md) ·
[Replay](REPRODUCE.md) · [Using the API](../../image-blocks.md)

## Why these operations

The [public code survey](../development218/direct_calls.json) found block
replication in two of ten projects and reduction in two CCDProc functions.
[CCDProc](https://github.com/astropy/ccdproc/blob/f078a443076ad87ba4bf9250d525f0c9ff68c3cf/ccdproc/core.py#L1252-L1277)
bins and replicates through the Astropy module.
[Photutils](https://github.com/astropy/photutils/blob/08f0104dacaf205a85692ec64367ff4b861e9981/photutils/background/background_2d.py#L1207-L1211)
imports a function to build its pixel-count map. Both bindings matter
to real clients. These source references motivate the workload. Tests
and measurements use the locked distributions CCDProc 2.5.1 and
Photutils 3.1.1, with source hashes recorded in the raw logs.

The [Astropy reduction](https://docs.astropy.org/en/stable/api/astropy.nddata.block_reduce.html)
and [replication](https://docs.astropy.org/en/stable/api/astropy.nddata.block_replicate.html)
interfaces define the operations. The executable oracle is pinned to
Astropy 7.2.4. Astropy still handles metadata unpacking, argument
normalization and unsupported inputs. The Rust implementation processes
whole rows of each block and has a dedicated two-row integer and floating
path for the common 2×2 case. Replication copies complete pixels, then
rows and planes. Eligible flux-conserving calls divide at low resolution.

## Measurement design

| Family | Included in the clock | Excluded |
| --- | --- | --- |
| Horsehead | 2×2 flux sum or float32 4×4 sum and flux-conserving expansion | FITS read, input conversion |
| CCDProc | Original CCDData client calls, warnings, context entry and exit, output container construction | Frame loading except in the file case |
| Photutils | Original count-map property, with a prepared model or with fresh Background2D construction | FITS read and array setup |
| Simulated | 2×2 integer sums, float32 restoration, 4×4 NaN-aware means or Boolean mask propagation | Seeded image creation and rejection mask setup |

The [Horsehead image](https://github.com/astropy/astropy-data/blob/268364ef8954367a4d3defadd6bf5fc8b1445542/tutorials/FITS-images/HorseHead.fits)
has 893×891 signed pixels. The odd dimensions test trimming. The count
map starts from a 28×28 mesh and crops the replicated array back to the
original shape. The fourteen 4128×2080 unsigned detector images come
from the [LFC collection](https://doi.org/10.5281/zenodo.3254683)
used in the [Astropy CCD guide](https://www.astropy.org/ccd-reduction-and-photometry-guide/v/dev/notebooks/02-02-Calibrating-bias-images.html).
The `night` label denotes this selected batch. Single-frame cases use
`ccd.043.0.fits`. The file timing includes opening the local primary HDU,
scaling unsigned integers and constructing CCDData. It makes no cold-cache
claim. Mean restoration in CCDProc repeats brightness without dividing again.
Photutils measures only the [count map](https://photutils.readthedocs.io/en/stable/api/photutils.background.Background2D.html)
and any explicitly included fit.

There were 468 rounds and 1,734 timed calls across all cases. Two reference
roles execute identical code. The 14 array cases include a direct NumPy
control, two warmup rounds and a seeded shuffle for 31, 21 or 15 measured
rounds at 512², 2048² or 4096². Horsehead uses 31 rounds. The seven
downstream cases perform a correctness pass for each role, then balance
all six role orders for 12–30 rounds. Timings include result construction.
Array comparisons, dispatch tracing and checksum work stay outside the
timed interval. Downstream warnings are captured in every role.

Each worker is pinned to one logical CPU with native thread pools set to
one. The array campaign used CPU 0, clients CPU 1 and the suite rerun
CPU 2. Work overlapped on this shared host. Cache and bandwidth contention,
scheduling and single-machine effects remain relevant. Separate fresh
processes supplied peak RSS for Astropy and Rastropy in the 14 array
cases. Each downstream log gives a combined process peak only.

The ratio is the first reference median divided by the candidate median.
Each 95% interval uses 2,000 paired bootstrap draws over rounds. Faster
requires a ratio above one, an interval entirely above one, a reference
ratio within 5% of one and a median effect exceeding both 5% and twice
the reference drift. Slower uses symmetric directions. All other results
remain inconclusive. These exploratory, per-case intervals have no
multiplicity correction. They use a less stringent stability test than
the complete-project target. No unstable timings were repeated for
selection.

## What limits the result

* A 12.04× ratio for CCDProc single-frame binning fails the reference
  drift screen. Photutils count map alone measured 0.88× and fit plus
  map 1.08×. Neither passes. The CCDProc mean plus replication also has
  an interval crossing one.
* On the simulated 512² flux sum the direct NumPy control took only
  0.88× the candidate time. At 2048² it took 2.36× the candidate time.
  The comparison with Astropy includes differences in algorithm and
  memory access as well as Rust execution.
* The unchanged [ten-project target](../../workflow-mix.md) requires
  nine complete workflows. This study contributes zero votes. Calibration,
  stacking and aperture photometry include other operations. Counts of
  modules, supported functions or repeated frames cannot stand in for
  population-weighted workflow coverage.

## Compatibility checks

The original Astropy block suite passed 26 tests in each of reference,
scoped and local modes. The latter two each recorded 18 Rust and 12
delegated calls. Three selected CCDProc tests passed in each mode and
recorded three native calls when scoped. Photutils passed 119 tests in
each mode with the same single skip for sigma clipping. Eleven tests
recorded 18 native calls in the scoped run. The [full rerun](raw/complete.log)
passed 13,366 tests and 389 subtests with 11 warnings and no skips.
The [audit](AUDIT.json) records 158 Rust tests, 1,057 targeted Python tests
and 960 checks of the existing MAD qualification for this native binary.
The Python counts overlap. The [first run](PROOF.md#failures-and-remaining-obligations)
exposed three test issues. Only three test files changed before the rerun.
The [initial audit](raw/first-audit.log) incorrectly expected identical
test-file hashes after switching the local import. The verifier now checks
the original digest, applies the sole import change and checks the derived
digest and identical case list. A clean source build
reproduced all 57 installed package payloads, including the extension.

The [inventory](../../api-inventory.md) now has 33 guarded, 18 partial
and 52 reference entries. Only `block_reduce` is on the original list.
A separate correction recognizes the existing [batched inverse](../development195/REPORT.md).
A 128-target public Planck18 check used 35 native and six reference
forward calls. An exact comparison failed on 108 outputs, with maximum
absolute difference 8.44 × 10⁻¹⁵. It passed the pre-existing inverse
tolerance of rtol 2 × 10⁻⁸, atol 2 × 10⁻¹⁰. This separate numerical
contract does not relax any image comparison.
