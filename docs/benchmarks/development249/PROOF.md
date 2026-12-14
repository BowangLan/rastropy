# Parquet correctness and limits

This study separates the unchanged Astropy operation, a new packed
representation and the statistical recipe. [The acceptance tests](verify.py)
run with assertions enabled. The oracle for tables is stock Astropy 7.2.4.
The oracle for packed records is an independent PyArrow 23.0.0 and NumPy
preparation followed by ordinary Astropy grouping and reduction. Astropy
has no `read_lightcurves` function with this contract.

## Supported domain and assumptions

* Use stable local regular files, well-formed schemas and metadata, a
  little-endian host with `pread`, compatible floating-point settings
  and enough memory. No concurrent writes, descriptor swaps or
  monkey-patched library internals during a call. Extend neither the
  results nor the native decoder to untrusted malformed file semantics.
* [Table admission](../../../src/rastropy/table/_parquet.py) requires
  the local Table or QTable class, the original Parquet reader in
  the default registry, PyArrow 23.0.0, Astropy 7.2.4, NumPy
  2.5.5 and available pandas. See [the supported options](../../table.md#parquet-catalogs).
  Plain signed integers and floats of four or eight bytes can be scalars
  or fixed lists. At least one selected fixed list is required. Projection
  preserves file order. Schema-only reads, filters, nulls, pandas metadata,
  serialized mixins, incompatible encodings and oversize inputs use the
  original implementation when detected.
  The call may supply `format="parquet"` or omit it for `.parq` and
  `.parquet` paths, including mixed case. A filename only enables
  consideration. Astropy's [registry](https://docs.astropy.org/en/stable/io/registry.html)
  still resolves the actual format and reader. A per-call shallow copy
  of the registry shares the registered mappings. It delegates reader
  lookup to the original and intercepts only the pinned Parquet function.
  The original TableRead handles final class conversion, units and
  descriptions. On decline restore a registry-opened stream's position
  before passing it to the stock reader. Assume no concurrent changes
  to registry methods, global callbacks or the filesystem during a read.
* [The physical decoder](../../../rust/src/parquet.rs) receives one
  same-file leaf at a time. Accepted V1 pages have at most one repeated
  level, definition level at most four, and plain or dictionary values.
  Limits include 16 million values and 256 MiB per chunk, 32 MiB per
  page body, 64 KiB per page header and 16,384 pages. Snappy and plain
  payloads are accepted. File and chunk checks are separate. See the
  Apache Parquet [encoding](https://parquet.apache.org/docs/file-format/data-pages/encodings/)
  and [nesting](https://parquet.apache.org/docs/file-format/nestedencoding/)
  specifications.
* [Packed input](../../../src/rastropy/table/lightcurve.py) requires
  int64 IDs and counts, and a struct of lists of float64 time, float32
  magnitude, float32 error and int32 flags. Each list length equals
  the declared count. The Arrow path handles empty lists. Missing values
  in a requested record and inconsistent counts are errors. A prefix
  limit applies to **records**, before filtering or grouping. The minimum
  applies separately to each record. Source ID duplicates are allowed.
  Callers must preserve packed invariants if they mutate the arrays.
  The combined read uses `preadv` for up to 96 MiB of compressed visit
  columns per group. A larger set or lack of `preadv` uses separate
  leaf reads when supported. Neither route returns a view into reused
  input storage. A failed native group falls back to Arrow for that
  entire group. The prefix does not require opening later row groups.

## Checked mathematical facts

The [Z3 script](proof.py) first checks satisfiability of assumptions and
then asks for a counterexample. Each of [856 negated statements](raw/proof.json)
was unsatisfiable with Z3 4.15.4.

| Statement family | Cases | Scope |
|---|---:|---|
| Masked XOR equals bit-slice comparison | 448 | Every offset 0 through 7 and width 1 through 56 for any two 64-bit words |
| Dictionary index extraction | 192 | Every offset 0 through 7 and width 1 through 24 for any 64-bit source word |
| Packed groups | 192 | Each of eight lanes at every width 1 through 24 against a direct bit slice, with zero padding for short loads |
| Strictly positive finite error | 1 | All binary32 patterns, including signed zeros, subnormals and nonfinite values |
| Finiteness | 2 | All binary32 and binary64 patterns against the corresponding IEEE predicates |
| Bounds and order | 9 | Destination size, padded word and packed tail, dictionary and list addresses, record endpoints, compaction order, count accumulation and disjoint ordering under stated bounds |
| Dictionary validity and padding | 5 | Maximum of two codes, zero, full code space, lane partition and a partial tail |
| Record traversal | 6 | Page intersections, membership, complete and incomplete intervals, rejection of short records and truncation to the prior length |
| Scratch allocation | 1 | Rounding a positive request up to 4 KiB or 8 MiB fits the 96 MiB cap |

These are proofs of the formulas. Mapping them to Rust reads, page traversal,
allocation, Python dispatch and the compiled extension still requires review
and testing. The solver checks neither the Snappy codec nor Astropy's
floating-point clipping algorithm.

## Algorithm argument

1. In the admitted scalar case all definition levels indicate a present
   value. In the list case define an expected bit vector containing a zero
   at every exclusive prefix sum of the positive lengths and ones elsewhere.
   Its size equals the sum of the lengths. The decoder compares each
   repetition run against this vector starting at the absolute count
   already decoded, including pages starting mid-list. The final partial
   run ignores at most seven padding entries. With correct level parsing,
   equality of all these bits and the final count fixes every boundary.
2. A plain page copies exactly its output byte span. A dictionary page
   indexes a checked entry of the same width. No floating-point conversion
   occurs. Each page advances by its stated count after the count and
   remaining bytes are checked. Induction on the pages gives the physical
   bytes in file order assuming correct header parsing, decompression,
   dictionary construction, level semantics and footer metadata.
3. In [the streaming selector](../../../rust/src/parquet/visits.rs),
   each time, error and flag page clears entries of a byte mask. A
   dictionary entry can be classified once because its bits are constant.
   Where every entry is acceptable, the mask stays unchanged. A bounded
   code space or a checked maximum ensures all actual codes index the
   dictionary. Padding is excluded. Magnitudes then clear nonfinite
   entries. Each surviving visit has finite time and magnitude, finite
   positive error and a zero flag. Count all survivors in the prefix,
   including those from records that miss the source threshold.
4. At each magnitude page boundary, values before the committed length
   describe only completed, retained records. The rest are survivors
   from the current unfinished record in traversal order. Iterate the
   intersection of the record with the page once. A raw length below
   the minimum can never qualify. At record end, commit the provisional
   suffix if it qualifies, otherwise truncate to the prior length.
   The invariant initially holds for an empty output. At prefix end
   the last record is complete, and the suffix is empty. Invalid
   remaining pages in the same chunk invalidate the entire native result.
5. If retained IDs are unique, stable sorting the expanded IDs applies
   just one permutation of the record slices. A pure group-local
   reduction on identical ordered slices commutes with that permutation.
   Sorting the much smaller output gives the same ordering. This relies on
   identical per-slice numerical behavior and no observable cross-group
   side effects. Duplicates, unknown callbacks and unsupported reductions
   go through expanded Astropy grouping. The packed API intentionally
   does not provide the expanded intermediate tables.

## Empirical evidence and unresolved differences

* [Reader tests](../../../tests/test_table_parquet.py) exercise values,
  shapes, masks and fallback, metadata, projection, error precedence,
  codecs, unsupported layouts and malformed chunks.
  [Light-curve tests](../../../tests/test_table_lightcurve.py) compare
  options, count thresholds, nonfinite values, signed zeros, empty and
  null lists, ownership, duplicates and callback behavior. The
  [buffer suite](../../../tests/test_native_buffers.py) exercises invalid
  native arguments. Cases overlap the full suite.
* [Registry cases](../../../tests/test_table_parquet_registry.py)
  compare automatic format detection, conflicting identifiers, priority,
  warnings, errors and mutable column state. [Streaming cases](../../../tests/test_table_parquet_stream.py)
  include a 60-example generated test with arbitrary floating-point bit
  patterns, records spanning pages, undersized and excessive counts, short
  reads, late corruptions, prefix limits and reuse of private buffers.
* [The survey](survey.py) compares all six leaves in each of 35 row
  groups with Arrow byte for byte. [An independent pass](leaves.py)
  checks all 210 digests in smaller batches. These comparisons exercise
  the stand-alone decoder. The fused selector is checked through its
  packed output, counts and final statistics, with native calls counted
  during each file read. The survey assumes each retained ID is unique
  within a file and asserts this before batching the reference reduction.
* [The boundary run](stress.py) additionally compares both packed routes.
  A million rows of sixteen integers exercise the inclusive chunk limit.
  Both adjacent count mismatches and a change to the last two list lengths
  with equal total fail native admission. See [the record](raw/stress.json).
* A bare Astropy Table and the local subclass differ in concrete type.
  On these vector files the bare instance initially has two additional
  cached fields, `_first_colname` and `_meta`. After `len` the remaining
  difference is `_meta`. A plain independent Astropy subclass has the
  same lazy state as the local subclass. Check both states explicitly,
  including column fields, array flags, strides, metadata, parent
  relationships, isolation and a reversible write. Compare the final
  variability products and packed inputs with the separate reference
  process and the [earlier reference](../development247/raw/reference.jsonl).
  See the [admission journal](raw/gate.jsonl) for actual native entries.
* A pandas 3.1.2 round trip in Astropy's `test_parquet_read_pandas`
  returns object dtype where the test requests `U3`. Both the stock
  and substituted-module runs exhibit the same failure. The case uses
  a small table with pandas metadata outside the accelerated domain.
  With pandas 2.3.3
  both pass it. [The wrapper](upstream.sh) changes module globals after
  collection, so already-bound parameters may retain stock classes.
  These runs exercise integration and do not count independent native cases.
* The guarantees exclude equivalence of every possible warning path,
  exception traceback, private attribute, memory allocation, corrupted
  input, library version or floating-point environment. Matching digests
  are empirical evidence assuming SHA-256 collision resistance. No full
  implementation or population-wide equivalence is claimed.
