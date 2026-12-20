"""Run the examples printed in the chart against verified local exposures."""

import warnings
from collections import Counter
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.development373.inputs import identity, names
from docs.benchmarks.development374 import snippets, study, tasks
from docs.benchmarks.development374.outcome import projection
from docs.benchmarks.development374.run import bindings


def check(source):
    original = bindings()
    require(identity(source, full=True) == study.truth("horse")["inputs"], "files")
    for task, spec in tasks.TASKS.items():
        with (
            TemporaryDirectory() as folder,
            chdir(folder),
            warnings.catch_warnings(record=True) as events,
        ):
            warnings.simplefilter("always")
            namespace = {"paths": [source / n for n in names(spec.group)]}
            # Use the local generator, never evaluate text read from the chart or input files.
            with rt.capture_dispatch() as calls:
                exec(snippets.example(task), namespace)
            wanted = Counter()
            keys = ("original", "general", "lazy", "separate", "direct")
            for name, mode in zip(keys, study.MODES, strict=True):
                for key, count in study.route(mode, task).items():
                    n, remainder = divmod(count, study.BATCH[task])
                    require(remainder == 0, "dispatch per invocation")
                    wanted[tuple(key.split("|"))] += n
                state = projection(
                    task, namespace.get(name), Path(name + ".fits"), study.separate(mode)
                )
                require(canonical(state) == canonical(study.truth(task)["answer"]), (task, mode))
            require(calls == wanted and not events, "routes and warnings")
            require(bindings() == original and not list(Path.cwd().iterdir()), "restoration")
            del namespace
            print(task, "matched", len(keys), "methods", flush=True)
    require(identity(source, full=True) == study.truth("horse")["inputs"], "input drift")


if __name__ == "__main__":
    import sys

    check(Path(sys.argv[1]).resolve())
