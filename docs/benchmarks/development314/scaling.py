"""Exercise ordered covariance blocks built from one measured joint fit."""

import gc
import hashlib
import json
import os
import resource
import subprocess
import sys
import time
from contextlib import nullcontext
from pathlib import Path

from docs.benchmarks.development275.schedule import host, orders, require, sha

HERE = Path(__file__).resolve().parent
ARMS = ("stock", "control", "current", "numpy")
SIZES = {"single": (1, 512), "medium": (10, 128), "large": (50, 32), "super": (200, 4)}


def worker(arm):
    import gammapy
    import numpy as np
    from gammapy.modeling import Covariance, Parameter, Parameters

    require((gammapy.__version__, np.__version__) == ("2.2", "2.5.5"), "profile")
    original = Covariance.get_subcovariance, Covariance.set_subcovariance
    active = arm == "current"
    if active:
        import rastropy as rt
        from rastropy import _native

        require(_native.build_info()["profile"] == "release", "build")
    binary = sha(Path(_native.__file__)) if active else None
    block = np.array(json.loads((HERE / "audit.json").read_bytes())["model"])
    require(block.shape == (5, 5) and block[0, 0] > 0, "joint fit")
    for line in sys.stdin:
        tier, phase = line.split()
        repeats, count = SIZES[tier]
        matrix = np.kron(np.eye(repeats), block)
        idx = [5 * b + i for b in reversed(range(0, repeats, 2)) for i in range(5)]
        group = np.ix_(idx, idx)
        baseline = matrix.copy()
        # Multiplying a negative covariance by an off-diagonal zero in
        # kron creates -0. Gammapy clears cross terms to positive zero,
        # even when the selected square is subsequently restored.
        selected = np.arange(len(matrix)) // 5 % 2 == 0
        cross = np.logical_xor.outer(selected, selected)
        baseline[cross] = 0.0
        expected = matrix[group]
        diag = (block[0, 0] * 2, block[0, 0])
        params = Parameters([Parameter(f"p{i}", 1) for i in range(len(matrix))])
        selection = Parameters([params[i] for i in idx])
        parent = Covariance(params, matrix)
        gc.collect()
        with rt.capture_dispatch() if phase == "trace" and active else nullcontext({}) as log:
            cpu = time.process_time_ns()
            start = time.perf_counter_ns()
            with rt.accelerate_gammapy_covariance() if active else nullcontext():
                if arm == "numpy":
                    for i in range(count):
                        data = matrix[group]
                        data[0, 0] = diag[i % 2]
                        if not np.allclose(matrix[group], data):
                            matrix[idx, :] = 0
                            matrix[:, idx] = 0
                        matrix[group] = data
                else:
                    for i in range(count):
                        child = parent.get_subcovariance(selection)
                        child.data[0, 0] = diag[i % 2]
                        parent.set_subcovariance(child)
                    data = child.data
            wall = time.perf_counter_ns() - start
            cpu = time.process_time_ns() - cpu
        require(parent.data is matrix and matrix.tobytes() == baseline.tobytes(), "parent")
        require(
            data.tobytes() == expected.tobytes() and not np.shares_memory(matrix, data), "child"
        )
        require(original == (Covariance.get_subcovariance, Covariance.set_subcovariance), "restore")
        require(("rastropy" in sys.modules) == active, "scope isolation")
        h = hashlib.sha256(matrix)
        h.update(data)
        doc = dict(
            native=binary,
            calls={"|".join(k): v for k, v in log.items()},
            output=h.hexdigest(),
            count=count,
            wall=wall,
            cpu=cpu,
            peak=resource.getrusage(0).ru_maxrss,
        )
        print(json.dumps(doc), flush=True)


def run(path):
    processes = {}
    output = dict(
        host=host(),
        records={},
        sources={name: sha(HERE / name) for name in ("audit.json", "scaling.py", "SCALING.md")},
    )
    try:
        for arm in ARMS:
            processes[arm] = subprocess.Popen(
                [sys.executable, "-sB", str(Path(__file__).resolve()), "--worker", arm],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                bufsize=1,
                env=dict(os.environ),
            )
        for tier, (_, count) in SIZES.items():
            rows = []
            for i, order in enumerate([list(ARMS), *orders(ARMS, 3)]):
                row = {}
                for arm in order:
                    p = processes[arm]
                    p.stdin.write(tier + (" trace\n" if i == 0 else " time\n"))
                    p.stdin.flush()
                    row[arm] = json.loads(p.stdout.readline())
                    expected = (
                        {
                            f"gammapy.Covariance.{op}_subcovariance|rust|": count
                            for op in ("get", "set")
                        }
                        if i == 0 and arm == "current"
                        else {}
                    )
                    require(row[arm]["calls"] == expected, "route")
                require(len({v["output"] for v in row.values()}) == 1, "products")
                rows.append(dict(order=order, arms=row))
            output["records"][tier] = rows
            print(tier, "checked 12 rounds", flush=True)
        for p in processes.values():
            p.stdin.close()
            require(p.wait(timeout=60) == 0, "shutdown")
    finally:
        for p in processes.values():
            if p.poll() is None:
                p.kill()
                p.wait()
    require(output["host"] == host(), "host")
    with path.open("x") as stream:
        stream.write(json.dumps(output, sort_keys=True, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    if sys.argv[1] == "--worker":
        worker(sys.argv[2])
    else:
        run(Path(sys.argv[1]))
