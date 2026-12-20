"""Compare both sides of all displayed examples to the independent byte-level answers."""

import sys
import warnings
from collections import Counter
from contextlib import chdir
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.development376.outcome import projection
from docs.benchmarks.development376.run import bindings
from docs.benchmarks.development376.snippets import NAMES, PAIRS, example
from docs.benchmarks.development376.study import route, truth
from docs.benchmarks.development376.tasks import BATCH, TASKS, identity


def check(folder):
    original = bindings()
    before = identity(folder)
    for tier, view in product(TASKS, PAIRS):
        ns = {"paths": [folder / p for p in TASKS[tier].paths]}
        ref = truth(tier)
        with TemporaryDirectory() as out, chdir(out), warnings.catch_warnings(record=True) as log:
            warnings.simplefilter("always")
            with rt.capture_dispatch() as calls:
                # Execute locally generated examples only, never text read from the web.
                exec(example(tier, view), ns)
            expected = Counter()
            for mode in PAIRS[view]:
                expected.update(route(mode, tier))
                key = NAMES[mode]
                state = projection(tier, ns[key], Path(key + ".fits"))
                require(canonical(state) == canonical(ref["answer"]), (tier, key))
            require(
                {"|".join(k): v * BATCH[tier] for k, v in calls.items()} == expected,
                tier,
            )
            require(bindings() == original and not log, "cleanup")
            require(not list(Path(out).iterdir()), "extra output")
        del ns
        print(tier, view, "checked", flush=True)
    require(identity(folder) == before, "files changed")


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
