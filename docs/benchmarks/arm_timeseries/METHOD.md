# Can the time-series examples run on ARM64?

Compare the installed wheel directly with stock Astropy on the **same**
CPU. This is an admission test for two time-series operations. No
timings or wheel downloads for end users come from this probe.

Use [native Linux and macOS ARM runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)
with CPython 3.12.16, Astropy 7.2.4 and NumPy 2.5.5. Build a locked Rust
release extension and install it into a second clean virtual environment
with the `timeseries` extra. Execute outside the checkout with user site
packages disabled. [Workflow](../../../.github/workflows/time-series-arm.yml) ·
[Comparison code](probe.py).

## Which results need to match?

- Fit nine lengths of unevenly sampled Gaussian data, the same lengths
  with a dip, and event times. Compare each returned array's class,
  dtype, shape, strides, ownership, flags and exact bytes with Astropy.
  Exercise both the direct function and the reversible scope. Preserve
  dispatch counts. An inactive scope gives **no evidence** for the native
  kernel, even if the returned boundaries agree.
- For 48 box least squares searches vary the number of observations,
  objective, weights, durations and oversampling. Compare every trial's
  period and power. Require byte agreement for all six other fitted
  fields on trials with defined fits, including signed zero. Record
  differing counts and the first distinct pair of values per field in
  hexadecimal. Also compare the first peak and its mask. Two inputs
  deliberately include an invalid trial to exercise the
  [no-fit rule](../eclipse_selection/completion/README.md).
- Check input arrays, class bindings, scope restoration and warnings.
  A mismatch fails the run. Preserve negative results. Library
  versions can be identical while native binaries and arithmetic
  differ. A processor-specific failure needs a narrower admission
  check or a validated numerical fix before distributing an accelerator.

The [one-CPU Linux x86-64 results](../keller_sample/README.md) do not
establish support on another architecture. This probe alone cannot
establish parity over a continuous domain, speed, or other APIs.

## Repeat on an ARM64 host

Use [uv](https://docs.astral.sh/uv/) and Rust from a clean clone.
Choose an absolute output path that does not already exist.

```sh
out=$(mktemp -d)
bash docs/benchmarks/arm_timeseries/check.sh "$out/probe"
```

Read `probe.json` for the individual comparisons. The input seed is
3932026. Reconstruct each box least squares case by zero-based index.
