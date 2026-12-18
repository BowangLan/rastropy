# How much faster is WCS.deepcopy()?

[Interactive comparison](https://raw.githubusercontent.com/BowangLan/rastropy/main/docs/benchmarks/development341/compare.html) · [All timings](REPORT.md) ·
[Run the example](../../scripts.md#copying-a-sky-projection) · [Parity and limits](PROOF.md)

Each batch cycles through the sky projections of four H.E.S.S. observations.
For **16,384 copies**, Astropy took **1.800 s**, the earlier Rastropy
frame scope took **1.195 s** and the WCS scope took **0.887 s**.
The median paired speedup over Astropy was **2.11×** (95% interval 1.97–2.26×).

<picture>
  <source media="(max-width: 640px)" srcset="copies-mobile.svg">
  <img src="copies.svg" alt="Astropy, earlier frame copies and Rastropy WCS copies. 256 copies 2.04×, 2,048 copies 2.07×, 16,384 copies 2.11×.">
</picture>

Shorter bars mean less time. Blue is stock Astropy. **Prior** runs
`accelerate_frame_copies()`. The red bar runs only `accelerate_wcs_copies()`.
The horizontal scale resets for each row. The batches repeat four
observed projections with warm coordinate metadata. Reading the images
and preparing the projections happen before timing.

```python
import rastropy

original = w.deepcopy()
with rastropy.accelerate_wcs_copies():
    accelerated = w.deepcopy()
```

* **Astropy** creates a blank WCS, replaces its projection and recursively
  copies the Python attributes, including any cached sky coordinate frame.
* **Rastropy** [initializes the destination](../../../src/rastropy/_frame_copy.py)
  directly. [Rust](../../../rust/src/wcs_components.rs) copies eligible
  cached components, preserving aliases and independent mutable state.
  Astropy still copies the WCSLIB projection. The scope leaves Python’s
  global coordinate copy registry unchanged.

## What changes for a full spectrum analysis?

The full 107-statement tutorial took **110.71 s with Gammapy and Astropy**,
**11.44 s with the previous scopes** and **11.24 s with WCS copies added**.
The median paired speedup over stock was **9.94×** (95% interval 9.84–10.01×).

<picture>
  <source media="(max-width: 640px)" srcset="tutorial-mobile.svg">
  <img src="tutorial.svg" alt="Gammapy with Astropy, earlier scopes and Rastropy with WCS copies. Full tutorial 9.94×, Both estimators 15.71×, Energy slices 1.23×.">
</picture>

**Prior** runs the [earlier configuration](../development338/README.md)
on the same hosts, including region copies, sensitivity, covariance
and spectrum fitting. **Rastropy** adds only the WCS scope to that setup.
The two flux estimators include all 41 energy selections. Both estimators
are already included in the full tutorial.

Adding the WCS scope gave **1.025×** over the previous configuration
(95% interval 1.018–1.029×). That falls below the study’s 5% threshold.
Within the tutorial, the 41 energy selections improved by **1.067×**.

Across eight hosts, each bar shows the median elapsed time. Ratios are
medians of paired within-host ratios, so dividing the displayed times
can give a slightly different answer. A noisy stock repeat suppresses
the speed claim for that row. See the [protocol](METHOD.md).

## Check the results

From the repository root with a release build and the locked Python 3.12
environment, verify the measurement hashes, trial order, controls,
dispatch records, graph cases and displayed clocks. Include `--git` with
full git history to check source bytes at the measured revision.

```sh
export PYTHONPATH="$PWD"
study=docs/benchmarks/development341
uv run --locked python -B "$study/verify.py" --git
uv run --locked python -B "$study/graphs.py"
uv run --locked python -B "$study/analysis.py" | cmp - "$study/REPORT.md"
uv run --locked python -B "$study/charts.py" --check
```

For a fresh comparison follow the [replay steps](METHOD.md) at the measured
commit. To repeat the independent copy audit, keep the output directory
of a completed benchmark and return to this revision. Run the script from
a fresh directory with the same data and pinned consumer interpreter.

```sh
root="$PWD"
export GAMMAPY_DATA="$out/inputs" PYTHONHASHSEED=0 MPLBACKEND=Agg
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
export NUMEXPR_NUM_THREADS=1 RAYON_NUM_THREADS=1
uv run --locked maturin develop --release --locked
consumer="$root/docs/benchmarks/development292/consumer"
cd "$(mktemp -d)"
"$consumer/.venv/bin/python" -sB "$root/$study/audit.py"
cat audit.json
```

The [audit](audit.json) records the local binary hash. A rebuilt binary
can have different bytes. The observer checks object identity, memo order
and projection fields directly during execution.
