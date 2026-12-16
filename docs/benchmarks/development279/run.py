"""Launch independent processes on the same CPU set and check every scientific record."""

import hashlib
import json
import os
import platform
import random
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ARMS = ("stock", "control", "previous", "serial", "current")
CASES = ("gallery", "medium", "large", "super")
SEED = 2792026


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def encode(data):
    return json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def schedule():
    # Odd-order Williams design. Each pair of distinct arms occurs twice
    # in adjacent positions. The preliminary correctness round is unscored.
    rng = random.Random(SEED)
    labels = list(ARMS)
    rng.shuffle(labels)
    rows = [[labels[(i + j) % 5] for j in (0, 1, -1, 2, -2)] for i in range(5)]
    rows += [r[::-1] for r in rows]
    rng.shuffle(rows)
    return [list(ARMS), *rows]


def sources():
    return {
        str(path.relative_to(ROOT)): sha(path)
        for path in (
            HERE / "run.py",
            HERE / "worker.py",
            HERE / "consumer/uv.lock",
            HERE / "consumer/pyproject.toml",
            HERE / "replay.sh",
            ROOT / "Cargo.lock",
        )
    }


def build(out, name):
    package = out / name / "rastropy"
    (binary,) = package.glob("_native*.so")
    (wheel,) = (out / f"wheel-{name}").glob("*.whl")
    source = ROOT if name == "current" else out / "old-src"
    wrapper = package / "_geometry.py"
    require(sha(wrapper) == sha(source / "src/rastropy/_geometry.py"), "wrong Python source")
    return dict(
        wheel=sha(wheel),
        native=sha(binary),
        wrapper=sha(wrapper),
        geometry=sha(source / "rust/src/geometry.rs"),
    )


def installation(arm):
    if arm in ("serial", "current"):
        return "current"
    if arm == "previous":
        return arm
    return None


def validate(entry, plan, arm, gate, stock, first):
    route = plan["builds"].get(installation(arm), {})
    require(
        entry["arm"] == arm
        and entry["gate"] is gate
        and entry["cpus"] == plan["cpus"]
        and entry["cases"] == plan["cases"]
        and set(entry["series"]) == set(plan["cases"])
        and entry["native"] == route.get("native")
        and entry["wrapper"] == route.get("wrapper"),
        "wrong role, build, case or CPU",
    )
    for key in ("sample", "source", "versions", "preparation"):
        require(entry[key] == stock[key] == first[key], f"changed {key}")
    for name, row in entry["series"].items():
        for field in ("cpu_ns", "wall_ns", "peak_kib"):
            require(type(row[field]) is int and row[field] > 0, f"{name} {field}")
        for field in ("counts", "arrays", "warnings", "output"):
            require(
                row[field] == stock["series"][name][field] == first["series"][name][field],
                f"{arm} {name} {field}",
            )
        steps = row["checkpoints"]
        if gate and name == "gallery":
            require(
                steps == first["series"][name]["checkpoints"]
                and [s[0] for s in steps] == list(range(1, 29)),
                "gallery state",
            )
        else:
            require(steps == [], "unexpected observation work")
        if gate and route:
            calls = row["calls"]
            require(calls and all(c[3] > 0 for c in calls), "dispatch trace")
            rust = {c[0].split(".")[-1] for c in calls if c[1] == "rust"}
            if name == "gallery":
                require({"to_cartesian", "from_cartesian", "transform"} <= rust, "gallery")
            elif arm in ("serial", "current"):
                require({"to_cartesian", "transform", "dot", "cross"} <= rust, "grid")
        else:
            require(row["calls"] == [], "unexpected dispatch trace")


def main():
    _, folder, *cases = sys.argv
    require(__debug__, "enable Python assertions")
    require(cases and cases == [x for x in CASES if x in cases], "use cases in order")
    out = Path(folder).resolve()
    raw = out / "raw"
    raw.mkdir()
    builds = {arm: build(out, arm) for arm in ("previous", "current")}
    require(builds["previous"]["native"] != builds["current"]["native"], "identical binaries")
    plan = dict(
        revision=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        model=next(
            line.split(":", 1)[1].strip()
            for line in Path("/proc/cpuinfo").read_text().splitlines()
            if line.startswith("model name")
        ),
        platform=platform.platform(),
        python=platform.python_version(),
        cpus=sorted(os.sched_getaffinity(0)),
        environment={
            k: os.environ[k]
            for k in (
                "OMP_NUM_THREADS",
                "MKL_NUM_THREADS",
                "RAYON_NUM_THREADS",
                "OPENBLAS_NUM_THREADS",
                "NUMEXPR_NUM_THREADS",
                "TZ",
                "MPLBACKEND",
                "SOURCE_DATE_EPOCH",
                "PYTHONHASHSEED",
            )
        },
        builds=builds,
        cases=cases,
        sources=sources(),
        seed=SEED,
    )
    record = dict(plan=plan, rounds=[])
    dest = out / "measurements.json"
    require(not dest.exists(), "use a new directory")
    for i, order in enumerate(schedule()):
        group = dict(order=order, index=i, entries={})
        for arm in order:
            target = raw / f"{i:02}-{arm}.json"
            cmd = [
                sys.executable,
                "-sB",
                str(HERE / "worker.py"),
                str(out / "inputs/example.py"),
                str(target),
                arm,
                *cases,
            ]
            if not i:
                cmd.append("--gate")
            env = os.environ.copy()
            env.pop("PYTHONPATH", None)
            if name := installation(arm):
                env["PYTHONPATH"] = str(out / name)
            subprocess.run(cmd, check=True, env=env, cwd=ROOT)
            group["entries"][arm] = json.loads(target.read_bytes())
        stock = group["entries"]["stock"]
        first = record["rounds"][0]["entries"]["stock"] if i else stock
        for arm, entry in group["entries"].items():
            validate(entry, plan, arm, i == 0, stock, first)
        record["rounds"].append(group)
        require(sources() == plan["sources"], "benchmark sources changed")
        tmp = dest.with_suffix(".tmp")
        tmp.write_bytes(encode(record) + b"\n")
        tmp.replace(dest)
        print(f"Verified round {i}", flush=True)
    require(builds == {k: build(out, k) for k in builds}, "builds changed")


if __name__ == "__main__":
    main()
