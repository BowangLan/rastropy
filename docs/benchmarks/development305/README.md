# High-precision Julian dates from observed pulsar timestamps

[Measurements](REPORT.md) · [Chart](results.html) · [Protocol](METHOD.md) · [Parity and proof obligations](PROOF.md)

For 829,357 decimal MJD timestamps, constructing an Astropy `Time` and
exporting JD byte strings took a median **25.52 ms**, compared with
**2,976.78 ms** for stock Astropy. The median paired ratio was **116.74×**
with a 95% bootstrap interval of 115.24–117.97× on one AMD EPYC 9V45 CPU
thread. Including file reading and writing on a separate runner gave **55.00×**.
The interval and repeat control in the [full report](REPORT.md) determine
the decision for each case.

These measurements apply after warm-up. On 8,192 dates the first traced
scoped observation took 516 ms, including lazy imports. The median of the
later scoped calls was 0.66 ms. Short-lived scripts may pay substantially
more than the steady-state times shown in the chart.

## Why preserve two parts

The [original dates](https://doi.org/10.5281/zenodo.8104459) contain
16 decimal places. On the [observed column](observed.json), first
converting the strings to a single binary64 MJD changed 829,355 out of
829,357 dates compared to Astropy's decimal parser. The median absolute
difference across all rows was 156.84 nanoseconds and the maximum was
314.32 nanoseconds. This comparison measures representation loss.
It makes no claim about the precision of the instruments.

The benchmark compares both internal time arrays and the formatted
text, including trailing padding bytes. It exercises standard UTC MJD
away from leap days. It omits timing models and observatory corrections.
The [PINT convention](https://nanograv-pint.readthedocs.io/en/latest/_autosummary/pint.pulsar_mjd.html)
matters on leap days. Nothing here changes the denominator or result
for the [ten complete workflows](../../workflow-mix.md).

## Use a file with existing Astropy code

From a checkout of [Rastropy](https://github.com/BowangLan/rastropy)
with Rust and uv, get the attribution and pinned column from the
[public data branch](https://github.com/BowangLan/rastropy/tree/573979ccfd47d451c4e2d722a2e37d422617586b).
The [example script](../../../examples/julian_dates.py) imports only
Astropy, NumPy and the standard library.

```sh
set -euo pipefail
uv sync --locked --python 3.12
out=$(mktemp -d)
archive=573979ccfd47d451c4e2d722a2e37d422617586b
git fetch --no-tags --depth=1 https://github.com/BowangLan/rastropy.git "$archive"
git cat-file blob "$archive:mjd.gz" > "$out/mjd.gz"
gzip -dc "$out/mjd.gz" > "$out/mjd.txt"
uv run --locked --no-sync python -m rastropy --scope time-scales --audit \
    examples/julian_dates.py "$out/mjd.txt" "$out/jd.txt"
head -n 3 "$out/jd.txt"
```

The audit should show one `mjd.text` input and one `jd.text` output
on the supported profile. For in-memory code see [the Time guide](../../time-scales.md#julian-dates-in-text-columns).
Keep the input as fixed-width byte strings or Unicode. Use the installed
Astropy methods outside the scope for comparison.

## Reproduce the checks

Use the same checkout, shell and temporary directory as above.
The optional `--git` check requires both measured commits in local
history. Omit this flag in a shallow checkout.

```sh
export PYTHONPATH="$PWD"
study=docs/benchmarks/development305
uv run --locked --no-sync python -m pytest -q tests/test_julian_text.py tests/test_mjd_batch.py tests/test_native_buffers.py
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B "$study/qualify.py"
uv run --locked --no-sync python -B "$study/qualify.py" --observed "$out/mjd.gz" | cmp - "$study/observed.json"
uv run --locked --no-sync python -B "$study/audit.py" --git
uv run --locked --no-sync python -B "$study/report.py" | cmp - "$study/REPORT.md"
node "$study/check_chart.mjs"
```

The [workflow](../../../.github/workflows/julian-text.yml) and
[measurement driver](measure.sh) use separate output directories.
The original release, transformation rules, dataset sizes and exact
replay commands are in the [protocol](METHOD.md).
