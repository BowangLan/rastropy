# WISE flare search on one CPU

[Summary](README.md) · [Frozen method](METHOD.md) · [Every host](recovery.csv) ·
[Visit fluxes and errors](visits.csv) · [Raw clocks](times.csv) · [Measured record](full.json)

[Study revision](https://github.com/BowangLan/rastropy/commit/76de896598353305edbd04cbc2f1e1f65252ee5b) · [Hosted job](https://github.com/BowangLan/rastropy/actions/runs/50690152983/job/156415299296) · [NumPy diagnostic](https://github.com/BowangLan/rastropy/actions/runs/50692185337/job/156421764358)

## Time on one logical CPU

The primary comparison uses elapsed time from opening FITS to closing
the CSV with the direct call. The scope variant keeps the original
Astropy import. Each row includes both bands. Brackets give the central
95% bootstrap interval. All times are in milliseconds.

| Code | Clock | Work | Astropy | Rastropy | Paired speedup | Saved | Repeat check |
|---|---|---|---:|---:|---:|---:|---|
| Direct | Elapsed | FITS to CSV | 920.394 | 207.883 | 4.425 [4.417, 4.431]× | 712.093 [710.871, 713.065] | Faster |
| Direct | CPU | FITS to CSV | 920.347 | 207.855 | 4.424 [4.417, 4.431]× | 712.077 [710.830, 713.039] | Faster |
| Direct | Elapsed | Fits only | 721.674 | 8.946 | 80.475 [80.239, 80.905]× | 712.690 [711.632, 713.349] | Faster |
| Direct | CPU | Fits only | 721.637 | 8.944 | 80.499 [80.255, 80.922]× | 712.656 [711.592, 713.310] | Faster |
| Scope | Elapsed | FITS to CSV | 920.394 | 208.233 | 4.421 [4.409, 4.429]× | 712.077 [710.195, 713.243] | Faster |
| Scope | CPU | FITS to CSV | 920.347 | 208.211 | 4.421 [4.409, 4.429]× | 712.021 [710.167, 713.191] | Faster |
| Scope | Elapsed | Fits only | 721.674 | 9.541 | 75.619 [75.226, 75.901]× | 712.155 [710.900, 712.824] | Faster |
| Scope | CPU | Fits only | 721.637 | 9.536 | 75.635 [75.251, 75.918]× | 712.120 [710.872, 712.784] | Faster |

The stage medians below are elapsed times. A warm file cache and
a single local FITS file are part of the experiment. Interpreter
startup, imports, input downloads and CSV-to-FITS conversion are
excluded. The first round is for warm-up. The six workers are
invoked serially. The second instance of each method is a control.

| Method | Read and prepare (ms) | Fit (ms) | Detect and save (ms) | Total (ms) | Peak MiB |
|---|---:|---:|---:|---:|---:|
| Astropy | 142.187 | 721.674 | 56.730 | 920.394 | 211.14 |
| Astropy repeat | 141.688 | 725.953 | 56.893 | 924.080 | 211.14 |
| Direct | 141.620 | 8.946 | 57.458 | 207.883 | 211.14 |
| Direct repeat | 142.531 | 8.952 | 57.263 | 208.790 | 211.14 |
| Scope | 141.581 | 9.541 | 57.051 | 208.233 | 211.14 |
| Scope repeat | 141.298 | 9.495 | 57.208 | 207.988 | 211.14 |

Dividing stage and whole-job medians puts fitting at 78.4% of
Astropy elapsed time and 4.3% after acceleration. The medians need
not add to the median total. Peak process RSS includes setup and
validation during the matched rounds. All six recorded the same
high water mark. Kernel memory differences cannot be resolved here.

### Repeatability

Each control ratio divides one process by another running the same
method on the same host. Withhold the speedup for a row if either
95% interval extends outside 0.95–1.05. Bootstrap 10,000 samples
of the 36 whole rounds with replacement, preserving the pairings.
Only the first comparison is primary. The intervals describe timing
variation on this machine, with no correction for multiple comparisons.

| Code | Clock | Work | Astropy / repeat | Rastropy / repeat |
|---|---|---|---:|---:|
| Direct | Elapsed | FITS to CSV | 0.9951 [0.9941, 0.9966] | 0.9953 [0.9941, 0.9963] |
| Direct | CPU | FITS to CSV | 0.9951 [0.9941, 0.9966] | 0.9953 [0.9941, 0.9963] |
| Direct | Elapsed | Fits only | 0.9935 [0.9916, 0.9956] | 1.0002 [0.9979, 1.0014] |
| Direct | CPU | Fits only | 0.9935 [0.9916, 0.9956] | 1.0002 [0.9980, 1.0014] |
| Scope | Elapsed | FITS to CSV | 0.9951 [0.9941, 0.9966] | 1.0004 [0.9992, 1.0025] |
| Scope | CPU | FITS to CSV | 0.9951 [0.9941, 0.9966] | 1.0004 [0.9993, 1.0024] |
| Scope | Elapsed | Fits only | 0.9935 [0.9916, 0.9956] | 1.0040 [1.0005, 1.0073] |
| Scope | CPU | Fits only | 0.9935 [0.9916, 0.9956] | 1.0040 [1.0004, 1.0073] |

The primary estimate rounded to five decimals is 4.42463×.
Compute the factor as the median of ratios and the saving as the
median of differences. Subtract paired integer nanoseconds, then
convert each difference to seconds before taking its median.

Host model **AMD EPYC 9V45 96-Core Processor**. Linux x86-64 on CPython 3.12.16,
NumPy 2.5.5 and Astropy 7.2.4 with a release build of Rastropy.

## Recovery on known flare hosts

Both implementations wrote the same 823-row CSV. 225 of 823
hosts (27.3%) matched a catalog date within 90 days.
Among the 238 candidates, 8 peaked more than 90 days early
and 5 more than 90 days late. Another 567 had usable
fits with no joint run. 18 had too few visits. No host was
removed from the primary denominator.

The median signed offset among candidates was -0.0042 d
and the median absolute offset was 0.0762 d. Both times
derive from related infrared observations. Agreement at this scale
does not establish timing accuracy for an independent experiment.

An overlap is an intersection with each published band interval.
It can occur far from the catalog peak. ‘Both’ requires a date
match and overlap. ‘Pass cut’ means both bands have a reduced sum
of squared standardized deviations from the median above one.
The primary analysis fits all eligible hosts before testing this cut.

| Visits | Hosts | Pass cut | Candidates | Date matches | Overlaps | Both | Matched / hosts | Shuffled mean matches |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0–1 | 18 | 0 | 0 | 0 | 0 | 0 | 0.0% | 0.00 |
| 2–8 | 234 | 207 | 18 | 16 | 18 | 16 | 6.8% | 2.51 |
| 9–15 | 174 | 174 | 29 | 29 | 29 | 29 | 16.7% | 1.77 |
| 16+ | 397 | 397 | 191 | 180 | 191 | 180 | 45.3% | 6.48 |
| All | 823 | 778 | 238 | 225 | 238 | 225 | 27.3% | 10.76 |

A preselection would skip 27 otherwise eligible hosts, or 54
of 1,610 band fits (3.4%).
It would remove 0 candidates and
0 matches in this sample. These counts
do not establish the safety or runtime savings of this gate elsewhere.
The apparent advantage at high visit counts is descriptive. Other
properties of the targets and observations may explain it.

### Paired shuffles

Each draw moves a host's W1 and W2 fluxes with their uncertainties,
holding dates fixed. Every draw uses all 823 hosts. Brackets give
the linearly interpolated central 95% of the 100 draw counts.
These are empirical ranges. Shuffled hosts still contain flare fluxes.
They cannot establish the background or contamination rate on quiet sources.

| Outcome | Observed | Shuffled median [95% range] | Min–max | Draws ≥ observed |
|---|---:|---:|---:|---:|
| Candidate | 238 | 154.000 [144.000, 166.525] | 136–170 | 0 |
| Date match | 225 | 10.000 [5.000, 17.000] | 2–19 | 0 |
| Overlap | 238 | 77.000 [64.475, 93.000] | 62–97 | 0 |
| Both | 225 | 10.000 [5.000, 16.000] | 2–17 | 0 |
| Pass cut | 778 | 778.000 [778.000, 778.000] | 778–778 | 100 |
| Candidate passing cut | 238 | 154.000 [144.000, 166.525] | 136–170 | 0 |
| Match passing cut | 225 | 10.000 [5.000, 17.000] | 2–19 | 0 |

## Input checks

| Selection stage | Count |
|---|---:|
| Exposure rows in local FITS | 317,755 |
| Before MJD 59945 | 276,382 |
| Assigned to preferred source | 272,588 |
| Nearest measurement per time | 272,588 |
| Both bands pass quality tests | 144,188 |
| Exposures in retained visits | 141,705 |
| Visits with at least three exposures | 11,076 |

The unchanged selection between association and nearest measurement
is a result on this sample. The implementation also handles duplicate
dates and equal separations. The detector uses one time for both
bands. W1 and W2 get their own visit fluxes, errors and fits.

Each run returned 13,349 boundary values across
1,610 fits. 1,538 fits split
their input into multiple blocks. Each accelerated run reported
1,610 Rust dispatches and no fallbacks. Both stock processes ran
without Rastropy. Across 222 chronological jobs including warm-up
and 200 shuffled jobs there were no observed within-pair differences
in partition fingerprints, decisions or file bytes.

The [cross-processor check](README.md#why-can-a-replay-differ-on-another-computer)
explains why the magnitude conversion must be specified before comparing
serialized outputs between two machines.
