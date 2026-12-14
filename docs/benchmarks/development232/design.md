# FITS measurement plan

The original SDSS DR12 quasar superset supplies the large case. The
medium case projects six columns and takes the first 131,072 rows.
The super case derives a binary exchange catalog from the previously
pinned 2,475,295 ZTF DR24 visits, with text object IDs and filter codes.
The numeric cases use FITS ASCII TABLE versions with two integers and
a decimal field formatted in Fortran scientific notation. All are real
rows. The file layouts except for the large binary case are derived.

For each size, time three operations. Open and access the identifier
columns including band when present. Separately load the same columns,
blank every 1,024th ID beginning with the first, overwrite a temporary
file and close both files. Finally open the ASCII file and access all
three numeric fields. Use the original fits.open and HDU objects with
memmap. Time scope entry and exit. No network traffic, input generation,
garbage collection or correctness checks inside the clock. Warm full
files once per role with dispatch recording. Collect six balanced rounds
in all permutations of Astropy, identical control and scoped Rastropy.
Collect six further alternating pairs for names with explicit bytes and
a NumPy cast as a separate control after a warmup per role.

Use one fresh process per case pinned to CPU 2, numerical libraries
set to one thread. CPU 0 can run validation. Include every timing.
Keep wall and process CPU clocks and high-water RSS. Estimate the
ratio of medians and a paired percentile interval from 10,000 resamples
of rounds with replacement, seed 232. Apply the previous study's
exploratory and strict screens. For an exploratory change require the
A/A ratio within 5% of one and an effect greater than both 5% and twice
the control deviation, with the interval excluding one. The 100× screen
requires the complete A/A interval inside [0.95,1.05] and the speed
interval lower bound at least 100. No project vote applies.

Verify post-call states against Astropy, including dtypes, layout, cached
field identity, ownership, bytes and update file digest. Reconstruct
column fingerprints and edits independently from the raw file layouts.
An interrupted or failed case must be disclosed. No automatic retries.
