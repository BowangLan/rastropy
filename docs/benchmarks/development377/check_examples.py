"""Execute each distinct read and export block on the real catalog, one table at a time."""

import gc
import sys
import warnings
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory

from astropy.utils import data

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.development377.oracle import truth
from docs.benchmarks.development377.outcome import projection
from docs.benchmarks.development377.run import bindings
from docs.benchmarks.development377.snippets import NAMES, PAIRS, action, example, setup
from docs.benchmarks.development377.study import CLOCKS, MODES, expected, route
from docs.benchmarks.development377.tasks import CATALOGS, check_file


def check(folder, tier):
    source = folder / CATALOGS[tier].filename
    ref = truth(tier)
    require(check_file(source, CATALOGS[tier]) == ref["inputs"], "input")
    for c in CLOCKS:
        for view, modes in PAIRS.items():
            code = example(tier, c, view)
            compile(code, "<local example>", "exec")
            for mode in modes:
                require(code.count(action(tier, c, mode)) == 1, "operation")
    original = bindings()
    with TemporaryDirectory() as root, chdir(root):
        for mode in MODES:
            read = action(tier, "read", mode)
            whole = action(tier, "map", mode)
            require(whole.startswith(read + "\n"), "read included")
            ns = {"path": source}
            exec(setup("map"), ns)
            with (
                warnings.catch_warnings(record=True) as warnings_seen,
                rt.capture_dispatch() as calls,
            ):
                warnings.simplefilter("always")
                exec(whole, ns)
                name = NAMES[mode]
                info = projection(
                    ns[name], ns["count"], Path(name + ".fits"), tier, ref, warnings_seen
                )
                require(canonical(info) == canonical(expected(tier)), tier)
                require({"|".join(k): v for k, v in calls.items()} == route(mode, tier), "dispatch")
            require(bindings() == original, "restoration")
            del ns
            gc.collect()
        require(len(list(Path(root).iterdir())) == 3, "exports")
    require(check_file(source, CATALOGS[tier]) == ref["inputs"], "unchanged input")
    print(tier, "3 reads and 3 exports checked", flush=True)


if __name__ == "__main__":
    data.conf.allow_internet = False
    folder = Path(sys.argv[1]).resolve()
    for key in sys.argv[2:] or CATALOGS:
        check(folder, key)
