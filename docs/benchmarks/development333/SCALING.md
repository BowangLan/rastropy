# How does an index scan scale with more observations?

Use the first 63 statements of the same [Crab tutorial](METHOD.md)
to read and reduce four independent observations. Make fresh copies
of the four spectra and their responses on each visit. Use each once,
eight times or 64 times for a total of 4, 32 or 256 spectra. The
last two cases are synthetic workloads. They give no additional
astrophysical information and no new project votes.

Each call to [Fit.stat_profile](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/gammapy/modeling/fit.py#L351-L420)
evaluates 13 spectral indices from 1.6 through 2.6 without refitting
other parameters. Every observation has a 67 by 27 energy response.
Time one complete profile including scope setup and teardown, initial
evaluator work and parameter restoration. Exclude data preparation
and validation. Keep wall and process CPU nanoseconds. Peak RSS is
the high-water mark of the whole process.

Run one process per size, one CPU per process and single-threaded
numerical libraries. Use an untimed triplet then all six permutations
of stock, repeat stock and Rastropy, in lexicographic order. Rastropy
enables the shared covariance and joint fitting scopes. All arms import
the same dependencies. Check full scan output, restored index, warnings,
last predictions, masks, covariance and recorded evaluator parameters
against the first stock visit. Count first reference calls, shared
integrals and native statistics in every accelerated visit.

Use medians of the six paired elapsed-time ratios and the same 10,000
resamples, seed 3172026 and decision rules as the [tutorial](METHOD.md).
Report unstable or negative results. Never rerun based on timing.
To reproduce, run the following from a clean checkout on Linux with
uv, Rust, curl and unzip. Use a new machine per size for the hosted design.

```sh
bash docs/benchmarks/development333/scaling.sh 4 "$(mktemp -d)"
```

Replace 4 with 32 or 256 for the other two cases.
