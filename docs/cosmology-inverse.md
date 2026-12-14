# Explicit batched cosmology inversion

`rastropy.cosmology.z_at_value` now has a separate guarded
[reference-Brent accelerator](cosmology-brent.md), retaining Astropy's original
defaults and solver algorithm. `z_at_value_batch` remains an explicit alternative for large arrays of targets from
supported monotonic cosmology methods. It uses batched bisection over the
existing Rust-backed forward methods. Different solvers can return different
floating-point redshifts, so this API does not add a drop-in coverage vote.

```python
import numpy as np
from rastropy.cosmology import Planck18, z_at_value_batch

# A one-dimensional quantity array, typically thousands of targets or more.
distances = Planck18.luminosity_distance(np.linspace(0.1, 3.0, 100_000))
redshifts = z_at_value_batch(Planck18.luminosity_distance, distances, zmax=4)
```

Small arrays, unsupported models, options, units, bounds and boundary targets
use Astropy's original solver. The helper's upper-bound default is **4**, whereas
Astropy's `z_at_value` default is **1000**. Callers must choose bounds appropriate
to the scientific question. Multiple-valued angular-diameter distances and
arbitrary callbacks are outside the accelerated domain.

Acceleration requires `zmin >= 1e-8` and standard Astropy unit classes with a
direct linear conversion scale between `1e-12` and `1e12` to the forward method's
unit. More extreme units, conversions requiring global equivalencies, and a
zero lower bound use the reference solver. These restrictions preserve its
endpoint warnings and callback order in the regression cases; finite converted
targets alone do not ensure that the reference endpoint arithmetic is finite.

The new solver's numerical agreement is empirical. The true-root and reference
optimizer comparisons are separate: Astropy minimizes an absolute residual
with SciPy Brent, whose stopping point is not the exact mathematical root.
The tests compare units, container/storage observations, input preservation,
recovered redshifts, and representative reference warnings
and errors on fallback. They do not prove uniform quadrature or inverse error
bounds, floating-point status parity, arbitrary callback state equivalence, or
all-platform equivalence. See the helper docstring for the exact admission
conditions and declared numerical budget.

In exact arithmetic, a continuous strictly monotonic forward function and an
initial bracket imply that bisection retains its unique root. Each active
iteration halves that bracket, and its midpoint is at most half its width from
the root. This establishes the algorithmic invariant under those assumptions.
It does not certify the computed forward values: a rigorous uniform error bound
for the existing quadrature/fit, propagation through the inverse derivative,
and floating-point interval enclosure remain proof obligations. The recovered
root tests provide empirical evidence for the stated restricted domain.

The official [Astropy inversion documentation](https://docs.astropy.org/en/stable/api/astropy.cosmology.z_at_value.html)
identifies large repeated inversions as costly and suggests interpolating a
forward grid. That is workflow evidence, not evidence of astronomer population
frequency. This helper instead iterates on every target; it builds no persistent
interpolation or result cache. Its throughput advantage includes the algorithm
change as well as the Rust-backed forward calls.

The existing benchmark runner has two new cases,
`cosmology_inverse_luminosity` and `cosmology_inverse_age`. Both derive targets
from generated Planck18 redshifts in `[0.02, 3.98]`, retain every target, and time
the complete public solve with resident inputs. They compare the explicit batch
API to Astropy's original scalar-SciPy inversion, with a fixed redshift budget
`4e-10 + 4e-8 * abs(reference)`. This deliberately does not describe bitwise
output parity. Target generation, I/O and model construction are excluded.

```sh
uv run --locked --no-sync python -m benchmarks.run \
  --cases cosmology_inverse_luminosity cosmology_inverse_age \
  --tier smoke --rows 4096 --repeats 7 --warmups 1 \
  --timeout 300 --max-memory-mib 384 \
  --output benchmark-results/inverse-smoke.json
```

The standard medium, large and super tiers retain 100,000, 1,000,000 and
10,000,000 targets. All are marked expensive because their full Astropy baseline
can take substantial time. Running them requires `--allow-expensive` and a
deliberate time/memory budget; a skipped or timed-out baseline is not a speed
measurement. Reports retain source/runtime identities, target hashes, raw
samples, A/A controls and paired bootstrap intervals. The optional API, generated
targets and excluded I/O are recorded in fixture metadata. No result from these
cases qualifies a whole-project or 90% population claim.
