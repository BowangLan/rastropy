# Selecting JWST NIRSpec exposures from their FITS headers

## Where this example comes from

The [notebook survey](../development368/README.md) found `fits.getval`
in 35 of 214 notebooks with direct Astropy calls. In the
[STScI NIRSpec fixed-slit tutorial](https://github.com/spacetelescope/jwst-pipeline-notebooks/blob/99971a993cd7a6585d616680f9602ef85c7fbaa7/notebooks/NIRSPEC/FSlit/JWPipeNB-NIRSpec-FS.ipynb),
`get_matching` and `writel2asn` use repeated keyword reads to associate
exposures. The [example](../../../examples/jwst_exposure_groups.py)
uses this pattern on the same observation. It processes fixed-slit
inputs, in filename order, without a directory search, association file
writes or running the reduction pipeline. An anchor is one input exposure
whose companions must be identified. The last task deliberately rescans
the exposure list for each anchor. The comparison does not generalize
to indexing all files by configuration in a single pass. No additional
project enters [the ten-project comparison](../../workflow-timings.md).

### Observation and attribution

NASA, ESA and CSA's James Webb Space Telescope observed TYC 4433-1800-1
on 2022-06-10 during [commissioning program 1128](https://www.stsci.edu/jwst-program-info/program/?program=1128)
led by Nora Lützgendorf. We use observation 006 from the Mikulski Archive
for Space Telescopes. AURA operates STScI for NASA under contract
NAS5-03127. See [MAST acknowledgements](https://archive.stsci.edu/publishing/mission-acknowledgements)
and [NIRSpec fixed slits](https://jwst-docs.stsci.edu/jwst-near-infrared-spectrograph/nirspec-observing-modes/nirspec-fixed-slits-spectroscopy).

Use the MAST service `Mast.Jwst.Filtered.Nirspec` filtered by `program=01128`
and `observtn=006`. Of 155 returned records we selected all 15 distinct
filenames ending in `_rate.fits`. The [manifest](input.json) gives sizes
and SHA-256 for these NRS2 products, 2,710,080 bytes each, 40,651,200 bytes
in total. [Acquisition](inputs.py) uses public MAST product URLs and checks
every file. The data are local before timing. Reprocessing can change
the bytes served by MAST. Stop on any digest mismatch.

## Decisions fixed before the hosted run

We used short local trials to check the design. The public timed run
must use the committed [runner](run.py), [schedule](study.py) and
[workflow](../../../.github/workflows/jwst-keywords.yml).

| Whole task on all 15 files | Keyword requests per invocation | Expected result | Invocations per visit |
|---|---:|---|---:|
| Read DETECTOR | 15 | NRS2 in input order | 8 |
| Select one setting | 78 | Three F170LP, G235M, S200A1 exposures and no imprints | 2 |
| Group every exposure | 1,305 | 15 anchors with program, setting, nod pattern, position, science and imprint lists | 1 |

The [raw-card oracle](inputs.py) independently decodes nine fields in
each checked header. It partitions the files into five settings of three,
verifies the fixed-slit and unit subpixel step assumptions and reproduces
the [expected names and positions](reference.json). Missing `IS_IMPRT`
means ordinary science. The [field gate](field_check.py) checks all 2,745
named fields plus 15 missing keywords in both accelerated modes against
original Astropy before timing. See [scope limits](PROOF.md).

| Arm | Work included for each complete invocation |
|---|---|
| Stock | Original `fits.getval` for every request |
| Once | Original `fits.getheader(path, do_not_scale_image_data=True)` once per file, then `header[key]` |
| Current | The same `fits.getval` requests as Stock inside `accelerate_fits_getval()`. Reread current bytes at each lookup |
| Fixed | The same requests inside `accelerate_fits_getval(assume_immutable=True)`. Reuse validated headers within the invocation |

Once and Fixed require unchanged inputs. Each scope starts empty. Once
also starts with no headers retained. Neither cache carries over between
invocations. The files are already in the OS cache after the integrity
checks. This measures warm local files. It excludes downloads, interpreter
startup, imports, file-list construction and pipeline work outside the
tasks. It includes opening files, lookups, decisions, lists, scope entry
and exit. Output verification, worker communication, explicit collection
before a visit and destruction of the returned list are outside the clock.

The [driver](measure.sh) uses uv, CPython 3.12.16, Astropy 7.2.4, NumPy
2.5.5, one release wheel and one logical CPU. Original workers never
import Rastropy. Each task gets eight separate persistent workers, two
for each arm. Only one runs a request at a time. Each worker first makes
one warm-up visit including a dispatch audit for both accelerated methods.
Every invocation must return the canonical result, emit no warnings and
restore the original bindings. Recheck input, build and source identities.
Abort on error. Preserve partial results separately if a task fails.

Six independently shuffled eight-round blocks use all cyclic shifts of
`0 1 7 2 6 3 5 4` with randomized arm labels and row order. Each worker
appears in each position once per block. Each directed pair occurs once
in adjacent positions within a row over the block. Schedule seeds are
3,692,026 plus the zero-based task number. The 48 rounds per task give
1,152 recorded visits and 4,224 timed whole invocations across all three
tasks, plus 24 warm-up visits. Keep every round. No outcome-based retry.

### Reading the charts

Use elapsed nanoseconds summed within each visit divided by its invocation
count. Display medians for each first worker. Divide the paired first-worker
times **within each round** before taking the median ratio. The central
comparison is Stock divided by Current. Also report Stock divided by Fixed
and by Once, Once divided by Current and by Fixed, and Current divided by
Fixed. A ratio above one favors the second arm.

Use the 2.5th and 97.5th percentiles of 10,000 paired round bootstrap
medians. Generate the index matrix with `np.random.default_rng(3692026)`
for each task and share it across ratios. For each arm, divide its first
worker by its independent repeat. Withhold a comparison unless **both**
corresponding repeat intervals lie within 0.95–1.05 inclusive. Publish
the actual times and the repeat checks even then. Label a gain only for
a median above 1.05 and lower endpoint above 1. Label a slowdown only
for a median below 0.95 and upper endpoint below 1. Other qualified
comparisons are inconclusive. Count a 100× win only when the lower
endpoint is at least 100. The intervals describe within-run variation
without a multiple-comparison correction. They cannot predict another
machine, filesystem, observation or selection algorithm. Peak RSS is a
worker high-water mark, including imports and checks.

## Reproduce

On Linux with uv, Rust, curl, taskset and unzip, from a clean checkout
of the measured commit, specify a new output path under an existing
directory. Set `JWST_RATES` to a directory containing the pinned files
to skip the download.

```bash
bash docs/benchmarks/development369/measure.sh "$PWD/benchmark-results-jwst"
```

Use [Astropy’s convenience functions](https://docs.astropy.org/en/stable/io/fits/api/files.html)
for other extension choices or opening modes. Use the [original notebook](https://github.com/spacetelescope/jwst-pipeline-notebooks/blob/99971a993cd7a6585d616680f9602ef85c7fbaa7/notebooks/NIRSPEC/FSlit/JWPipeNB-NIRSpec-FS.ipynb)
for the actual calibration steps.
