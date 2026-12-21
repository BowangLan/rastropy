# Why earlier visits can be reviewed together

[Program](../../../examples/wise_prefixes.py) ·
[Per-decision reference](../../../examples/wise_history.py) ·
[Tests](../../../tests/test_wise_prefixes.py) · [Study plan](METHOD.md)

## Domain and observable results

Use the prepared `Visits` arrays accepted by `wise_history.check`,
with plain NumPy arrays, at most 64 visits per source, contiguous
binary64 rows for times and both bands, and positive fluxes and
errors between 10⁻¹² and 10¹² inclusive. No masks, overlapping
writes, concurrent mutations or custom array behavior. Times must
be finite and strictly increasing within each source. Adjacent
times in the study have representable interior midpoints.

For review, supply one `History` per eligible visit, in source and
then visit order. Use the two binary64 vectors of fitted edges from
those same earlier visits. Both must cover their whole prefix and
induce only nonempty blocks. Each internal edge lies strictly
between the first and last time. The program checks the order,
indices and validity of the partition. It cannot infer which
observations generated a valid edge. The experiment records the
actual fit arguments and original edges separately.

Expect the same ordered `Baseline` values and independently writable
high-visit masks, two flags per `Update`, joint alert, counts and
CSV bytes as the reference. Input arrays and fits are read only.
Use the same exclusive file creation rule. The example rejects
unsupported layouts, ranges and incomplete or misplaced histories
with `ValueError`. It does not promise to mimic what the reference
would do with arbitrary invalid inputs. The public Astropy API
and its fallback behavior are unchanged.

## Index and order argument

Take one source covering indices [a,b). The original loop classifies
j = a + 2 through b − 1, in order, using [a,j). The batch iterator
requires exactly these triples and rejects missing or extra entries.
For sources of length 0, 1 or 2, it consumes nothing. A tile boundary
can fall between any two triples. No decision is split.

For row h of a tile define its size `m[h] = j − a` and prefix offset
`p[h] = sum(m[:h])`. The gather maps position `p[h] + k` to
`p[h] + k + (a − p[h]) = a + k`. As k ranges from zero to m[h] − 1
this is precisely [a,j). Each row therefore contains the original
dates, fluxes and errors, in order, excluding the pending visit.
Index arithmetic is exact on the signed 64-bit arrays used here.
A tile contains at most 2,048 × 63 samples per band. The input
array is addressable and every resulting index lies inside it.
This bound applies to temporary packed arrays. The program still
keeps all fitted edges, returned masks and decisions.

Each row is a complete short curve. The
[batched baseline argument](../wise_batch/PARITY.md) applies to it
independently, including equal fluxes, a strict five-sigma cutoff,
the order of floating-point sums and skipped scatter computations.
The sort key is the position of **this row**, so repeated parents
cannot combine decisions. The next step uses the unchanged
`wise_history.bright` function on the original measurement at j.
With equal rounded baseline values all flags, visit records and file
bytes follow by the same operations. No value from the current
or a future visit reaches the baseline. The validation pass sees
the whole input and can reject a malformed future visit.

## Empirical obligations

The indexing identity does not prove that different NumPy reductions
produce equal bits. In particular the earlier argument assumes
that `np.add.reduceat` on the packed rows has the same rounding as
reducing each contiguous row alone. The reference uses NumPy scalars
in several operations where the batch code uses Python floats.
We rely on ordinary binary64 evaluation and compatible library and
processor settings. Neither complex side effects nor exotic floating
point modes are covered.

The small tests enumerate all 4,096 pairs of partitions of seven
earlier visits with fixed test observations, along with shorter
prefixes. They also vary tile breaks, row lengths, fluxes, uncertainties
and values adjacent to the final threshold. The study checks every
observed prefix against Astropy on a pinned stack. These checks
provide evidence on those inputs, not a proof of equality for all
binary64 arrays or empirical validation on other survey populations.
