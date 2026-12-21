# Rastropy time series for Astropy 8.0.3

This optional preview accelerates `astropy.stats.bayesian_blocks` and
the fast method of `astropy.timeseries.BoxLeastSquares`. The remaining
Astropy operations use your Astropy installation. The full Rastropy
package for Astropy 7 lives in the same Python namespace. Use separate
environments for the two builds.

```python
import numpy as np
from astropy.stats import bayesian_blocks
from rastropy.stats import bayesian_blocks as fast_blocks
import rastropy as rt

t = np.arange(200.0)
x = np.where(t < 81, 0.0, 2.0)
expected = bayesian_blocks(t, x, 0.1, fitness="measures")
with rt.capture_dispatch(details=True) as calls:
    actual = fast_blocks(t, x, 0.1, fitness="measures")
np.testing.assert_array_equal(actual, expected)
print(calls)
```

Use `rastropy doctor` to check the installed runtime. Use
`rastropy profile analysis.py` to find time spent in these methods.
The script runs once. To keep existing Astropy imports, use
`rastropy profile --scope bayesian-blocks analysis.py` or
`rastropy profile --scope transit-search analysis.py`. For production
use, the same scopes are available as `rt.accelerate_bayesian_blocks()`
and `rt.accelerate_transit_search()`. These context managers temporarily
replace internal Astropy methods. Enter on the main thread and avoid
concurrent calls. Capture dispatch around the scope to include inactive
routes and their reasons.

[Source and measurements](https://github.com/BowangLan/rastropy/tree/main/docs/benchmarks/astropy8_replay)
· [Project](https://github.com/BowangLan/rastropy)

## Building from the repository

The builder stages this manifest with the shared Rust and Python
sources. Use a clean checkout on a supported host. Run the following
from the repository root with uv and the release Rust toolchain.

```sh
out=$(mktemp -d)
bash scripts/build_preview_wheel.sh 3.12 "$out/build" --astropy8
```

The builder verifies the sdist, installs a release wheel into a new
environment and compares the installed package with the staged source.
PyPI is the source of the reference Astropy wheels.
