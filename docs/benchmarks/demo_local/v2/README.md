# How fast were the two calls on each wheel?

On **8 of 18** installations Rastropy was measurably
faster at finding changes with Bayesian Blocks. On **12 of 18**
it was faster at searching for an eclipse with `BoxLeastSquares.power`.
These are CPU comparisons on 897 ZTF detections of **one known binary**.
Each job used one wheel and the Astropy installed next to it.
All 18 pairs matched on 33 boundaries, all eight periodogram arrays,
the winning trial and the same 11 in-eclipse detections.

<picture>
  <source media="(max-width: 640px)" srcset="cpu-mobile.svg">
  <img src="cpu.svg" alt="Median CPU speedups on 18 installations, tabulated below.">
</picture>

[Save the interactive chart](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/demo_local/installations.html) and open it locally.
Choose a platform, Python, Astropy and measurement. Select **Elapsed** to
see wall time. Expand either comparison to inspect the code and all rounds.
The [CSV](results.csv) retains all times and both repeat intervals, even
when the repeat measurements are too noisy to report a ratio.

Select **Fresh install** to see how each [downloaded wheel](../public/README.md)
performed on another machine. **Wheel check** shows this build comparison.
**First schedule** shows the earlier measurements before balancing the order.

## One installation

The default chart shows Linux x86-64 with Python 3.12 and Astropy 7.2.4.
These are medians per call. The speedup is the median of eight paired
ratios, so dividing two columns may give a different number.

| Method | Astropy | Rastropy | Speedup and 95% interval |
|---|---:|---:|---:|
| Bayesian Blocks | 80.416 ms | 0.3375 ms | **238.78×** (236.98–242.68) |
| Box least squares | 595.896 ms | 38.6618 ms | **15.41×** (15.38–15.46) |

This is a short timing exercise around an eclipse at a **known period**.
The [blind search on 33 stars](../../bls_screen/README.md) uses
both complete period bands and tests recovery against published values.

## Did the timing checks pass?

| Method | Clock | Stable before | Stable now | Faster | Slower | Unclear | Noisy |
|---|---|---:|---:|---:|---:|---:|---:|
| Bayesian Blocks | CPU | 0/18 | 8/18 | 8 | 0 | 0 | 10 |
| Bayesian Blocks | Elapsed | 0/18 | 8/18 | 8 | 0 | 0 | 10 |
| Box least squares | CPU | 12/18 | 12/18 | 12 | 0 | 0 | 6 |
| Box least squares | Elapsed | 12/18 | 12/18 | 12 | 0 | 0 | 6 |

The first two counts show how often the **two** repeat intervals
stayed inside 0.95–1.05. The last four columns classify every run on
the new schedule. A noisy run still has times and a checked answer.
An unclear result passes the repeat checks but misses the
[threshold for a direction](../README.md#timing-and-verification).

The [first schedule](../v1/README.md) gave each short Blocks visit
different neighboring calls. The [revised schedule](../METHOD.md)
uses four times as many timed visits, with every predecessor represented
in every round. Both use eight rounds. We kept the eclipse schedule
unchanged. Different machines, loads and builds can also affect the
results. There is no estimate here of a causal effect of scheduling,
a solver improvement between builds or performance on all stars.

## Find your installation

The system links point to the raw timings, machine and answers.
Test counts link to the build jobs. Compare the native prefix with
`rastropy doctor --probe` and follow its link for the full digest
and fallback checks. The [registry](records.json) also identifies
every archive, wheel, native extension and Python patch version
through its linked records. [Astropy 7](../../../releases/preview-20261221-730d964/builds.json)
and [Astropy 8](../../../releases/timeseries8-20261221-730d964/builds.json)
have separate distributions.

| System | Python | Astropy | Blocks | Eclipse | Tests | Native SHA-256 prefix |
|---|---:|---:|---:|---:|---:|---|
| [Linux x86-64](v7-x86311/demo.json) | 3.11 | 7.2.4 | 180.8× | 10.78× | [2,397](https://github.com/BowangLan/rastropy/actions/runs/50816242641/job/156826856093) | [`7da98de0660ab3d9`](v7-x86311/routes.json) |
| [Linux x86-64](v7-x86312/demo.json) | 3.12 | 7.2.4 | 238.8× | 15.41× | [2,397](https://github.com/BowangLan/rastropy/actions/runs/50816242641/job/156826855460) | [`8193eee893ee9a8f`](v7-x86312/routes.json) |
| [Linux x86-64](v7-x86313/demo.json) | 3.13 | 7.2.4 | Noisy | 14.68× | [2,397](https://github.com/BowangLan/rastropy/actions/runs/50816242641/job/156826856174) | [`1137015420747428`](v7-x86313/routes.json) |
| [Linux x86-64](v8-x86311/demo.json) | 3.11 | 8.0.3 | 216.9× | 15.21× | [2,340](https://github.com/BowangLan/rastropy/actions/runs/50816271977/job/156826967469) | [`a06be8d8ee63c195`](v8-x86311/routes.json) |
| [Linux x86-64](v8-x86312/demo.json) | 3.12 | 8.0.3 | 146.9× | 11.37× | [2,340](https://github.com/BowangLan/rastropy/actions/runs/50816271977/job/156826967486) | [`f1c583ddbd0a62d9`](v8-x86312/routes.json) |
| [Linux x86-64](v8-x86313/demo.json) | 3.13 | 8.0.3 | Noisy | 14.13× | [2,340](https://github.com/BowangLan/rastropy/actions/runs/50816271977/job/156826967369) | [`9d394dcc18add580`](v8-x86313/routes.json) |
| [Linux ARM64](v7-arm311/demo.json) | 3.11 | 7.2.4 | 162.3× | 4.71× | [1,628](https://github.com/BowangLan/rastropy/actions/runs/50816242641/job/156826856151) | [`77bba16d9ecce779`](v7-arm311/routes.json) |
| [Linux ARM64](v7-arm312/demo.json) | 3.12 | 7.2.4 | Noisy | 4.67× | [1,628](https://github.com/BowangLan/rastropy/actions/runs/50816242641/job/156826856265) | [`4696271a410a9c50`](v7-arm312/routes.json) |
| [Linux ARM64](v7-arm313/demo.json) | 3.13 | 7.2.4 | 166.4× | 4.69× | [1,628](https://github.com/BowangLan/rastropy/actions/runs/50816242641/job/156826855831) | [`362d7d4394c180e4`](v7-arm313/routes.json) |
| [Linux ARM64](v8-arm311/demo.json) | 3.11 | 8.0.3 | 160.5× | 4.70× | [1,647](https://github.com/BowangLan/rastropy/actions/runs/50816271977/job/156826966943) | [`a363fb1dfcfff8c6`](v8-arm311/routes.json) |
| [Linux ARM64](v8-arm312/demo.json) | 3.12 | 8.0.3 | 173.7× | 4.69× | [1,647](https://github.com/BowangLan/rastropy/actions/runs/50816271977/job/156826967596) | [`996dc5fa7f5a43ef`](v8-arm312/routes.json) |
| [Linux ARM64](v8-arm313/demo.json) | 3.13 | 8.0.3 | Noisy | 4.70× | [1,647](https://github.com/BowangLan/rastropy/actions/runs/50816271977/job/156826967439) | [`23f263807d126cf3`](v8-arm313/routes.json) |
| [Apple Silicon](v7-apple311/demo.json) | 3.11 | 7.2.4 | Noisy | Noisy | [1,628](https://github.com/BowangLan/rastropy/actions/runs/50816242641/job/156873342220) | [`6126154b4c471502`](v7-apple311/routes.json) |
| [Apple Silicon](v7-apple312/demo.json) | 3.12 | 7.2.4 | Noisy | Noisy | [1,628](https://github.com/BowangLan/rastropy/actions/runs/50816242641/job/156826855737) | [`4898b4131ed498a2`](v7-apple312/routes.json) |
| [Apple Silicon](v7-apple313/demo.json) | 3.13 | 7.2.4 | Noisy | Noisy | [1,628](https://github.com/BowangLan/rastropy/actions/runs/50816242641/job/156826855811) | [`2a7c714f91ab5f1b`](v7-apple313/routes.json) |
| [Apple Silicon](v8-apple311/demo.json) | 3.11 | 8.0.3 | Noisy | Noisy | [1,647](https://github.com/BowangLan/rastropy/actions/runs/50816271977/job/156826967434) | [`1ce0eb1e1c2f51bf`](v8-apple311/routes.json) |
| [Apple Silicon](v8-apple312/demo.json) | 3.12 | 8.0.3 | Noisy | Noisy | [1,647](https://github.com/BowangLan/rastropy/actions/runs/50816271977/job/156826967269) | [`a59cd5428794b7d9`](v8-apple312/routes.json) |
| [Apple Silicon](v8-apple313/demo.json) | 3.13 | 8.0.3 | Noisy | Noisy | [1,647](https://github.com/BowangLan/rastropy/actions/runs/50816271977/job/156889915458) | [`797f4ff0ba876591`](v8-apple313/routes.json) |

GitHub could not allocate machines for two Apple Silicon jobs,
[Python 3.11 with Astropy 7](https://github.com/BowangLan/rastropy/actions/runs/50816242641/job/156826856037) and
[Python 3.13 with Astropy 8](https://github.com/BowangLan/rastropy/actions/runs/50816271977/job/156826967359).
Both jobs ran zero steps. We requested the same two builds again.
GitHub listed the other jobs again under new identifiers. We matched
their runner names, timestamps and steps, and counted each original
measurement once. We retained noisy results.

## Verification and limits

The [replay](../results.py) checks all 18 records against a local
Astropy 7.2.4 reference on x86-64 and a reconstruction of ARM
rounding. With the same input, 1,450 of 8,193 transit centers
differed across architectures by at most 2⁻⁵⁷ day. Recomputing
897 memberships per differing center changed none of the 1,300,650
decisions. See the [counts](rounding.json). Agreement with the
installed reference and between schedules is empirical. It does not
imply bit-identical floating-point results across architectures.

Run these commands from the repository on Linux x86-64 with the
[locked environment](../../../../README.md#install-with-uv) and
the `timeseries` extra. The first command checks the download
manifests offline. The second reconstructs both timing schedules
and the third reproduces this page and the charts.

```sh
uv run --locked --no-sync python -m docs.benchmarks.demo_local.release check
uv run --locked --no-sync python -m docs.benchmarks.demo_local.results --check
uv run --locked --no-sync python -m docs.benchmarks.demo_local.report --check
```
