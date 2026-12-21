# Searching a light curve with measured uncertainties

Each exposure comes with a reported error. To give precise points
more weight, pass those errors to `BoxLeastSquares`. Astropy prepares
the same inverse variances for either search.

```python
import numpy as np
from astropy.timeseries import BoxLeastSquares
from rastropy import accelerate_transit_search

t = np.arange(64, dtype=float) / 8
flux = np.where(t % 1 == 0, -0.03, 0.0)
error = np.linspace(0.01, 0.02, len(t))
periods = np.linspace(0.7, 1.3, 601)
durations = np.array([0.10, 0.12, 0.14, 0.16])
model = BoxLeastSquares(t, flux, dy=error)

original = model.power(periods, durations, objective="snr")
with accelerate_transit_search(workers=1) as scope:
    fast = model.power(periods, durations, objective="snr")

assert scope.restored and scope.accepted == 1
assert original.objective == fast.objective
for key in original.keys() - {"objective"}:
    assert original[key].tobytes() == fast[key].tobytes()
print(fast.period[np.argmax(fast.power)])
```

This small example uses a [source build](../../../README.md#install-with-uv).
The [proof](PROOF.md) explains which windows can safely be skipped,
what still uses binary64, and which assumptions remain.
See [why five fitted points can give a four-point mask](BOXES.md)
and which four ZTF systems showed a difference.

## Compare the same stars

The [protocol](METHOD.md) separates the scientific effect of `dy`
from the computational cost of the new filter. Read the [original
observations and provenance](../keller_sample/README.md) and the
[definition of the two scores](../bls_objective/METHOD.md) before
interpreting a change in the top period.

For a small rehearsal use a clean Linux x86-64 checkout with the full
Git history, AVX2 and FMA, uv 0.13.13 and Rust 1.100.1. From the
revision that froze the [measurement workflow](../../../.github/workflows/weighted-bls.yml),
choose a new destination for each command.

```sh
bash docs/benchmarks/weighted_bls/measure.sh /tmp/weighted-check-l likelihood 0 practice
bash docs/benchmarks/weighted_bls/measure.sh /tmp/weighted-check-s snr 0 practice
```

For a full comparison replace `practice` with `full` and run both
objectives for each shard 0 through 4. The [runner](run.py)
and [worker](worker.py) retain per-visit clocks, machine and binary
identities, route decisions and [checks on the returned values](study.py).
A complete run can take many hours and several GiB of memory.
