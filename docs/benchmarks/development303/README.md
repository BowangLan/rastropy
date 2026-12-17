# Matching exact events to Kepler light curves

Use `accelerate_index_lookup()` to match an external list of observation
times to an indexed light curve. Pass a list of scalar Time keys. Use
`accelerate_time_order()` when constructing the series from chronological
timestamps. Both scopes leave the Astropy containers and their indices
in charge of row selection and mutation.

```python
from astropy.time import Time
from astropy.timeseries import TimeSeries
import rastropy as rt

t = Time([59000, 59001, 59001, 59002], format="mjd", scale="tdb")
with rt.accelerate_time_order(), rt.accelerate_index_lookup():
    light_curve = TimeSeries(time=t, data={"flux": [1., 3., 2., 4.]})
    assert light_curve.loc_indices[[t[3], t[1]]] == [3, 1, 2]
    window = light_curve.loc[t[0]:t[1]]
    assert len(window) == 3
```

The example is below the 4,096-date threshold for construction. Lookups
have no minimum batch length. The direct imports `rastropy.time.Time` and
`rastropy.table.Table` also accelerate eligible sorts and lookups,
respectively. The original TimeSeries and BinnedTimeSeries classes require
the lookup scope for `loc` and `loc_indices`.

## What the measurements support

Retrieving complete rows for 2,088 exact event times from 17 quarters
of Kepler-69 took 10.6 ms with the scope and 2.62 s with stock Astropy.
The median paired ratio was 246×. The same task including FITS reads,
preparation and ECSV output measured 19.7×. When flags are already aligned
with the rows, select them by mask. That route took 76 ms, faster than
both searches. The [example](../../../examples/kepler_time_lookup.py)
shows both approaches. It preserves flux NaNs and omits missing timestamps.

[Full results](REPORT.md) · [Interactive chart](results.html) ·
[Search method](METHOD.md) · [Construction method](ORDER.md) ·
[Domain and proof obligations](PROOF.md)

The two studies cover the same target, different task boundaries and
two source revisions. Separate timings cannot be multiplied. The 16.8M
lookup and million-row construction cases use simulated times. The selected
Lightkurve transit notebook remains a distinct workflow.

## Reproduce

Use a full clone, a Linux x86-64 host, uv and a Rust toolchain. In the
repository root run the following to verify the saved trials and compare
the latest code with the installed Astropy implementation.

```bash
study=docs/benchmarks/development303
uv sync --locked --python 3.12.16 --config-settings-package 'rastropy:maturin.build-args=--profile release --locked'
export PYTHONPATH="$PWD"
uv run --locked --no-sync python -B "$study/audit.py" --git
uv run --locked --no-sync python -B "$study/report.py" | cmp - "$study/REPORT.md"
uv run --no-project --python 3.12 --with z3-solver==4.15.4.0 python -B "$study/prove.py"
uv run --locked --no-sync python -B "$study/numerics.py"
uv run --locked --no-sync python -m pytest -q tests/test_time_index_lookup.py tests/test_time_index_order.py
tmp=$(mktemp -d)
for arm in stock scope; do
    uv run --locked --no-sync python -B "$study/upstream.py" "$arm" "$tmp/$arm.json"
done
cmp "$tmp/stock.json" "$tmp/scope.json"
python3 -IS docs/benchmarks/development272/kepler_inputs.py
uv run --locked --no-sync python -B "$study/replay.py"
```

The replay uses an independent low-memory row-number oracle for the largest
lookup job. Run `measure.sh super` to allocate the full synthetic index.
For new timing trials use clean checkouts and empty output folders.
Each measurement writes `run.json`. The runs below use the archived source
revisions. The historical revisions do not include the later report tools.

```bash
git worktree add --detach "$tmp/lookup" c38b5abb645333a6242be19ae69f70e15dea0907
git worktree add --detach "$tmp/build" 5b06e3b84f0e07027c11cc87489db9669dc4fb36
for task in medium large super windows export; do
    (cd "$tmp/lookup" && bash "$study/measure.sh" "$task" "$tmp/$task")
done
for task in sampled binned million shuffled; do
    (cd "$tmp/build" && bash "$study/construct.sh" "$task" "$tmp/$task")
done
```

[Checksums](pins.json) cover the published records. The [verifier](audit.py)
checks the manifests, schedules, timer fields, dispatch, reference outputs
and relationships across jobs. It also rejects 21 modified records.
The Git history check requires both measured commits in the local repository.
