# Hale LFC FITS measurement plan

Use the original 14 single-detector images in [the input manifest](inputs.json).
Medium takes exposure 043. Large takes 001, 006, 014, 017, 037 and 043.
Super uses every file in lexical order. The groups overlap. Each exposure
contains 4,128 rows by 2,080 columns of pseudo-unsigned 16-bit pixels.

In each group time one pass in that order. Include scope entry and exit.

1. Inventory with `fits.getheader`.
2. Load physical pixels with `fits.getdata`.
3. On fresh PrimaryHDUs with the arrays already loaded, compute and insert
   `DATASUM`. Exclude setup and check for input mutation.
4. Read as CCDData in ADU, record the original filename, write one
   checksummed FITS per frame to memory, reopen with checksum verification,
   access the physical pixels, and explicitly reverify the loaded image
   and header. Compare loaded pixels against the CCDData during the pass.

Use Astropy's own reader, writer, WCS and checksum interfaces. Hold the
checksum comment clock fixed in every role. Do no calibration or lossy
conversion. Keep copies of the round-trip outputs for checking after timing.
The file system may be warm. The write destination is memory, with no fsync.

First generate a reference in a separate interpreter without importing
Rastropy. Before timing, check the wheel against these observations in
another process. Validate every trial, including warmups, for exact observed
state, output hashes, warning category, message and source location.
Verify file hashes, package versions, pinned CPU and thread counts at both
ends. Record routing for warmups. Fail on any missing expected native route.
No retries of noisy measurements and no discarding slow samples.

On logical CPU 2 with one thread per runtime, collect garbage before every
trial. The full suite may run on CPU 0. Use roles 0 Astropy, 1 identical
Astropy control and 2 scoped Rastropy. Warm up each once. Run all orders
012, 120, 201, 210, 102 and 021 twice for 12 rounds. Measure wall and process
CPU. Retain cumulative peak RSS separately from per-operation times.

Use ratios of wall-time medians. Resample whole rounds 10,000 times with
NumPy default_rng seed 236 for 95% percentile intervals. Use a directional
label only when the A/A median ratio lies within 5% of one, the relative
effect exceeds both 5% and twice the absolute A/A deviation and the paired
interval excludes one. Separately flag whether the entire A/A interval
is within 0.95–1.05. Require that stricter check and a lower bound of
100× for even a preliminary speed screen. This is a scoped study and
earns no project or population votes.
