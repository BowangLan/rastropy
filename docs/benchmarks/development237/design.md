# Kepler-69 period search study

Use [the hash-pinned MAST products](../development211/notebook/data.json).
Take quarters 1, 1–5 and 1–17 in time order. These are overlapping
baselines. The grid starts at 0.1 cycles per day and requests an upper
limit of 12 cycles per day with five samples per peak. Let Astropy
round the frequency count from the observed baseline.

1. Use the first harmonic and Astropy's automatic method selection.
2. Repeat for two harmonics.
3. Repeat for four harmonics.
4. In a complete Lightkurve search, read the FITS products, stitch and
   normalize quarters, remove missing flux, generate the same grid, use
   the public two-harmonic fastchi2 periodogram and identify the most
   powerful period. Include all these operations in the measured interval.

The first three calls start with a prepared LombScargle object and use
the observed flux uncertainties and default standard normalization.
They include autopower, taking argmax and computing the reciprocal.
The file workflow uses Lightkurve's default amplitude result. It is
unweighted. Each measurement includes scope entry and exit.

Use the isolated stock interpreter for reference observations and the
wheel in a separate correctness pass. Compare every warmup and timed
call with the reference. Check complete frequency and power arrays,
dtypes, units, strides, storage flags, maximum, peak index and period,
warnings including source, prepared input state, selected cadences and
stitched flux and times in the file workflow. Check native routes on
warmups only. Hash original files and implementation modules at process
entry and exit. Keep all results, including regressions.

Use CPU 2 with one thread per library and allow the project tests on CPU 0.
Use garbage collection before the timer. Warm up the three roles once
then run each of the six orders 012, 120, 201, 210, 102 and 021. Role 0
is Astropy, 1 is identical Astropy and 2 is the scoped candidate.
Resample six whole rounds together 10,000 times with NumPy seed 237 for
95% percentile intervals of ratios of wall-time medians. Call a direction
exploratory when the interval excludes one, the control ratio is within
5% of one and the effect exceeds both 5% and twice the absolute control
deviation. A qualifying speed screen requires a lower bound of 100×
and the entire control interval inside 0.95 to 1.05. These are searches
on a single star, with no project votes. Report process CPU medians and
cumulative high-water RSS separately.
