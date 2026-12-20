"""Run each displayed pair with the prepared files and check its types, pixels and scopes."""

import sys
import warnings
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.development375.outcome import projection, source
from docs.benchmarks.development375.run import bindings, expected
from docs.benchmarks.development375.snippets import example
from docs.benchmarks.development375.study import route
from docs.benchmarks.development375.tasks import BATCH, SHEETS, TASKS, identity


def check(folder):
    original = bindings()
    identity(folder)
    for tier, spec in TASKS.items():
        ref = expected(folder, tier)
        x = source(folder, tier, ref["pixels"])
        dest = "paths" if tier in SHEETS else "image" if len(spec.paths) == 1 else "cube"
        ns = {dest: x}
        with TemporaryDirectory() as out, chdir(out), warnings.catch_warnings(record=True) as log:
            warnings.simplefilter("always")
            with rt.capture_dispatch() as calls:
                # Only execute the local Python generator, never HTML or downloaded code.
                exec(example(tier), ns)
            for key in ("original", "accelerated"):
                value = ns[key]
                result = projection(
                    tier, value if isinstance(value, list) else [value], Path(key + ".png")
                )
                require(canonical(result) == canonical(ref["answer"]), (tier, key))
            arm = "combo" if tier in SHEETS else "current"
            require(
                {"|".join(k): v * BATCH[tier] for k, v in calls.items()} == route(arm, tier), tier
            )
            require(bindings() == original and not log, "cleanup")
            require(not list(Path(out).iterdir()), "extra output")
        del x, ns
        print(tier, "checked", flush=True)


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
