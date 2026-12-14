"""Independent test partition for the declared original-object scope runtime.

This reads actual host/distribution metadata without importing the implementation
guard or point-specific Astropy private helpers. Missing mandatory dependencies
raise; an installation error must not silently become a skipped success suite.
"""

import json
import platform
import sys
from importlib.metadata import version


def actual_runtime():
    return {
        "implementation": platform.python_implementation(),
        "python_minor": tuple(sys.version_info[:2]),
        "python_version": platform.python_version(),
        "platform": sys.platform,
        "versions": {name: version(name) for name in ("astropy", "numpy", "scipy")},
    }


def declared_scope_runtime(info):
    """Mirror the published admission tuple independently of production code.

    Production declares CPython3.12, not a particular 3.12 patch. The empirical
    148b/c receipts remain scoped to the actually tested 3.12.16 interpreter.
    """
    return (
        info["implementation"] == "CPython"
        and tuple(info["python_minor"]) == (3, 12)
        and info["platform"].startswith("linux")
        and info["versions"] == {"astropy": "7.2.4", "numpy": "2.5.5", "scipy": "1.18.1"}
    )


RUNTIME = actual_runtime()
SCOPE_RUNTIME_SUPPORTED = declared_scope_runtime(RUNTIME)
SCOPE_SUCCESS_SKIP_REASON = (
    "Original-cosmology scope success cases require the declared CPython3.12/Linux/"
    "Astropy7.2.4/NumPy2.5.5/SciPy1.18.1 tuple; actual=" + json.dumps(RUNTIME, sort_keys=True)
)
