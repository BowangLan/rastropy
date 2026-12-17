# Matching g and r catalogues in ZTF DR24

[Results](REPORT.md) · [Interactive chart](results.html) ·
[Method fixed before timing](METHOD.md) · [Correctness and limitations](PROOF.md)

Timings refer to the original implementation at `4158895`. A later
guard also accepts standard coordinate metadata created by
`SkyCoord(existing)`. Its 19 additional traced calls across the same
three cuts matched the recorded local results and dispatch decisions.
No timing claim here covers the additional metadata cases.

The new Rust operation computes angular offsets from one field center
or between corresponding positions in two catalogues. See
[how to use it](../../coordinates.md#angular-offsets). The public
method is `SkyCoord.spherical_offsets_to`. The timed scope also handles
other geometry operations. Both builds include scope entry and exit.

The study follows [Astropy's catalogue and offset examples](https://docs.astropy.org/en/stable/coordinates/matchsep.html).
A separate use of the same method occurs in [Photutils sky polygon calculations](https://github.com/astropy/photutils/blob/3.1.1/photutils/aperture/polygon.py#L1032).
The examples motivate the operations. The one-arcsecond threshold,
band selection and summary statistics are study choices.

## What improved

The [public run](https://github.com/BowangLan/rastropy/actions/runs/50150109343)
compared two stock processes and two release builds on each size.

* **Complete in-memory workflow.** Starting with band selection and ending
  with median offsets, only the medium sample exceeded the prespecified
  5% threshold. Its paired speedup was 1.093×. The large and super samples
  measured 1.021× and 1.047×, both inconclusive under the same rule.
* **Matched pairs.** With the two coordinate arrays already prepared,
  11,932 and 215,920 pairs measured 2.454× and 2.111× against stock.
  For 1,129,360 pairs the stock/control interval extended to 0.925×.
  We withhold a verdict for this comparison against either build.
* **Fixed field center.** Measurements ranged from 1.464× to 1.630×,
  including 1.505× on the 4,339,839-row field. The original target
  positions were float32. All offsets were returned as float64 degrees.

The [local profile](profile.json) of three large current-build calls
spent 2.990 of 3.184 seconds in `associate`, which constructs the
catalogues, matches them and selects pairs. The offsets took 0.168 seconds.
The remaining time includes unit conversion and the two medians.
This [instrumented diagnostic](profile_match.py) includes a traced call
and excludes the separate setup association and component calls. It
is outside the paired study. Its proportions need not hold on other hosts.

No case approaches 100×. The sizes overlap and add **zero** project votes
to the [existing selection](../../workflow-mix.md). Timing excludes file
I/O and cold registration. Peak RSS in the tables covers each worker's
lifetime through its last sample.

## Verify the archive

Use a full clone with uv, Rust and Node.js. The checks below operate
on the committed evidence and installed tests without downloading ZTF.

```sh
uv sync --locked --python 3.12.16 --extra benchmark-data
uv run --no-sync maturin develop --locked --release
export PYTHONPATH="$PWD/src:$PWD"
study=docs/benchmarks/development307
uv run --no-sync python -B "$study/verify.py" --git
uv run --no-sync python -B "$study/replay.py"
uv run --no-sync python -B "$study/boundaries.py"
uv run --no-sync python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
node "$study/check_chart.mjs"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --no-sync python -m pytest -q tests/test_sky_offsets.py tests/test_native_buffers.py
uv run --no-sync --with photutils==3.1.1 --with matplotlib==3.11.2 python -B "$study/upstream.py"
```

[verify.py](verify.py) checks archive checksums, measured source
hashes, dependencies, input fingerprints, layouts, dispatch traces,
visit order, counts, clocks, memory and output fingerprints. It
rejects twelve deliberate edits per size and recomputes all chart
values. The paired estimates and intervals come from [analysis.py](analysis.py).
These checks establish internal consistency under trusted measurements.
They cannot certify the clocks or recover live objects from a hash.

## Independent runs

Use [measure.sh](measure.sh) as in the [method](METHOD.md).
With the verification scripts from this directory available, point
both `verify.py --records` and `analysis.py --records` at `"$out/records"`.
The former checks the protocol and within-host equality. Floating-point
differences against other machines need separate investigation.

To repeat the [stock experiment](https://github.com/BowangLan/rastropy/actions/runs/50152235415)
use [the reference workflow](../../../.github/workflows/ztf-reference.yml)
on each host. Each run saves a metadata file and three unrounded
arrays. For [replay.py](replay.py), use one local benchmark output
directory per size at `"$traces/$tier"`, with its wheel installations
and prepared inputs. Repeat one trace in each of three processes.

```sh
for tier in medium large super
do
    out="$traces/$tier"
    for arm in stock previous current
    do
        printf 'trace\nstop\n' | PYTHONPATH="$out/$arm:$PWD" \
            .venv/bin/python -B "$study/run.py" "$out" "$tier" "$arm" > "$out/$arm.log"
    done
done
PYTHONPATH="$PWD" .venv/bin/python -B "$study/replay.py" --collect "$local" "$public" "$traces"
PYTHONPATH="$traces/large/current:$PWD" .venv/bin/python -B "$study/profile_match.py" "$traces/large"
```

The local replay here used the current release-mode editable extension
and the previous installed release binary. The archived [replay](replay.json)
retains both stock profiles, changed-row counts, all trace output
fingerprints and dispatch records. Its checks describe these two
machines. They deliberately flag a new CPU profile or numerical spread
outside the observed envelope for review. No cross-machine tolerance
is used in the timed comparison.
