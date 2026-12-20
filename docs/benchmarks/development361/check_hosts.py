"""Replay the independent stock-only portability observations."""

import json
import subprocess

from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.development309.run import digest
from docs.benchmarks.development361.study import HERE, SELECTED, SHA, TASKS

FIRST = "64d4d65c6b4923f512bb254b161452efa3a47f54"
SECOND = "d352c86e222625cd144ed6f3f4bbc74f0e389432"
ORIGINS = {
    "cpu-local": (FIRST, None),
    "cpu-remote": (FIRST, "50576965535"),
    "cpu-repeat": (SECOND, "50577324039"),
    "math-local": (SECOND, None),
    "math-remote": (SECOND, "50577324039"),
}
VERSIONS = dict(astropy="7.2.4", numpy="2.5.5", pyarrow="23.0.0")


def load(name):
    return json.loads((HERE / f"{name}.json").read_bytes())


def check_hosts(pins, git=False):
    require(set(pins) == set(ORIGINS) | {"cpu-container"}, "host coverage")
    for name, pin in pins.items():
        require(sha(HERE / f"{name}.json") == pin, "host record")
        if name == "cpu-container":
            continue
        record = load(name)
        revision, run = ORIGINS[name]
        require(record["host"]["revision"] == revision and record["job"] == run, "job")
        require(record["data"] == SHA, "source archive")
        cpu = name.startswith("cpu")
        path = HERE / ("hosts.py" if cpu else "math_probe.py")
        fingerprint = record["script" if cpu else "revision"]
        require(fingerprint == sha(path), "probe source")
        if git:
            content = subprocess.check_output(
                ["git", "show", f"{revision}:{path.relative_to(ROOT)}"],
                cwd=ROOT,
            )
            require(digest(content) == fingerprint, "historical probe")
    remote, repeat, local = (load(f"cpu-{s}") for s in ("remote", "repeat", "local"))
    require(remote["stats"] == repeat["stats"] and remote["runs"] == repeat["runs"], "repeat")
    require(local["runs"]["default"] == load("cpu-container"), "container")
    require(local["runs"]["default"]["cases"] == local["runs"]["reduced"]["cases"], "local")
    require(remote["runs"]["reduced"]["dispatch"] == local["runs"]["default"]["dispatch"], "CPU")
    ref = load("reference")
    for task, n in zip(TASKS, (7, 20, 183), strict=True):
        stats = remote["stats"][task]
        require(stats["changed"] == n and 0 < stats["max_difference"] <= 2**-51, "rounding")
        require(local["stats"][task]["changed"] == 0, "local mask")
        normal, reduced = (remote["runs"][s]["cases"][task] for s in ("default", "reduced"))
        stages = normal["stages"]
        changed = {k for k in stages if stages[k] != reduced["stages"][k]}
        require(changed == {"arctan2", "degrees"}, "stage")
        for host in (remote, local):
            for test in host["runs"].values():
                case = test["cases"][task]
                require(
                    case["count"] == SELECTED[task] and case["error"] <= 1.14e-14, "independent"
                )
                require(
                    case["input"] == ref[task]["input"] and case["output"] == ref[task]["output"],
                    "IDs",
                )
                require(test["versions"] == VERSIONS, "packages")
        catalog = load(task)["gate"]["catalog"]
        timed = reduced if task == "super" else normal
        require(
            catalog["file"] == timed["file"] and catalog["fields"][3] == timed["radius"],
            "timed file",
        )
    a, b = load("math-local"), load("math-remote")
    require(a["numpy"] == b["numpy"] and a["system"] != b["system"], "environment")
    for probe, stock in ((a, local), (b, remote)):
        items = probe["fingerprints"]
        require(probe["different"] == probe["maxima"] == 0, "system libm")
        require(items["system"] == items["numpy"], "hypot agreement")
        stages = stock["runs"]["default"]["cases"]["super"]["stages"]
        require(
            stages["numerator"] == items["numpy"] and stages["degrees"] == items["degrees"],
            "replay",
        )
    changed = {k for k, v in a["fingerprints"].items() if v != b["fingerprints"][k]}
    require(changed == {"numpy", "system", "degrees"}, "operands")
    print("Verified stock-only CPU and system math comparisons at all three sizes")
