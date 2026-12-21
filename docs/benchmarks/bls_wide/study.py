"""Workload, allowed hardware, enrollment and repeated clocks for the wide BLS trial."""

import os
import platform
import re
from pathlib import Path

import numpy as np

from benchmarks.keller_bls import BANDS, grid
from docs.benchmarks.bls_objective import study as scores
from docs.benchmarks.development275.schedule import ENV, ROOT, orders, require, sha
from docs.benchmarks.eclipse_grid.study import SCIENCE, canonical, digest
from docs.benchmarks.keller_sample.study import TARGETS
from docs.benchmarks.record_checks import git_sources
from examples.compare_bls_scores import EPOCHS, OBJECTIVES
from examples.keller_population import read

HERE = Path(__file__).resolve().parent
N = 8192
SETTINGS = {
    ("weighted_" if weighted else "") + score: (weighted, score)
    for weighted in (False, True)
    for score in OBJECTIVES
}
ARMS = ("avx2", "control", "wide", "repeat")
FEATURES = {"avx2", "fma", "avx512f"}
HEX = re.compile("[0-9a-f]{64}")
FILES = (
    *scores.FILES,
    "docs/benchmarks/arm_bls/bounds.py",
    "docs/benchmarks/weighted_bls/bounds.py",
    "docs/benchmarks/weighted_bls/PROOF.md",
    "docs/benchmarks/arm_bls/PROOF.md",
    ".github/workflows/bls-wide.yml",
    *(
        f"docs/benchmarks/bls_wide/{part}"
        for part in (
            "study.py",
            "worker.py",
            "run.py",
            "measure.sh",
            "sources.txt",
            "bounds.py",
            "METHOD.md",
            "PROOF.md",
        )
    ),
)


def sources(revision=None):
    package = (HERE / "sources.txt").read_text().splitlines()
    require(
        package == sorted(set(package)) and "rust/src/bls/unit/wide.rs" in package,
        "native inventory",
    )
    require(len(set(FILES)) == len(FILES), "distinct sources")
    if revision:
        hashes = git_sources(revision, FILES, package)
    else:
        hashes = {p: sha(ROOT / p) for p in (*FILES, *package)}
    return dict(count=len(hashes), digest=digest(canonical(hashes)))


def hardware():
    rows = Path("/proc/cpuinfo").read_text().splitlines()
    features = [set(x.split(":", 1)[1].split()) for x in rows if x.startswith("flags")]
    names = sorted({x.split(":", 1)[1].strip() for x in rows if x.startswith("model name")})
    require(features and names and platform.machine() == "x86_64", "Linux x86-64 CPU inventory")
    supported = sorted(set.intersection(*features) & FEATURES)
    return dict(
        models=names, flags=supported, eligible=FEATURES == set(supported), cpus=len(features)
    )


def settings(practice):
    return (TARGETS[:2], 257) if practice else (TARGETS, N)


def sampled(key, span, count=N):
    """Select the same binary64 periods without allocating an entire long grid."""
    lo, hi, *_ = BANDS[key]
    last = int(np.floor((hi / lo - 1) / 0.0005 * span))
    require(2 <= count <= last + 1 and last < 2**41 and count <= N, "stratified sample")
    ids = np.arange(count, dtype=np.int64) * last // (count - 1)
    df = 0.0005 / (hi * span)
    frequencies = 1 / hi + ids * df
    frequencies[-1] = min(frequencies[-1], 1 / lo)
    return 1 / frequencies, grid(key, 0.0005)[1], ids


def inputs(practice):
    targets, count = settings(practice)
    for name in targets:
        t, y, s = read(EPOCHS, name)
        span = np.ptp(t)
        for band in BANDS:
            p, d, indices = sampled(band, span, count)
            yield name, band, t, y, s, p, d, indices


def dense_count(t, y, s, p, d, weighted):
    """Count eligible periods independently of the instrumented Rust worker."""
    require(len(t) <= 8192 and len(d) >= 4 and len(p) <= 100_000, "one native chunk")
    weight = 1.0 / s**2 if weighted else np.ones_like(y)
    total = 0.0
    for x in weight:
        total += float(x)
    exp = float(np.max(np.abs(y - np.median(y))))
    if np.all(weight == 1):
        eligible = 1e-8 <= exp <= 1e8
    else:
        eligible = 2**-16 <= exp <= 4096 and 1 <= total <= 2**26 and min(weight) >= total / 2**18
    width = np.ceil(p / (min(d) / 10))
    require(np.max(width) <= 2001, "count range")
    direct = (width <= 10) | (width < 8 * len(t))
    return int(direct.sum()) if eligible else 0


def variant(arm):
    require(arm in ("stock", *ARMS), "arm")
    return {"control": "avx2", "repeat": "wide"}.get(arm, arm)


def sequence(practice):
    order = [[-1, name] for name in ("stock", "avx2", "wide")]
    if not practice:
        order.extend([i, arm] for i, row in enumerate([ARMS, *orders(ARMS, 2)]) for arm in row)
    return order


def check_head(h):
    host = h["host"]
    require(type(h["practice"]) is bool and h["plan"] == sequence(h["practice"]), "planned visits")
    require(
        host["environment"] == ENV and len(host["cpus"]) == 1 and host["python"] == "3.12.16",
        "runtime",
    )
    require(host["platform"].startswith("Linux-") and "x86_64" in host["platform"], "linux")
    cpu = h["hardware"]
    require(host["model"] in cpu["models"] and cpu["cpus"] > 0, "CPU model")
    eligible = set(cpu["flags"]) == FEATURES
    require(eligible is cpu["eligible"] and (eligible or h["practice"]), "eligible CPU")
    require(
        host["schedule"] == sha(ROOT / "docs/benchmarks/development275/schedule.py"), "schedule"
    )
    binaries = h["binaries"]
    require(set(binaries) == {"avx2", "wide"}, "both implementations")
    for key in ("wheel", "native"):
        require(
            len({v[key] for v in binaries.values() if HEX.fullmatch(v[key])}) == 2,
            "different wheels",
        )


def validate(science, practice):
    """Check full sample coverage, fingerprints, positions and independent mask arithmetic."""
    targets, count = settings(practice)
    require(set(science) == set(SETTINGS), "settings")
    designs = list(inputs(practice))
    total = 0
    for key, (weighted, score) in SETTINGS.items():
        rows = science[key]
        require(len(rows) == len(targets) * 2, "all systems and bands")
        for row, (name, band, t, y, s, p, d, ids) in zip(rows, designs, strict=True):
            require((row["name"], row["band"]) == (name, band), "target order")
            require(row["objective"] == score and row["weights"] is weighted, "mode")
            require(
                row["input"] == digest(np.stack((t, y, s))) and row["ids"] == digest(ids), "inputs"
            )
            require(row["size"] == [len(t), count, len(d)], "sample sizes")
            require(row["dense"] == dense_count(t, y, s, p, d, weighted), "dense trials")
            require(HEX.fullmatch(row["state"]), "model state")
            values = row["hashes"]
            require(
                set(values) == {*SCIENCE, "mask"} and all(map(HEX.fullmatch, values.values())),
                "all fields",
            )
            field = "log_likelihood" if score == "likelihood" else "depth_snr"
            require(
                values["period"] == digest(p) and values["power"] == values[field],
                "result identity",
            )
            k = row["winner"]
            require(
                0 <= k < count and row["original_index"] == ids[k] and row["days"] == p[k], "peak"
            )
            require(
                row["power"] > 0 and 0 < row["duration"] < p[k] and 1 <= row["ties"] <= count,
                "fitted box",
            )
            half = p[k] / 2
            mask = np.abs((t - row["center"] + half) % p[k] - half) < row["duration"] / 2
            require(values["mask"] == digest(mask) and row["inside"] == mask.sum(), "mask")
            total += row["dense"]
    require(total > 0, "screened periods")
    return total


def check_visit(head, r, i, seen, ref, dense):
    mark, arm = head["plan"][i]
    mode = variant(arm)
    pid = r["pid"]
    require(type(pid) is int and pid > 0 and pid not in seen, "fresh process")
    seen.add(pid)
    require((r["round"], r["arm"]) == (mark, arm), "visit order")
    require(r["host"] == head["host"] and r["warnings"] == [], "machine and warnings")
    require(r["stack"] == scores.STACK and r["outcome"] == ref, "reference agreement")
    require(type(r["kib"]) is int and r["kib"] > 0, "peak memory")
    expected = 4 * 2 * len(settings(head["practice"])[0])
    if mode == "stock":
        require(r["build"] is r["native"] is r["wide"] is None and r["calls"] == 0, "stock import")
    else:
        require(
            r["native"] == head["binaries"][mode]["native"] and r["calls"] == expected,
            "native route",
        )
        scores.check_build(r["build"])
        actual = (dense if head["hardware"]["eligible"] else 0) if mode == "wide" else None
        require(r["wide"] == actual, "wide trial count")
    times = r["timings"]
    require(set(times) == (set() if mark < 0 else set(SETTINGS)), "timing coverage")
    for values in times.values():
        require(
            set(values) == {"wall", "cpu"}
            and all(type(x) is int and x > 0 for x in values.values()),
            "clocks",
        )


def public_status():
    return dict(
        run=os.environ.get("GITHUB_RUN_ID"),
        attempt=os.environ.get("GITHUB_RUN_ATTEMPT"),
        hardware=hardware(),
    )


if __name__ == "__main__":
    print(canonical(public_status()).decode())
