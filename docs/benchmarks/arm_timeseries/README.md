# Matching the host Astropy build on ARM64

The [corrected build](https://github.com/BowangLan/rastropy/tree/30d9fe69193360a0104e8787280123c486665991)
matched the host Astropy wheel in **all 48 BLS searches per system**.
It ran 46 in Rust and delegated the two with no-fit trials. The run
compared all 3,216 periods and powers, every defined fitted value,
all first maxima and all 48 winning masks on each platform.

| Native runner | Different searches before → after | Native Blocks per interface | Other checks |
|---|---:|---:|---|
| [Linux ARM64](matched-linux.json) | 25 → 0 | 24 of 27 | [913 Python and 4 Rust tests](https://github.com/BowangLan/rastropy/actions/runs/50701535777/job/156451315083) |
| [macOS 15 on Apple Silicon](matched-macos.json) | 24 → 0 | 24 of 27 | [913 Python and 4 Rust tests](https://github.com/BowangLan/rastropy/actions/runs/50701535777/job/156451314673) |

Both direct and scoped calls matched all 27 sets of boundaries. Three
event series had fewer than 32 observations and went to Astropy.
The [ZTF example](../../../examples/ztf_blocks.py) produced identical
CSV files with 3,346 boundaries in each job. The two single-observation
curves in that example also used Astropy. Two further searches of
100,009 periods exercised a multi-chunk calculation and a fallback.

The [offline tests](../../../tests/test_timeseries_arm_records.py)
check both sets of records and the comparison code. These are correctness
results for CPython 3.12.16, Astropy 7.2.4 and NumPy 2.5.5. Runners
used the same OS versions, reference binaries and build settings for
the retest. They need not be the same physical machines.

## What failed in the original build?

We found a numerical difference on two native ARM64 machines. In
[the original run](https://github.com/BowangLan/rastropy/actions/runs/50699569229)
all 48 BLS searches on each machine agreed on the first peak and
its mask. Looking at the other periods exposed differences. Both jobs
failed their equality checks. These are the original results, before
the change to the arithmetic.

| Original build | Searches with differences | Power differs | Transit time differs | Different winning masks |
|---|---:|---:|---:|---:|
| [Linux](baseline-linux.json) | 25 / 48 | 21 | 9 | 0 |
| [macOS](baseline-macos.json) | 24 / 48 | 20 | 9 | 0 |

Columns can overlap. Two searches on each system contained no-fit
trials and went back to Astropy. In the other 46, 209 individual
powers differed on Linux and 159 on macOS. In all 27 Bayesian Blocks cases
the original direct call delegated and the scope stayed inactive.
Agreement there says nothing about Rust.

The records contain the first differing pair of values in hexadecimal
for each affected field, counts of differences, array fingerprints,
routes and the identities of the installed binaries.
[Comparison plan](METHOD.md) · [Original revision](https://github.com/BowangLan/rastropy/commit/f79710a4b4e84aa6d9729f0fa5ace0efdc84fa44).

## Why can the rounded values differ?

The [Astropy C source](https://github.com/astropy/astropy/blob/v7.2.4/astropy/timeseries/periodograms/bls/bls.c)
in each wheel has the same SHA-256,
`6458ffbcde80439da9cc7a225a682b48d7e93fcf3dbc6c1ff5f8bbf4d3e3db33`.
The binaries implement some of its expressions with a fused
multiply-add. This rounds once. Multiplication followed by addition
can round twice. We inspected `run_bls` in each recorded ABI3 binary
with [llvm-objdump](https://llvm.org/docs/CommandGuide/llvm-objdump.html)
23.1.5. Addresses are hexadecimal offsets in the disassembly.

| Operation | Linux ARM64 | macOS ARM64 |
|---|---|---|
| Running total of weighted observations | `198d8 fmadd` | `425c fmadd` |
| Residual after whole cycles | `199d8 fmsub` | `4418 fmadd` with negated period |
| Weighted observation added to a bin | `199f0 fmadd` | `4434 fmadd` |
| Start index times step plus half duration | `19ccc fmadd` | `457c fmadd` |

For a concrete example take time 0.501, period 0.1 and step 0.001,
each stored as binary64. The first bin has index zero before adding
the C sentinel. Separately rounding five times the period places this
observation in bin 1. A fused subtraction places it in bin 0.
The [32-observation regression test](../../../tests/test_timeseries_arm.py)
uses the same eight trial periods with both arithmetic orders. The
maximum moves from index 1 (0.08 days) to index 4 (about 0.11 days).
This constructed example exercises the prepared arrays. It cannot
estimate how often real periods change.

## What the correction requires

- On ARM64 allow only the recorded Astropy binaries in the
  [admission check](../../../src/rastropy/_timeseries_checks.py).
  Check the hash on first use. A missing, unreadable or unrecognized
  binary sends the entire grid to Astropy. The check assumes the
  on-disk file corresponds to the imported library and is unchanged
  for the lifetime of the process.
- Match all four expressions using [`f64::mul_add`](https://doc.rust-lang.org/std/primitive.f64.html#method.mul_add).
  Store each original measurement until accumulation. Sum in input
  order within each bin, including duplicates, then form prefix sums
  by ordinary addition. Dense, bitmap and sorted sparse paths use the
  same convention. No x86-64 SIMD filter runs on ARM64.
- For the time-series kernels on Linux and macOS ARM64, read the
  [floating-point control register](https://support.arm.com/documentation/ddi0601/2022-06/AArch64-Registers/FPCR--Floating-point-Control-Register?lang=en)
  on the calling thread. Require zero, including rounding, flush modes
  and exception traps. Each BLS worker checks its own state. The
  [Rust probe](../../../rust/src/timeseries_fp.rs) leaves sticky flags
  and controls unchanged. Other kernels retain their existing guards.
- Keep the [original comparisons](probe.py) unchanged. Also
  [require the expected routes](accepted.py), check the ZTF example,
  long inputs and two searches crossing the 100,000-period chunk
  boundary. Run regression tests on the installed wheel and exercise
  changed FP controls on the runner.

## Scope of the evidence

A [full weighted search on J1637+4917](../doctor_check/PHASE.md)
compared the published previews with stock Astropy on all three
platforms. The 12,740,073 trials had identical results within each
installation. Changing CPU changed the time window's membership
at 449 trials and preserved both winning masks. The comparison
identifies which of the four operations moved the fitted window.

Under binary64 round-to-nearest with gradual underflow, an explicit
fused product and addition has the same single rounding as the
corresponding contracted instruction. That fact only establishes
these operations. The order, operand mapping, libm behavior,
dominance tests, scope, array handling and complete result need
separate evidence. In particular, compare against stock Astropy on
the **same host**. No sample can establish equivalence for every
floating-point input, compiler, platform or environment.

These checks do not measure ARM speed or qualify the other Rastropy
operations. For the guard conditions and formulas see the
[BLS](../../transit-search.md), [event](../../robust-statistics.md#bayesian-blocks-contract)
and [Gaussian](../gaussian_pruning/PROOF.md) notes.
