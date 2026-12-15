# Metadata in high-energy astronomy

[Table construction and copying](https://docs.astropy.org/en/stable/api/astropy.table.Table.html)
and [combining tables](https://docs.astropy.org/en/stable/table/operations.html)
are public Astropy operations. Our [static survey](../development229/SURVEY.md)
identified direct Table calls in seven of ten packages. Its counts do not
establish how often users copy tables, the sizes of their metadata, or
the prevalence of any particular metadata representation.

## Selecting the operations

The [public Gammapy spectral tutorial](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/examples/tutorials/analysis-1d/spectral_analysis.py)
uses four observations from the [H.E.S.S. test release](https://arxiv.org/abs/1810.04516).
An earlier instrumented run recorded 85,259 map copies and 46,697,493
calls including recursive calls to Python's `deepcopy`. A pilot on a
circular region with 27 energy bins gave mixed results for a broader
object copier. We left the experimental geometry hook out of the product.
[Gammapy map arithmetic](https://github.com/gammapy/gammapy/blob/v2.2/gammapy/maps/core.py)
still uses its own copy implementation. Our new scope restricts changes
to imported copy functions in Astropy. It leaves Python's global copy
dispatch and the model, statistic and WCS algorithms intact.

Run the full 107-statement tutorial in two fresh processes, one with
stock Astropy and one with `accelerate_metadata_copies()` only.
[Worker](crab.py), [observer](capture.py), [locked packages](consumer/uv.lock)
and [source hashes](inputs.json) are public. Retain the prepared imports,
fixed inputs, single CPU, one numerical thread, hash seed zero, Agg
plotting, disabled downloads and 19 checkpoints from the earlier analysis.
Compare selected science, captured aliases, array bytes, warning messages,
eight figures, both model fits, generated FITS science blocks and successful
restoration. Record differences in raw products and provenance. This is
a parity and dispatch audit. A single pair cannot establish a speedup.
The selected project keeps its existing weight and timing decision.

## Fermi LAT table copies

Use the [NASA weekly photon file](https://heasarc.gsfc.nasa.gov/FTP/fermi/data/lat/weekly/photon/lat_photon_weekly_w448_p305_v001.fits)
for week 448, SHA-256 `d3454db4acd144c19da2a9c538e20f6b30bcd7f0766b62ad3fd3cf0fd93427b0`.
Use the first 100,000 and 1,000,000 events and the complete 3,776,789
event sample in file order. Three sizes overlap. Use these two tasks.

1. Copy the original columns and metadata of the selected events using
   `Table.copy()`. Keep units, big-endian data, vector columns and HISTORY.
2. Prepare an energy histogram with a record of contributing photons.
   [FSSC column definitions](https://fermi.gsfc.nasa.gov/ssc/data/access/lat/lat_data_columns.html)
   identify an acquisition period by RUN_ID and an event in that period
   by EVENT_ID. Pack the pair losslessly in an unsigned 64-bit integer,
   and keep the identifiers in file order. Compare three separate
   representations in table metadata, a mutable Python list, immutable
   Python tuple and a contiguous NumPy array. The histogram and event
   provenance convention are our application design. NASA supplies
   the input observations. This measures copying a prepared science
   product for independent edits. It excludes making the product,
   selecting events, data transfer, disk reads and serialization.
   The original file has a short history. Use it as an independent check
   against extrapolating long-sequence timings to ordinary FITS data.

For each task and size use stock Astropy, a second stock control,
original Astropy inside the scope, and the local Rastropy Table.
One process per case, pinned to a single CPU, one numerical thread,
one call per arm to warm up, then 12 paired rounds in three randomized
balanced blocks. Use the [shared schedule](../development275/schedule.py)
and seed 2752026. Time the whole copy including entry and exit of
the scope. Release each result between trials. Check all returned
column bytes, metadata, units, shapes, dtype, flags, strides, alias
relations, warnings, mutation isolation, restoration and original state.
Record dispatch. Report median elapsed seconds, CPU time and peak RSS
for the process including setup and validation. Dispatch auditing occurs
in warmup outside measured rounds. No trimming or timing-based retries.

Use a ratio of medians and the percentile interval from 10,000 paired
resamples of whole rounds with NumPy seed 2752026. Require the 95%
stock repeat interval to fit inside [0.95, 1.05] before interpreting any
gain. A gain requires a point ratio above 1.05 and lower endpoint above
one. A 100× result requires a lower endpoint of at least 100. The reciprocal
rule identifies regressions. Unstable controls override all speed
conclusions. Small samples, process reuse, shared hardware and unadjusted
comparisons limit inference. The Fermi cases earn no extra project votes.
