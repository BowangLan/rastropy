# Repeated SI and CGS conversions

[Astropy quantities](https://docs.astropy.org/en/stable/units/quantity.html)
can express a value in SI or CGS. The first conversion of a composite unit
searches for a representation. Astropy already remembers the result on that
unit. Multiplying quantities or constructing a new model often creates a new
unit object with the same definition.

Use `reuse_unit_systems` around a synchronous calculation that repeatedly
constructs these units. Keep your existing Astropy imports.

```python
import astropy.units as u
import rastropy

with rastropy.reuse_unit_systems() as audit:
    density = [
        (mass * u.solMass / (radius * u.kpc)**3).cgs
        for mass, radius in [(2e8, 2), (3e8, 5), (1e9, 4)]
    ]
print(density, audit.snapshot())
```

On the tested Astropy 7.2.4 installation this evaluates all three
mass-to-volume ratios with one search and two reuses. If you can construct a
fixed unit once outside the loop, Astropy's own instance cache is simpler and
can be faster. A model library that constructs units internally is a useful
case for the scope. See the [survey and Gammapy experiment](benchmarks/development265/README.md).

## Observable contract

[Astropy 7.2.4](https://github.com/astropy/astropy/blob/v7.2.4/astropy/units/core.py)
defines `UnitBase.si` and `UnitBase.cgs` as cached properties. During the scope
two temporary cached properties on `CompositeUnit` shadow those inherited
properties. The first eligible access performs the original search. A hit
makes a fresh composite with the selected scale, base units, exponents,
hash and supported decomposition state. Subsequent attribute reads on that
same input use the instance dictionary as usual. Rastropy leaves
[Quantity arithmetic](https://github.com/astropy/astropy/blob/v7.2.4/astropy/units/quantity.py)
and direct `to_system` calls unchanged.

Use a single main-thread scope with unmodified Astropy definitions. Installing
the descriptors changes class introspection process-wide. Calls from other
threads and unrelated contexts use the original implementation. Avoid
concurrent changes to classes, registries, definitions or floating-point
settings. A nested scope raises `RuntimeError`. Exit removes bindings owned by
the scope even on exceptions. An intervening replacement is left intact and
reported on normal exit. Each scope holds at most 256 successful recipes
and frees them on exit. Use a new scope for another batch.

`audit.snapshot()` counts attempted searches (including failed searches),
reuses, fallbacks and stored entries. Repeated reads satisfied by an instance
cache never reach these counters. `capture_dispatch()` marks reuses as `cache`.
`use_backend("astropy")` and `RASTROPY_DISABLE_ACCELERATION=1` force the
original search on new accesses. They leave existing instance caches intact.

## Eligibility and obligations

* The fast path requires version 7.2.4 and an exact `CompositeUnit` built
  from one to eight standard named units in SI, CGS, astrophysical or
  miscellaneous definitions. It accepts finite positive float scales from
  1e−40 through 1e40, nonzero integer or float powers with magnitude at most
  eight, and nonzero `Fraction` powers with numerator magnitude at most 64
  and denominator at most 32. Only known instance fields are eligible.
* When all bases are irreducible members of the target system, Astropy may
  return the input from decomposition and populate more of its lazy fields.
  Such inputs use Astropy. Failed searches propagate directly and are never
  stored. Unknown result fields, aliased source lists and unrecognized
  decomposition state prevent storage.
* Enabled equivalencies must be empty or the standard dimensionless redshift
  relation. The key distinguishes these modes. The guard checks selected
  method identities, module bindings in order and membership of the system's
  base set. The [Rust check](../rust/src/unit_system.rs) holds strong
  references and uses pointer identity without calling unit equality or
  hashing. Custom equivalencies, user-created units, subclasses and detected
  changes take the reference path.

### What follows from the implementation

Within one scope, equal keys imply the same system, equivalency mode,
ordered identities of the named bases, binary64 scale bytes and power tokens.
The pinned named objects prevent address reuse. Integer, float and rational
powers use disjoint token types. The dictionary guard requires equal lengths
and pairwise identical keys and values in iteration order. These checks
exclude collisions caused by approximate unit equality. On a hit the
[replay function](../src/rastropy/_unit_system.py) allocates new base and
power lists, recreates supported self-links and copies a nested decomposition
when present. It performs no new scale arithmetic.

The equivalence argument is conditional. It requires a deterministic,
side-effect-free search on the supported named definitions with ordinary
finite intermediate arithmetic. Under those assumptions the original
search would select the same result, and the unchanged quantity operations
receive the same numerical inputs. There is no machine-checked proof of
the search or of every reachable Astropy cache state.

### What has been checked

[Reference comparisons](../tests/test_unit_system.py) exercise units and
quantities, signed zero, NaN, infinity, empty arrays, non-native byte order,
complex values, warnings, failed conversions, pickles, hashes, repeated reads,
mutation isolation, environment changes, threads, capacity and restoration.
They include a deterministic Hypothesis sample and four original FLRW
classes. [Upstream test outcomes](benchmarks/development265/upstream-results.json)
and [benchmark gates](benchmarks/development265/REPORT.md) are empirical.

Unresolved cases include in-place mutation of named unit internals, new
hooks installed before importing the helper, warning-producing or overflowing
intermediate searches, altered hardware rounding modes, concurrent mutation
and instrumentation that observes the search itself. Identity of private
immutable objects, global cache side effects, allocation counts and traceback
locations are outside the comparison. Use the reference backend when a
calculation relies on those effects.
