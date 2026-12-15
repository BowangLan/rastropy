# First complete ordered Time replay

> Historical report. [Archive contents and limits](README.md) · [Workflow guide](../workflow-mix.md)

Both fresh workers executed the complete Astropy 7.2.4 Time Getting Started
section: **32 statements executed, S11 preserved as a source-declared skip**.
All 33 original statements and 147 source lines remain in the inventory.
S28's REMOTE_DATA example ran with explicitly bound, hashed local auxiliary
resources. This is a bounded empirical replay of one core recipe; it is not a
passing dependent-project workflow or a performance measurement.

## Observed result

The raw reference/candidate JSON captures are in `runs/`. Each contains original
source, exact outputs, warnings/errors, source/adapter audits, all per-boundary
raw state graphs, detached comparison views and actual loaded module identity.

- Stdout, stderr, ordered stream events, warnings and exceptions agree exactly.
- All 33 structural state projections agree: captured dual-JD bits, array
  dtype/shape/strides/flags, payload/mask bytes, existing cache/info state and
  declared same-object/shared-buffer relationships. Only explicitly recorded
  actual-type metadata and process-local address diagnostics are excluded from
  that structural projection.
- **Strict observed parity fails.** Actual class/source/MRO records differ in
  30 snapshots, and seven displayed values have different actual type records.
  These differences remain in raw captures and the strict comparison.
- The candidate recorded one unique `time.format` route, to Astropy with reason
  `outside native string domain`, and no Rust route. The worker retained route
  keys without call counts. Original recipe sizes are small. No timing or
  accelerated-coverage credit is claimed.

The final comparator report is separate from the original raw captures. A
structural projection match is not strict behavioral equivalence. Unobserved
namespace values, arbitrary weak referent identity, allocation continuity,
foreign callbacks and the full Time input domain remain outside this evidence.

## Reference and preparation

The oracle is the uv-locked Astropy 7.2.4 environment, not the moving stable
documentation. Source commit is `8b9b5cb9eefc8b6f3821fa09189eadeb5e749947`;
the source/manifest/adapter hashes are independently pinned by the worker.
Rastropy uses the unchanged measured 0.6 source
`a3e7e4c499748c2d7d45ced8b1df331530b1f0f752744f29b5421104988d494d`
and native extension
`714a38aa07d3b710e44f2860bcfa4c1f097947598ec65cad17adcd0d61533ff5`.
Actual candidate module paths and content are checked, not merely metadata
versions or a hash of a different checkout.

The resource context explicitly reads the packaged IERS-B table using its
retained README, binds the Earth-orientation provider, resets/updates ERFA leap
seconds from the pinned local file, rejects range/degraded-accuracy failures,
and blocks the inspected Python network paths. Both workers verified all
resource-byte and global-state restoration checks with zero network attempts.
This is not an operating-system network sandbox.

The guide's original expected output and FLOAT_CMP directives are retained.
The current local-data sidereal result differs slightly from its historical
printed value; **source-doctest text was not certified**. Reference/candidate
comparison used their actual exact outputs under the same explicit resources.
No numeric tolerance was introduced after observing those values.

## Observer and executor obligations

The observer passed 44 bounded tests, including independent before/after raw
fingerprints, protected-property traps, masks/cache/weak-reference behavior,
exact small array footprints and explicit rejection of unknown/oversized
values. Its APIs require disabled automatic GC and quiescent inputs.

Both workers disabled automatic GC during preparation/source/observation and
restored its prior enabled state afterward. They requested no manual collection.
This environment adaptation was declared before the first recipe execution;
it does not prove behavior under arbitrary finalizers or concurrent mutation.

An independent review found that the original executor retained every displayed
object in audit records. That could prolong weak-cache entries. The fixed
executor releases borrowed display objects after each observer boundary and
keeps no additional ones without an observer. It passed all 28 stdlib tests,
including two new lifetime regressions. The Time worker also requires at most
one top-level expression per statement; all 33 pinned statements satisfy this.
Multiple display lifetimes inside one statement need separate admission.

The comparator is tested against truncated inventories, altered skips, missing
or failed observation, changed state/outputs and incompatible resource/policy
evidence. These controls do not authenticate timings or prove mathematical
equivalence. Their source and witnesses are retained with the replay.

## Reproduction boundary

No source notebook was concatenated or silently shortened. The ordinary RST
statements run in order in a shared namespace using Python single-mode display;
this is not an IPython/notebook execution claim. Only candidate caller imports
are adapted. No global Astropy import replacement or native build occurred.

Scripts retain the exact checkout and `/tmp` paths used in this witness. The
source archive preserves that directory layout, helper/resources, original
source/license, pinned adapter and review reproductions. Inspect it without
executing, or recreate those paths in a separate matching environment. Worker
outputs refuse to overwrite existing reports. The byte verifier verifies the
archive without replaying any recipe.
