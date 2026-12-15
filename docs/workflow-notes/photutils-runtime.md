# Photutils replay preparation and tested helpers

> Historical report. [Archive contents and limits](README.md) · [Workflow guide](../workflow-mix.md)

These retained sources prepare one complete, pinned Photutils annular-background
and aperture-photometry recipe for later execution. They do not execute that
recipe, render its figures, measure a speedup or earn a project-coverage vote.
The frozen Rastropy 0.6 implementation and active benchmark remain unchanged.

The source plan preserves all 33 ordinary statements, the complete plotting
block and its explicit earlier NumPy import. Both variants of all 35 units
compile with the original source attribution and audited caller-only import
adaptation. The plot block has a fresh namespace; ordinary state continues
across it. Photutils's internal Astropy imports and compiled kernels remain in
place. No dependency is redirected merely because a caller import changes.

The archive contains separate, versioned components:

| Component | Validation scope |
|---|---|
| Admission plan | Exact archived source, statements, plot settings and AST inventory; five stdlib tests |
| Ordered executor | 43 synthetic/inherited tests; ten independent repaired-path checks |
| Clock context | 21 stdlib/fake-module tests and exact call-sequence comparison |
| Array/table observer | 39 small ndarray/Quantity/Table/QTable storage and purity checks |
| Plot context | 24 injected fake-API tests of source/render ordering, artifacts and restoration |

The executor review retains a real failure-path lifetime counterexample and its
repair. Source-retained exception tracebacks are preserved. The observer avoids
lazy metadata/function getters and rejects unknown state. Its 150,000-element
image policy and actual Photutils/figure schemas remain unvalidated; the tests
use at most 256 elements. Unknown/excluded objects cannot become successful
full-state matches. Figure bytes and exact PNG pixel comparison are separate
from object-state observation.

Natural wall-clock execution retains raw date metadata and strict comparisons.
The optional clock helper supports a separately named controlled-input run with
the same admitted time observations on both sides. It does not strip dates or
establish natural-clock parity. Raw plot files retain their timestamps/IDs;
PDF/SVG semantic normalization is not admitted. Plot-source filename/line
attribution and the local error wrapper are explicit direct-replay conventions,
not a claim of complete Sphinx build equivalence.

Before scientific execution, the worker still needs an installed, verified uv
profile; actual loaded source/binary and packaged-data checks; admitted fonts,
backend/default settings and renderer resources; an offline policy; a complete
binding/type-exclusion ledger; and frozen comparison/resource policies. The
worker must inspect cleanup evidence even when context entry or source execution
fails. A null/failed observation is not a parity pass.

`preparation-summary.json` records the component hashes and exact validation
counts. `source-index.json` binds the archive and preview bytes. The byte verifier
checks retained identity only; synthetic tests establish the documented examples,
not a machine proof of all Python/C behavior, callback/finalizer/concurrency or
allocation-failure equivalence. No 100× result or astronomer-population percentage
follows from this preparation.
