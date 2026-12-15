# Check the whole ZTF tile after a FITS round trip

The [timing experiment](METHOD.md) used commit
`0cca65223734c444aef3a16bd7525cab6d3a47a5`. It reads original nested
DR24 records. This **separate correctness check** used the extension
from `6c00fc8ce3e6fa617dac806b323e8ce165ea5c30`. The second build
added acceptance of quiet NaNs hidden by mask bits for standard and
robust scatter. No timing from the first build is attributed to that change.

The [example](../../../examples/visit_scatter.py) computes all five
statistics for every eligible source and explicitly assigns the unit to
each output. The timing experiment instead applies a selection, and
unpacking the transposed triple there follows Astropy's original behavior
including the loss of the unit on the three unpacked columns.

## Coverage

The [native check](fits_check.py) reads all seven row groups as 14
batches of whole objects, with up to 65,536 objects per batch. There
are 899,259 input objects with 18,700,759 visits. The 20-valid-visit
requirement keeps 195,600 distinct IDs with 15,944,659 visits, including
1,994,075 masked positions. The program checks that no eligible ID occurs
in more than one batch or refers to more than one eligible record.

For each batch, compute a catalog using the original magnitudes and
quality mask. Write the visits to an in-memory FITS table and read it with
`memmap=False`. Verify that the masks and visible magnitudes survived and
that the missing payloads are now NaNs. Run the example again. Require
one Rust grouping and three Rust aggregates in each run. Check the input
state after both calls, the group keys and every result column, including
units, output types, masks and value bits normalized for byte order.
Scientific result bytes agreed across both representations.

The [records](fits.json) retain the two complete hashes in their original
byte order, so the hashes can differ. They also include a stock comparison
of every 128th sorted object starting with the first, plus the last object
in each batch. All 1,548 sampled objects agreed. This systematic sample
can miss behavior correlated with order. Both accelerated runs share code,
so the round trip alone cannot establish parity with Astropy.

## Independent full reference

The [full stock run](stock.json) checked **all 195,600 eligible objects**.
All 14 batch digests matched the corresponding accelerated FITS results,
including the object IDs, five floating results, masks and units. All
input counts agreed and neither program emitted a warning. This comparison
covers the entire eligible population under this particular predicate
in this file. The sampled objects above are part of the same population.

The [reference script](fits_reference.py) uses fresh processes without
importing Rastropy. It locates the first point of each object and sums
validity flags over the original runs using `reduceat`. The accelerated
script uses the survey reader's object row numbers with `bincount`.
The two selection methods have the same mathematical result when each
record is a contiguous run numbered from one and its points share a row
number. The reader checks the nested lengths. Both paths still share
the quality predicate, input reader, FITS implementation, public example
and digest encoder. The comparison is conditional on these components.

Review the [offline verifier](verify_fits.py) or run it against the
published records from the repository root. It checks the two file hashes,
reader and script identities, version agreement, batch order, counts and
every catalog digest. It requires no network or survey input.

```sh
study=docs/benchmarks/development273
PYTHONPATH="$PWD" uv run --no-sync --locked python "$study/verify_fits.py" \
    "$study/fits.json" "$study/stock.json"
```

## Reproduce from the public file

Run from the repository root on the [benchmark environment](METHOD.md#reproduction).
Use the pinned local tile, an installed release build and the stated
Python and dependency versions. For the published results they were
Python 3.12.16, Astropy 7.2.4, NumPy 2.5.5 and PyArrow 23.0.0.
A release wheel from a different build may have a different binary hash.
Both replay commands raise on warnings and require Python assertions.

```sh
study=docs/benchmarks/development273
PYTHONPATH="$d/install:$PWD" uv run --no-sync --locked python \
    "$study/fits_check.py" "$tile" > "$d/fits.json"
PYTHONPATH="$PWD" uv run --no-sync --locked python \
    "$study/fits_reference.py" "$tile" --workers 3 > "$d/stock.json"
PYTHONPATH="$PWD" uv run --no-sync --locked python \
    "$study/verify_fits.py" "$d/fits.json" "$d/stock.json"
```

The programs do not measure performance. Worker count changes only
the assignment of independent row groups. Comparing output digests
requires the same software profile and assumes collision resistance.
