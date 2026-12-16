# Transit searches across dense and sparse light curves

[Measurements](REPORT.md) · [Interactive comparisons](results.html) ·
[Protocol](METHOD.md) · [Numerical assumptions](PROOF.md) ·
[Reference variations](PARITY.md)

The selected Lightkurve workflow ran **1.76× faster** than Astropy
with the current Rust build on a single logical CPU. The notebook's
two search cells ran 5.96× faster. The original 32-star ZTF batch ran
69.13× faster. On [different light curves and shorter windows](HOLDOUT.md)
the 64-candidate search ran 288.99× faster. All of these ratios are
medians of eight same-runner pairs, with stable stock controls.

Only the full Kepler-69 notebook represents a selected project. The
search cells are nested in it. The two survey grids are scale tests with
overlapping prefixes within each grid. They contribute no additional
votes to the [workflow mix](../../workflow-mix.md). These measurements
leave the project result at **0 of 10** qualifying for 100×. Neither the
equal project weights nor the chosen survey data measure the fraction
of astronomers who would benefit.

## Where the time goes

* [Kepler-69](https://github.com/BowangLan/rastropy/actions/runs/49776026160/job/153346741094)
  took a median 39.68 s in Astropy and 22.56 s in the new build.
  The searches improved by 8.6% in paired speed relative to the
  previous Rust build. The full-process change of 1.3% fell short
  of the prespecified 5% effect threshold. Removing both search
  cells would still leave about half the reference process time.
* [The original survey](https://github.com/BowangLan/rastropy/actions/runs/49776026160/job/153346741754)
  benefited from tracking occupied phase bins with a bounded bitmap.
  The 32-star case improved by 1.35× over the previous Rust build.
  All 65,536 period trials now fit the bitmap rule. The original
  algorithm scans over five billion windows.
* [The new sample](https://github.com/BowangLan/rastropy/actions/runs/49777800438/job/153352875380)
  used narrow trial windows. With 64 targets, 13,440 periods used the
  bitmap and 19,328 used sorted positions. Both exploit long intervals
  of empty phase bins. The reference scans 12.49 billion windows.
  The current median was 52.6 ms compared with 15.10 s in stock
  Astropy. The earlier Rust implementation already skipped empty ranges.
  The paired gain over that build was 1.11× and the four-object change
  was inconclusive. The search includes magnitude conversion through
  fitted models. It excludes downloads, cross-matching, input loading
  and formatting.

The [three measurement records](REPORT.md) came from separate runners with
identical optimized wheels and native module digests for each arm. Each
job used two control processes per round. The comparison uses wall time,
including scope entry and exit, and keeps validation separate. Real
machines vary. Eight rounds cannot quantify fleet-wide or long-term
variation. No elapsed times are combined across runners.

## Correctness and limits

The recorded observations agreed within all 36 notebook processes and
216 survey processes, including validation. Both native builds matched
both Astropy controls on the scientific observations and nine inline
figures. The notebook observation digest also matched the previous
[GitHub study](../development278/README.md). Survey digests are
sensitive to input rounding. Changing NumPy dispatch in stock processes
reproduced both versions of the original survey and changed the selected
trial for three of the 64 new candidates. [Controlled replays](PARITY.md)
explain the differences. Always compare with Astropy on the same prepared
arrays. None of the peaks constitute a detection.
The [broader local suite](PARITY.md#unresolved-environment-difference-in-the-full-suite)
retained one unresolved x87 metadata failure in the time-series binning guard.

## Try it

Use the [sample preparation](HOLDOUT.md) for real curves. With an installed
release build, the same [unmodified Astropy script](../../../examples/short_transits.py)
runs under either command.

```sh
uv run --locked --no-sync python examples/short_transits.py "$out/selected.npz" --count 64
uv run --locked --no-sync python -m rastropy --scope transit-search --audit \
  examples/short_transits.py "$out/selected.npz" --count 64
```

To check the published archives offline, use the locked uv environment
from the repository root. The audit verifies the GitHub job checksums,
wheels, schedules, inputs, all paired decisions and 22 negative cases.

```sh
study=docs/benchmarks/development283
export PYTHONPATH="$PWD:$PWD/docs/benchmarks/development278"
uv run --locked --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked --no-sync python -B "$study/verify.py"
node "$study/check_chart.mjs"
```

The [protocol](METHOD.md) and [four-field recipe](HOLDOUT.md) use new
output directories. To analyze one fresh job, pass `--records "$out/records"`
to `analysis.py`. The published archive checker intentionally checks the
captured runs only.
