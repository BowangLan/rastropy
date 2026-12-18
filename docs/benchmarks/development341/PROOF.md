# What does the WCS copy preserve?

The reference is [Astropy 7.2.4 WCS.__deepcopy__](https://github.com/astropy/astropy/blob/v7.2.4/astropy/wcs/wcs.py#L780-L800)
using [CPython 3.12.16 copy](https://github.com/python/cpython/blob/v3.12.16/Lib/copy.py).
The public call stays `w.deepcopy()`. A separate copy must have its own
projection and mutable metadata, preserve aliases within the result,
respect incoming memo entries, and leave the source unchanged. A caller
can observe the order and contents of the memo after the operation.

## Scope and assumptions

* The [Python bridge](../../../src/rastropy/_frame_copy.py) targets
  ordinary, exact WCS objects with the five standard leading fields, an
  exact Wcsprm, no distortion tables or SIP, stock constructors and a
  plain dictionary memo. It retains the warning context and copies the
  C pipeline and ordered Python attributes. The blank two-axis WCS in
  Astropy is temporary. We assume its discarded intermediate allocations
  and silent fix have no other visible effects on this profile.
* The [component guard](../../../src/rastropy/_wcs_components.py) checks
  the ordinary copy protocol on CPython 3.12 with Astropy 7.2.4. Use a
  main-thread scope, default copy hooks, stock classes and no simultaneous
  mutation, inspection of intermediate allocations or reentrant callbacks.
  Python installs a temporary WCS method. It leaves the coordinate frame
  dispatch registry alone. A nested scope uses the outer copier.
* The [Rust walk](../../../rust/src/wcs_components.rs) accepts a pair of
  cached structures with one distinct, plain ICRS or Galactic frame.
  It copies exact lists, dictionaries with atomic string or class keys,
  tuples and the frame. Leaves include ordinary numbers, strings,
  functions, None, class objects and admitted units whose deep copy
  returns the original. Units and functions stay shared as in Astropy.
  Each call has a new working set. The input can share subtrees.
* Limits are 2,048 visits, fewer than 20 pending ancestors on entry,
  at most 16 frame attributes, 64 unit attributes and 4,096 incoming
  integer memo keys. The keep-alive list must already exist. Cycles,
  caller substitutions touching the walk, unsupported objects and
  out-of-bounds walks decline before publishing any new memo entries.
  Python then copies the component cache. A failure there propagates,
  including partial Python memo state. An unsupported WCS goes through
  Astropy. The two decisions are separate.

## Conditional equivalence argument

Start at the first cache edge with the same incoming memo and keep-alive
list. Assume stock atomic methods, a slotless frame with ordinary object
reduction, no exceptions in allocation and enough Python recursion depth.
Induct over the ordered edges of an admitted finite acyclic graph. Relate
each freshly allocated Python object to its new Rust-created counterpart
by identity, leaving shared source atoms fixed.

1. An atomic leaf returns itself. A repeated completed node uses the
   earlier image. A pre-existing substitution triggers the reference
   path. Before completion a back edge would be a cycle, which declines.
2. A dictionary or list allocates one fresh destination and records it
   before visiting children. Dictionary keys are unchanged atoms. After
   each child the same ordered prefix exists under the identity relation.
   The frame also records its image first, copies the state dictionary
   and updates a **different** instance dictionary, as in `_reconstruct`.
3. A tuple changes identity exactly when a child does. An unchanged tuple
   returns its source without a memo entry. A changed tuple enters the
   memo after its children. Every changed node appends its source to the
   keep-alive sequence on completion. Repeated nodes do not append again.
4. With no caller-visible callbacks in the walk, lookups in the original
   memo plus the private additions give the same answers as a single
   growing memo. The key sets are disjoint. Merging additions in insertion
   order and extending the existing keep-alive list therefore preserve
   both orders. The bridge also initializes the empty class slot cache
   on first use.

This proves the graph rules under those premises. It does not prove that
every Python object with those type names satisfies the premises or that
the complete native extension implements the argument without bugs.

## Checked against the implementation

* [4,921 diagrams](graphs.py) exhaust one finite grammar. Each of four
  ordered nodes is a fresh string or a list, tuple or dictionary of one
  or two earlier nodes, with repetition allowed. Dictionary keys are fixed.
  All nodes remain reachable alongside a fixed frame. There are
  1 × 7 × 19 × 37 choices. The test compares the actual kernel with
  `copy.deepcopy`, including memo order, retained source identities,
  edge sharing, tuple reuse and distinct images.
* [Differential tests](../../../tests/test_wcs_components.py) cover four
  projections, cold and warm caches, headers, pixel transforms, independent
  mutation, memo substitutions, hooks, aliasing, cycles, limits, SIP,
  pickling, cutout edges, no overlap, context ownership, exception text
  and partial failure state. The suite also checks a rejecting dictionary
  key whose equality method must never run during Rust admission.
* In a separate [instrumented tutorial](audit.py) each live WCS call
  first ran Astropy on the same source with a shallow copy of the incoming
  memo and a private keep-alive list. The observer paired object identities
  across the result and memo, checked key and value order, and compared
  Wcsprm headers and three pixel probes on private pipeline copies.
  All [4,899 calls](audit.json) matched. Rust copied 4,495 component
  caches. Across calls the observer visited 1,200,681 identity pairs
  and 478,357 memo entries. These counts include repeated inputs.
  A second run in a fresh interpreter produced a byte-identical audit
  summary. The observation can warm lazy state and sits outside all timers.
* The [hosted protocol](METHOD.md) compares independent processes, including
  the two fits, 19 selected snapshots with recorded aliases, warnings,
  streams, eight plots and five normalized output products. The
  [verifier](verify.py) also mutates archived records and requires rejection.
  The eight hosted runs recorded 4,903 WCS initializations and 4,499 Rust
  component copies each. Both counts exceed the local shadow replay by
  four. The runs use different observers and hosts. The cause of the
  count difference is unresolved. The shadow checks apply only to the
  4,899 local copies. All comparisons of tutorial outputs are within host.

## Unresolved obligations

This evidence does not cover arbitrary WCS subclasses, descriptor or
copy protocol changes before import, near-recursion-limit behavior, memory
exhaustion, finalizer, trace or signal observations, concurrent mutation,
all possible sky positions or every FITS encoding. The audit does not
trace unused C storage. The standalone batches sample only the final
quartet of outputs. Different runtimes need their own qualification.
Neither the finite enumeration nor the tutorial proves universal Astropy
parity or estimates how often users copy a WCS.
