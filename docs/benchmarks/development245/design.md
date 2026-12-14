# ZTF ordering experiment

Freeze this design, source and test manifests, release payloads, checks,
worker, verifier and admission journals before collecting repeated timings.
Keep all cells, including losses. Never pool observations across jobs.
These timings support local engineering decisions only.

## Jobs

Read the exact [IRSA ZTF DR24](https://irsa.ipac.caltech.edu/data/ZTF/docs/releases/dr24/ztf_release_notes_dr24.pdf)
light curve Parquet shard [Npix 558](https://ipac-irsa-ztf.s3.us-east-1.amazonaws.com/ztf/enhanced/dr24/lc/hats/ztf_dr24_lc-hats/dataset/Norder=3/Dir=0/Npix=558/part0.snappy.parquet)
with SHA-256 `d062798eacd410cc29b60b172b1f714f78f19d4aa6ccf249f6a52329a577eb30`.
Retain all visits, including flagged points. Use these five fixed slices.

| Job | Rows | Data | Ordered keys and algorithm |
|---|---:|---|---|
| Medium | 144,957 | first 8,192 objects | objectid, hmjd, default |
| Large | 2,483,883 | row group 0, 131,072 objects | same |
| Super | 18,700,759 | seven row groups, 899,259 objects | same |
| Detector | 899,259 | one row per object | fieldid, rcid, filterid, nepochs, stable |
| Sky | 899,259 | one row per object | fieldid, objra, objectid, default |

The first three carry mag, magerr and catflags. Detector keeps objectid to
expose equal-record order. Sky carries objdec and nepochs. Confirm the
time-order and unique-ID assumptions across the entire observation input.
Compute an independent permutation by sorting one ID per contiguous object
and expanding original row offsets. Use Python's stable tuple sort for
the catalog controls. Check uniqueness of the final ID for Sky. A stable
permutation agrees with the default exactly when the full key is unique.

## Schedule and outputs

In a separate process without Rastropy imports compare one original
Astropy call to the independent permutation and all gathered rows.
Require the same bytes from local, scoped, in-place and NumPy variants.
Require main-thread restoration, in-place column identity and exactly the
expected Rust route on both scoped calls and the local warmups. Validate
every timed result as well, outside the clocks. Record raw typed SHA-256
digests of each column and index array, flags and output ownership checks
in the worker, and unchanged input data. The worker asserts on warnings.
Abort on any failure. No automatic retries, outlier trimming or stopping
when a desired ratio appears.

Each tier runs sequentially in its own warmed process pinned to CPU 2,
with library thread settings of one. A and B use original Astropy Table.
C uses NumPy lexsort and an original Table. D uses rastropy.table.Table.
Each role sees the same read-only NumPy storage. All materialize a new
table with five gathered columns. The first interval ends at the returned
permutation. The inclusive interval ends at the gathered table. This
excludes input preparation, conversion to Table, imports, scope entry,
disk access, validation and output disposal. The two intervals overlap.
Report process CPU for the inclusive call and the cumulative process peak
RSS, which also includes setup and validation. Do not attribute peak RSS
to individual implementations.

After one warmup per role use ABDC, BCAD, CDBA, DACB twice. This balances
position and ordered neighbors within rounds. Compare A/D, A/C and C/D
ratios of medians. Resample the same eight rounds together with replacement
10,000 times (NumPy default RNG seed 243), using percentile 2.5 and 97.5
bounds. Record the A/B control and its interval. A directional gain needs
a lower bound above one, median improvement above 5% and twice absolute
A/B drift, and A/B median in [0.95,1.05]. A 100× result requires a lower
bound at least 100 and the entire A/B interval within [0.95,1.05].
Intervals describe local repetitions, with no multiplicity correction.
Neither a component nor this prepared table task qualifies a full project.
Results apply to this machine, file, workflow and release build.
