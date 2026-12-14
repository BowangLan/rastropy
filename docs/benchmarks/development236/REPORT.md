# FITS input and verification on 14 Hale camera images

The complete CCDData round trip took **4.35 seconds with Astropy and
2.57 seconds with Rastropy** for all 120,207,360 observed pixels. This
is a 1.69× ratio of medians, with a paired 95% interval of 1.53–1.91×.
Repeated measurements of identical Astropy code varied enough that
these results are exploratory. None passed the strict control check.
No case met the 100× target.

[Use the scope](../../fits-images.md) · [All timings](METRICS.md) ·
[Interactive comparison](timings.html) · [Parity limits](PROOF.md) ·
[Reproduce](REPRODUCE.md) · [Audit](AUDIT.json)

## Why this workflow

The [public package survey](../development229/SURVEY.md) found 54 direct
calls to `fits.open` in seven of ten source distributions and 29 calls
to PrimaryHDU in six. Astropy's [FITS guide](https://docs.astropy.org/en/stable/io/fits/index.html)
and [image guide](https://docs.astropy.org/en/stable/io/fits/usage/image.html)
describe opening images and recovering physical values. The stable guide
was for Astropy 8.0.3 when checked. The implementation and every
comparison here use 7.2.4. The
[CCDData interface](https://docs.astropy.org/en/stable/nddata/ccddata.html)
keeps data, units and detector metadata together. The
[CCD reduction guide](https://www.astropy.org/ccd-reduction-and-photometry-guide/v/dev/notebooks/02-02-Calibrating-bias-images.html)
uses observed exposures. See also the
[FITS checksum convention](https://fits.gsfc.nasa.gov/registry/checksum.html)
and the [proposal by Seaman, Pence and Rots](https://arxiv.org/abs/1201.1345).

[Tollerud and Craig’s public LFC archive](https://zenodo.org/records/3254683) supplies
six bias frames, three g flats, three i flats and two VV124 exposures.
Each image has 4,128 × 2,080 pixels and occupies 17,179,200 bytes.
The study uses the original files, with no tiling or synthetic expansion.
The three sets overlap. The [input manifest](inputs.json) lists the
archive and the fourteen `lfc` hashes. Its inherited Horsehead entry
is unrelated to this study.

An [unaccelerated profile](raw/pilot.log) of three copies of exposure
043 attributed 0.537 of 0.925 seconds to loaded image sums, including
conversion costs. Rust calculates the same 32-bit sum directly from
physical pixels and avoids staging an entire signed, byte-swapped image
for that calculation. Reading and writing still incur I/O and allocation.

## What the times include

The [driver](../../../benchmarks/lfc_fits.py) reads each file as CCDData
in ADU, adds the original filename, writes a checksummed FITS file into
memory, reopens it with verification, loads and compares pixels and
explicitly verifies both checksums again. The clock includes scope entry
and exit for the entire batch. Three separate measurements isolate header
reads, physical pixel reads and adding DATASUM to loaded images. Adding
their times would double-count work.

| Exposures | Pixels | Astropy | Identical control | Rastropy | Median ratio | Paired 95% interval |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 8,586,240 | 227 ms | 233 ms | 175 ms | 1.30× | 1.17–1.47× |
| 6 | 51,517,440 | 1.430 s | 1.408 s | 1.146 s | 1.25× | 1.12–1.37× |
| 14 | 120,207,360 | 4.350 s | 4.204 s | 2.571 s | 1.69× | 1.53–1.91× |

The [12-round design](design.md) produced six directional improvements,
one regression and five inconclusive comparisons. The single-file header
operation rose from 1.49 to 1.64 ms. Keep the normal reader for isolated
header lookups. The large pixel-read control ratio alone reached 1.28.
The underlying filesystem was warm, the suite shared the host on another
CPU and the measured memory high-water mark spans multiple operations.

## Did the isolated checksum result repeat?

A [second design](confirmation.md) interleaved all sizes in a separate
process, reused already loaded arrays and ran 18 rounds. It kept the
same public `add_datasum` call and repeated output checks.

| Frames | First ratio | Second Astropy | Second Rastropy | Second ratio | 95% interval | Second A/A interval |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 7.42× | 67.1 ms | 3.32 ms | 20.22× | 18.68–21.69× | 0.842–1.137 |
| 6 | 8.00× | 412.8 ms | 17.64 ms | 23.40× | 21.22–25.24× | 0.944–1.095 |
| 14 | 28.54× | 946.8 ms | 39.24 ms | 24.13× | 22.13–25.41× | 0.945–1.061 |

The direction repeated. The magnitude and size dependence changed,
especially the time spent in Astropy for the two smaller batches.
These runs cannot distinguish allocator effects, cache residency or
host load. None of the [second control intervals](CONFIRMATION.json)
fit wholly inside the ±5% band. Keep the two studies separate.

## Validation and coverage

* The installed wheel passed 15,870 project tests and 389 subtests.
  The focused 469 are included in that count. All 182 Rust tests passed.
* Both modes passed the same 704 Astropy FITS tests. Seven require
  optional dependencies and three remote or huge-memory cases were
  deselected. An earlier run ended during the last test module without
  a complete XML report. Only the completed matched pair is counted.
  Both modes also passed the same 178 CCDData and CCDProc collection tests.
* The [rebuild](raw/rebuild.json) reproduced all 65 installed package
  files. The [offline verifier tests](raw/verifier.log) passed 110 checks.
  The [proof notes](PROOF.md) distinguish arithmetic results from
  differential evidence and unsupported cases.

This adds partial native work to six entries in the
[103-entry planning inventory](../../api-inventory.md). Its 37 direct,
28 partial and 38 reference entries do not measure population coverage.
The [project mix](../../workflow-mix.md) still has zero qualifying
100× project results out of ten. Full CCD reduction includes additional
science work beyond these file operations.
