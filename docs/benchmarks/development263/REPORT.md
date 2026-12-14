# NEOWISE solar separations at repeated observation times

[All timing intervals](METRICS.md) · [Interactive chart](results.html)
· [Reproduction](METHOD.md) · [Parity and failures](CHECKS.md)
· [Numerical argument](PROOF.md) · [Raw records](raw/)

## From a file to 732,246 apparent directions

For the complete catalog file the import-only calculation finished
in a median **0.847 seconds**, compared with **124.01 seconds** in
stock Astropy A. The estimated speedup was 146.45×, with a 95%
paired interval of 123.35× to 161.50×. The independent stock A/B
interval was 0.954 to 1.062, outside the required 0.95 to 1.05 band.
**No comparison passed both requirements for 100×.**

These medians include reading the columns from a warm local file,
constructing time and coordinate objects, calculating the Sun and
transforming every direction to GCRS before computing each separation.
The two candidate paths were measured in separate fresh processes.
[Scope](../../coordinates.md#repeated-observation-times) keeps existing
Astropy imports. [Local](../../coordinates.md#apparent-catalog-directions)
uses Rastropy imports with no scopes.

| Detections | MJDs | Stock A | Stock B | Scope | Local | A / Scope | A / Local |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 8,192 | 32 | 1.295 s | 1.317 s | 28.47 ms | 27.55 ms | 45.50× | 47.02× |
| 65,536 | 101 | 10.682 s | 11.376 s | 92.87 ms | 84.24 ms | 115.02× | 126.80× |
| 732,246 | 309 | 124.011 s | 120.206 s | 1.277 s | 0.847 s | 97.13× | 146.45× |

The largest local worker used 370 MiB peak RSS, compared with
559 MiB for stock A and 399 MiB for Scope. At 65,536 rows the local
peak was slightly higher than either stock worker. Results cover a
single Linux KVM machine with an AMD EPYC virtual CPU, eight balanced
rounds per size and nested prefixes of one NEOWISE file. All 96 timed
workers and nine separate parity workers passed their output checks.
See the [machine-readable summaries](summary.json) for versions and
the CPU, memory and timing records.

## Why the two approaches differ

Rust groups observation times by their exact two-part TT and TDB
representations. On the largest file, 309 sets of astrometric parameters
suffice for 732,246 source directions. ERFA evaluates the Earth and
observer, Rust applies the light deflection and aberration to every
direction and Astropy builds the output frame. There is no time binning.

Scope reused Earth positions from the earlier solar calculation and had
the quicker frame transformation at every size. Local also accelerated
the catalog constructor and solar function. It had the quicker complete
task median at every size. Both used Astropy's final separation routine.
The [earlier comparison](../development262/REPORT.md) used different
candidate code and a different direct path. No old timings enter this
study.

## What the comparison establishes

The [six-region check](CHECKS.md#public-data) independently matched
the recorded scientific outputs for 4,498,894 rows. It includes the
timed region. The local Time and SkyCoord subclasses have distinct
identity. General parallax, arbitrary observers and transforms outside
the guarded domain continue to use Astropy. The separate
[time-series guard failures](CHECKS.md#floating-point-environment)
remain an open parity issue.

The timing wheel uses the [fixed-observer implementation](https://github.com/BowangLan/rastropy/commit/83c7265ea21f854eb161f32c0761fbd39b303223).
The subsequent [ground-observer extension](PROOF.md#ground-based-observing)
was checked separately. The stock reference and file hashes are pinned.
These data do not estimate performance across astronomers or change the
[ten-project score](../../workflow-mix.md).

## Verify the records offline

Run from the project root with the [locked environment](METHOD.md#reproduce-with-uv).
The verification compares the new stock outputs to the previously
recorded ones and checks the largest input against the six-region study.
The final command also needs Node.

```sh
study=docs/benchmarks/development263
(cd "$study" && sha256sum --check SHA256SUMS)
PYTHONPATH="$PWD" uv run --locked --no-sync python "$study/publish.py" --check
node "$study/check_chart.mjs"
```
