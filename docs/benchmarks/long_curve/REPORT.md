# One long simulated dimming event, nine matched rounds

[Overview](README.md) · [Timing plan](METHOD.md) · [Raw journal](visits.jsonl) · [Nanosecond costs](visits.csv) · [Summaries](estimates.csv)

## Did the fits agree?

Every fresh Astropy, direct Rastropy and scoped Astropy process returned the same boundaries and ordered binary64 edges as the stock challenge on that input. All 18 accelerated calls ran in Rust and all nine stock processes ran without importing Rastropy. The input arrays were unchanged. No visit emitted a warning.

| Samples | Rounds | Injected interval | Fitted interval | Shared samples |
|---:|---:|---|---|---:|
| 100,000 | 6 | [47000, 47180) | [47010, 47180) | 170 / 180 |
| 1,000,000 | 3 | [470000, 470180) | [470001, 470179) | 178 / 180 |

The right index is exclusive. Agreement with the Astropy fit does not imply perfect recovery of the injected samples. These two simulated curves share a generation recipe. They do not estimate recovery on other populations.

## Reading the time ranges

The primary comparison uses process CPU seconds for the full observation procedure. Median ratios pair the same input and round. The bracketed range runs from fastest Astropy divided by slowest candidate to slowest Astropy divided by fastest candidate. Every ratio from every pairing lies in this range by monotonicity of division for positive arguments. It is an observed range without a confidence level.

We withhold the ratio if **either** series has a maximum above 1.05 times its minimum. Stock means Astropy. Candidate means the implementation in that row. The lower bound must exceed 1.05 for a gain and reach 100 for a 100× result. Use full-precision integer timings for the checks. All visits stay in the record.

## 100,000 observations

Each peak covers all visits for that input and method.

| Call | Maximum RSS in MiB |
|---|---:|
| Astropy | 63.5 |
| Rastropy direct | 63.4 |
| Rastropy scope | 63.6 |

### CPU · Data generation through edge checks

| Call | Median s | Fastest s | Slowest s | Max / min | Paired ratio [range] |
|---|---:|---:|---:|---:|---:|
| Astropy | 98.532023 | 97.219771 | 102.116259 | 1.0504 | Reference |
| Rastropy direct | 0.057197 | 0.049216 | 0.065740 | 1.3358 | Withheld (stock and candidate) |
| Rastropy scope | 0.062152 | 0.053208 | 0.074304 | 1.3965 | Withheld (stock and candidate) |

### Elapsed · Data generation through edge checks

| Call | Median s | Fastest s | Slowest s | Max / min | Paired ratio [range] |
|---|---:|---:|---:|---:|---:|
| Astropy | 100.148907 | 97.684956 | 103.603229 | 1.0606 | Reference |
| Rastropy direct | 0.057204 | 0.049449 | 0.065733 | 1.3293 | Withheld (stock and candidate) |
| Rastropy scope | 0.062164 | 0.053202 | 0.075844 | 1.4256 | Withheld (stock and candidate) |

### CPU · Bayesian Blocks fit only

| Call | Median s | Fastest s | Slowest s | Max / min | Paired ratio [range] |
|---|---:|---:|---:|---:|---:|
| Astropy | 98.511774 | 97.199726 | 102.099344 | 1.0504 | Reference |
| Rastropy direct | 0.046226 | 0.039965 | 0.052788 | 1.3209 | Withheld (stock and candidate) |
| Rastropy scope | 0.050933 | 0.043875 | 0.065250 | 1.4872 | Withheld (stock and candidate) |

### Elapsed · Bayesian Blocks fit only

| Call | Median s | Fastest s | Slowest s | Max / min | Paired ratio [range] |
|---|---:|---:|---:|---:|---:|
| Astropy | 100.128103 | 97.662219 | 103.586312 | 1.0607 | Reference |
| Rastropy direct | 0.046229 | 0.040139 | 0.052740 | 1.3139 | Withheld (stock and candidate) |
| Rastropy scope | 0.050943 | 0.043864 | 0.066788 | 1.5226 | Withheld (stock and candidate) |

## 1,000,000 observations

Each peak covers all visits for that input and method.

| Call | Maximum RSS in MiB |
|---|---:|
| Astropy | 183.4 |
| Rastropy direct | 151.3 |
| Rastropy scope | 151.4 |

### CPU · Data generation through edge checks

| Call | Median s | Fastest s | Slowest s | Max / min | Paired ratio [range] |
|---|---:|---:|---:|---:|---:|
| Astropy | 16,320.396031 | 15,602.033167 | 20,968.869570 | 1.3440 | Reference |
| Rastropy direct | 0.911127 | 0.685700 | 1.489422 | 2.1721 | Withheld (stock and candidate) |
| Rastropy scope | 0.653680 | 0.632498 | 0.710808 | 1.1238 | Withheld (stock and candidate) |

### Elapsed · Data generation through edge checks

| Call | Median s | Fastest s | Slowest s | Max / min | Paired ratio [range] |
|---|---:|---:|---:|---:|---:|
| Astropy | 17,127.554229 | 16,674.578067 | 21,527.706715 | 1.2910 | Reference |
| Rastropy direct | 0.911239 | 0.688189 | 1.504653 | 2.1864 | Withheld (stock and candidate) |
| Rastropy scope | 0.653863 | 0.632592 | 0.710907 | 1.1238 | Withheld (stock and candidate) |

### CPU · Bayesian Blocks fit only

| Call | Median s | Fastest s | Slowest s | Max / min | Paired ratio [range] |
|---|---:|---:|---:|---:|---:|
| Astropy | 16,320.160514 | 15,601.878890 | 20,968.300601 | 1.3440 | Reference |
| Rastropy direct | 0.705120 | 0.552838 | 1.309682 | 2.3690 | Withheld (stock and candidate) |
| Rastropy scope | 0.522469 | 0.506402 | 0.579762 | 1.1449 | Withheld (stock and candidate) |

### Elapsed · Bayesian Blocks fit only

| Call | Median s | Fastest s | Slowest s | Max / min | Paired ratio [range] |
|---|---:|---:|---:|---:|---:|
| Astropy | 17,127.373937 | 16,674.314157 | 21,526.984809 | 1.2910 | Reference |
| Rastropy direct | 0.705231 | 0.555220 | 1.324461 | 2.3855 | Withheld (stock and candidate) |
| Rastropy scope | 0.522568 | 0.506495 | 0.579864 | 1.1449 | Withheld (stock and candidate) |

## All visits in execution order

CPU and elapsed columns use seconds. Peak resident memory covers the process, including installation checks. A larger value for a single visit can reflect different temporary storage or operating-system behavior.

| Round | Samples | Method | Full CPU | Full elapsed | Fit CPU | Fit elapsed | Peak MiB |
|---:|---:|---|---:|---:|---:|---:|---:|
| 1 | 100,000 | Astropy | 98.694513 | 100.139039 | 98.672678 | 100.117176 | 63.3 |
| 1 | 100,000 | Rastropy direct | 0.051537 | 0.051528 | 0.042243 | 0.042231 | 63.4 |
| 1 | 100,000 | Rastropy scope | 0.074304 | 0.075844 | 0.065250 | 0.066788 | 63.4 |
| 2 | 100,000 | Rastropy scope | 0.053208 | 0.053202 | 0.043875 | 0.043864 | 63.4 |
| 2 | 100,000 | Rastropy direct | 0.065740 | 0.065733 | 0.052788 | 0.052740 | 63.4 |
| 2 | 100,000 | Astropy | 102.116259 | 103.603229 | 102.099344 | 103.586312 | 63.4 |
| 3 | 1,000,000 | Rastropy direct | 1.489422 | 1.504653 | 1.309682 | 1.324461 | 151.2 |
| 3 | 1,000,000 | Rastropy scope | 0.653680 | 0.653863 | 0.522469 | 0.522568 | 151.4 |
| 3 | 1,000,000 | Astropy | 15,602.033167 | 17,127.554229 | 15,601.878890 | 17,127.373937 | 178.2 |
| 4 | 100,000 | Rastropy scope | 0.068416 | 0.069648 | 0.057222 | 0.058450 | 63.4 |
| 4 | 100,000 | Astropy | 100.806749 | 101.074128 | 100.787975 | 101.055352 | 63.3 |
| 4 | 100,000 | Rastropy direct | 0.049216 | 0.049449 | 0.039965 | 0.040139 | 63.4 |
| 5 | 100,000 | Rastropy direct | 0.053303 | 0.053297 | 0.043697 | 0.043685 | 63.2 |
| 5 | 100,000 | Astropy | 97.464312 | 100.158775 | 97.444594 | 100.139029 | 63.4 |
| 5 | 100,000 | Rastropy scope | 0.065913 | 0.065946 | 0.053078 | 0.053108 | 63.4 |
| 6 | 1,000,000 | Astropy | 16,320.396031 | 16,674.578067 | 16,320.160514 | 16,674.314157 | 177.8 |
| 6 | 1,000,000 | Rastropy direct | 0.911127 | 0.911239 | 0.705120 | 0.705231 | 151.3 |
| 6 | 1,000,000 | Rastropy scope | 0.710808 | 0.710907 | 0.579762 | 0.579864 | 151.4 |
| 7 | 100,000 | Rastropy direct | 0.062811 | 0.062803 | 0.051028 | 0.051017 | 63.4 |
| 7 | 100,000 | Rastropy scope | 0.058391 | 0.058382 | 0.048788 | 0.048778 | 63.5 |
| 7 | 100,000 | Astropy | 97.219771 | 97.684956 | 97.199726 | 97.662219 | 63.5 |
| 8 | 100,000 | Astropy | 98.369533 | 99.144855 | 98.350869 | 99.126168 | 63.4 |
| 8 | 100,000 | Rastropy scope | 0.055389 | 0.055380 | 0.044996 | 0.044984 | 63.6 |
| 8 | 100,000 | Rastropy direct | 0.061091 | 0.061111 | 0.048755 | 0.048773 | 63.3 |
| 9 | 1,000,000 | Rastropy scope | 0.632498 | 0.632592 | 0.506402 | 0.506495 | 151.3 |
| 9 | 1,000,000 | Astropy | 20,968.869570 | 21,527.706715 | 20,968.300601 | 21,526.984809 | 183.4 |
| 9 | 1,000,000 | Rastropy direct | 0.685700 | 0.688189 | 0.552838 | 0.555220 | 151.0 |

## Conditions and limits

All workers ran sequentially on logical CPU 1 of the same AMD EPYC Processor (with IBPB). The development host was shared. Other work competed for CPU time, cache and memory during the experiment, including other tests and public-wheel checks on CPUs 0 and 2. Contention can affect CPU as well as elapsed time. We did not remove any slow round or reuse measurements from the initial experiment.

The full measurement includes generating the seeded inputs, hashing arrays, fitting and extracting and checking boundaries. Fit measurements include dispatch tracing in the Rust workers and scope entry and exit in the scoped worker. Interpreter startup, imports and installation checks are excluded. See the [worker](worker.py).

The journal starts at `2026-12-21T02:01:31.822525+00:00` and ends at `2026-12-21T17:34:23.596064+00:00`. CPython 3.12.16, Astropy 7.2.4, NumPy 2.5.5 and the [public Linux x86-64 wheel](../../releases/preview-20261221-b6811fd/builds.json) were fixed. The [measured files](https://github.com/BowangLan/rastropy/tree/5e8f6fa8ad55a19aa2bd69db109d63775f2129c4/docs/benchmarks/long_curve) and [journal](visits.jsonl) are checked by [verify.py](verify.py). The [algorithm analysis](../gaussian_pruning/PROOF.md) states the arithmetic assumptions. Universal equivalence and a worst-case subquadratic bound do not follow from these runs.
