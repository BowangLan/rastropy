# Covariance block parity

[Original Gammapy methods](https://github.com/gammapy/gammapy/blob/238150f754406a0520136f44637078d9aef6c405/gammapy/modeling/covariance.py#L117-L153) ·
[Python scope](../../../src/rastropy/_gammapy_covariance.py) ·
[Rust implementation](../../../rust/src/gammapy_covariance.rs) ·
[Tests](../../../tests/test_gammapy_covariance.py)

## Supported calls and assumptions

The optimization concerns an optional Astropy consumer. The Ray-free
[Gammapy 2.2 environment](../development292/consumer/pyproject.toml)
uses NumPy 2.5.5. Enter on the main thread, without tracing or profiling,
and keep model and array access exclusive. Do not change the installation,
import hooks, working directory or search path. Ray must be absent.
Use the normal Python and NumPy objects, default error settings and
the supported binary64 environment. Keep native buffers valid and
within their underlying allocations. Memory exhaustion, arbitrary
monkeypatches, custom import side effects, asynchronous mutation and
interleaved threads are outside this argument.

Gammapy checks whether Ray is initialized on every write because its
shared storage can require a copy. On a fixed Ray-free installation,
that check always returns false. The scope checks absence at entry
and delegates if Ray appears in loaded modules, paths or import finders
change, or tracked methods and functions change identity. It checks
three source digests. These checks cannot certify the whole interpreter
or detect every in-place change to a module finder. With Ray available
at entry the original methods stay installed. A test simulates Ray
becoming active mid-scope and verifies the original copy behavior.

Eligible calls have two positional arguments, exact Covariance and
Parameters classes and ordinary Parameter objects. Parent width is
1 through 1,024. The selected parameters must resolve to distinct
indices. A repeated parameter in the parent uses the first matching
index, exactly as list lookup does in Gammapy. Materializing a lazy
diagonal uses Gammapy's own data property. Dense aligned C-order
binary64 matrices must match their parameter counts. Reads may use
read-only storage. A write needs a writable parent, disjoint buffers
and matching square dimensions. Non-default NumPy error settings
disable the write path.

## Conditional argument

For the ordered selection `p`, read output cell `(i,j)` from parent
cell `(p[i],p[j])` into a newly allocated matrix. The original constructor
receives the same Parameters object. There is no retained input view.

For writes, each compared element must be signed zero or have magnitude
in [2⁻⁴⁵⁰, 2⁴⁵⁰). The bit guard excludes NaNs and infinities before
arithmetic. For finite values on this domain the default NumPy
`allclose(old, new)` predicate for each pair is

```text
abs(old - new) <= 1e-8 + 1e-5 * abs(new)
```

The relative term uses the **new** value. Exact equality already
satisfies the inequality. With binary64 rounding after each operation,
no contraction, the same rounded decimal constants and no fast math,
both expressions use the same operand order. The largest possible
difference is below 2⁴⁵¹. A nonzero difference is at least 2⁻⁵⁰².
The relative term stays normal for nonzero input. No overflow or
underflow is needed for the comparison. This argument depends on the
installed NumPy implementation and floating-point environment.

No cell is written until the last comparison succeeds or a full
reference fallback is chosen. If all pairs are close, replace the square
even for a one-bit difference. Otherwise first clear selected rows and
columns to positive zero. In either case scatter the supplied square in
selection order. Cells outside both axes retain their prior bits. An
unselected NaN is copied or cleared solely according to its location.
The original parent array and external views continue to see mutations.
Overlapping parent and child storage is delegated because the clears
could change the source before the assignment.

The [Z3 model](prove.py) checks the unsigned magnitude test, flattened
address bounds, uniqueness for distinct coordinates, and the per-cell
result of the two clears and final assignment. It assumes valid distinct
indices and a common comparison result. It does not prove the optimizer,
the floating-point predicate, the Python guards or Gammapy's object
semantics. Rust tests check a late invalid lane leaves the parent
untouched, signed zero survives assignment, and correlation resets run
in both directions.

## Observed behavior

In an [untimed run](audit.json), the [shadow observer](audit.py)
replayed every accepted read and write against the installed original
Gammapy methods. It used fresh parent copies and equivalent parameter
indices, compared array contents and checked input isolation. The
55,683 reads and 127,314 writes used one or five parameters. The
[scaling exercise](SCALING.md) extends matrix sizes using constructed
inputs. Public API tests additionally cover permutations, linked
parameters, repeated changes, read-only arrays, nearby values on
both sides of the tolerance, unsupported input types, missing keys,
warnings, exceptions, unexpected keywords, binding restoration and
backend selection.

The installed [stock](stock.json) and [scoped](scoped.json) tests
matched on collected case identities and outcomes. Of 101 cases,
91 passed and ten were skipped for external data or optional packages.
The test runner counted 281 native reads and 501 writes. It did not
compare all upstream warning text.

The [whole tutorial observer](METHOD.md) compares the recorded state
and scientific outputs within each job. The previous sensitivity scope
retains its [own limits](../development292/PROOF.md). No hash identifies
all possible hidden object state. The checks do not establish universal
equivalence, cross-CPU reproducibility or identical creation times
and checksum comments in file products.
