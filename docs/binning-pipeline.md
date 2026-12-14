Use the experimental pipeline scope to accelerate admitted gap and index work
through existing Astropy aggregate aliases, including Lightkurve's genuine
public binning method:

```python
import lightkurve as lk
from rastropy import accelerate_binning_pipeline

curve = lk.read("original-kepler-lightcurve.fits")
held_bin = curve.bin
with accelerate_binning_pipeline() as scope:
    binned = held_bin()
print(scope.snapshot())
```

The optional Lightkurve dependency is separate from the core installation.
Ordinary Astropy `TimeSeries` calls can use the same scope. The admitted runtime
is CPython 3.12.16, Astropy 7.2.4, NumPy 2.5.5 and the pinned Linux x86-64 native
build. Other policies and unsupported source states enter passively. Scope
construction, entry and exit install no persistent import hook.

The scope temporarily owns the genuine aggregate function's `__code__`.
Its function identity, original globals, defaults, signature and reduction
helpers remain. Functions imported before entry therefore reach the scoped
code. Exactly one original gap-loop statement is replaced; all other 30
statement ASTs and locations are checked unchanged. The helper is retained in
the code constants with a weak owner reference. A frame reaching it after exit
can run the literal original loop without an injected module-global helper.
The original code is restored on normal exit and exceptions. Foreign code
changes are retained and reported as ownership drift.

The Rust gap union and integer index relabeling are described in the
[downsampling contract](downsampling.md). Default mean and Lightkurve's
`rmse.reduceat`/`nanstd.reduceat` stay genuine. An unknown reducer uses the literal
gap loop and original reduction; earlier admitted index work may still use Rust.
Records count calls reaching the gap workpoint, including no-gap decisions.
They do not count aggregate calls that failed earlier. Installation and no-gap
decisions are distinct from native gap execution.

The index owner admits genuine released Lightkurve 2.6.0 BKJD/BTJD formats through
a private source-checked capability. It validates declarative class fields,
bases, inherited code, registry bindings and ordinary instance storage. Custom
formats have no general allowlist. The public index context retains its original
builtin-format domain. Optional package discovery inspects already loaded
modules and does not import Lightkurve.

Repeated factories reuse authenticated source preparation and a sentinel code
template. Every owner has fresh code, helpers, counters and lifecycle state.
Source hashes and live bindings are rechecked before reuse. The cache contains
no astronomical inputs or computed results. Mission-format authentication also
rechecks its cached source/class record; changed bindings or inherited local
monitoring decline admission.

Scopes are single-use, main-thread and Context owned. Nested owners, reuse and
foreign exits raise a scope error. Empty foreign contexts and other threads
run the literal reference path. A copied Context carries its inherited
capability for calls, while the original Context is required for exit. Profile,
trace, monitored owned code, disabled acceleration and non-default numerical
policies prevent installation or native work. Input/runtime mutation outside
the declared guards is unsupported.

The complete observed validation uses the unchanged official Kepler file,
`lightkurve.read(path)` with every default, and either `curve.bin()` or the
documented 20-minute parameter transferred to Lightkurve's default reducer.
Its genuine reader quality mask retains 14,242 of 14,280 physical rows and all
25 columns. Both outputs retain all 27 columns. The two recipes are unfolded;
folded TimeDelta, TESS, collections and absent-error nanstd workflows need their
own complete validation. These finite fixtures do not establish population
frequency or the project's 100×/90% goal.

Source reasoning supports exact finite gap membership, dense index mapping and
the selected code/lifetime restoration protocol. Tests and full saved bytes are
empirical validation. The extra helper frame, code constant and local variable
are visible to reflection. Audit hooks, FENV/errno, hidden caches, allocation and
GC/refcount timing, temporary graphs, signals and arbitrary transitive in-memory
mutation remain unresolved. Sufficient memory and stable valid buffers are
assumptions. No universal state-equivalence theorem or new wheel/full-suite
release acceptance is claimed.
