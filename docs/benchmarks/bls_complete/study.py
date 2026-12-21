"""Predeclared complete searches and scope, array, timing and instruction checks."""

from pathlib import Path

import numpy as np

from docs.benchmarks.bls_wide import study as pilot
from docs.benchmarks.development275.schedule import ENV, ROOT, orders, require, sha
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.record_checks import git_sources
from docs.benchmarks.weighted_bls import study as population

HERE = Path(__file__).resolve().parent
SETTINGS = tuple(pilot.SETTINGS)
ARMS = pilot.ARMS
SHARDS = population.timing.SHARDS
TARGETS = pilot.TARGETS
TRIALS = 428_950_215
FILES = tuple(
    dict.fromkeys(
        (
            *pilot.FILES,
            *population.FILES,
            "docs/benchmarks/bls_wide/records.json",
            "docs/benchmarks/bls_wide/verify.py",
            "docs/benchmarks/keller_sample/analysis.py",
            ".github/workflows/bls-complete.yml",
            *(
                "docs/benchmarks/bls_complete/" + p
                for p in (
                    "METHOD.md",
                    "measure.sh",
                    "study.py",
                    "run.py",
                    "worker.py",
                    "sources.txt",
                )
            ),
        )
    )
)


def sources(revision=None):
    package = (HERE / "sources.txt").read_text().splitlines()
    require(package == sorted(set(package)), "ordered source inventory")
    require({"src/rastropy/_demo.py", "rust/src/bls/unit/wide.rs"} <= set(package), "trial source")
    if revision is None:
        values = {n: sha(ROOT / n) for n in (*FILES, *package)}
    else:
        values = git_sources(revision, FILES, package)
    return dict(count=len(values), digest=digest(canonical(values)))


def schedule(shard, practice):
    require(type(shard) is int and 0 <= shard < SHARDS and type(practice) is bool, "shard")
    if practice:
        return [[shard, name, arm] for name in SETTINGS for arm in ("stock", "avx2", "wide")]
    plan = []
    # Use each of four orders once per target, with a fresh permutation for the
    # next target. Rotate settings so a single objective never owns first place.
    rows = orders(ARMS, len(TARGETS))
    for i in range(shard, len(TARGETS), SHARDS):
        for pos in range(4):
            setting = SETTINGS[(pos + i // SHARDS + shard) % 4]
            plan.extend([i, setting, arm] for arm in rows[4 * i + pos])
    return plan


def dense_count(series, periods, widths, weighted):
    """Each monotone period array has a sparse prefix and a dense suffix.

    For all enrolled periods the rounded wrap count is <= 2001. The full
    search is split into contiguous blocks of at most 100,000 periods.
    Within that range both eligibility and the sample threshold are
    independent of block size. Use the sampled-study predicate on each.
    """
    step = min(widths) / 10
    require(step > 0 and periods[0] / step <= 2001, "grid limit")
    return sum(
        pilot.dense_count(*series[:3], periods[j : j + 100000], widths, weighted)
        for j in range(0, len(periods), 100000)
    )


def count_without_grid(series, band, weighted):
    """Independent count from an integer binary search on grid indices."""
    lo, hi, *_ = pilot.BANDS[band]
    t = series.time
    baseline = np.ptp(t)
    last = int(np.floor((hi / lo - 1) / 0.0005 * baseline))
    df = 0.0005 / (hi * baseline)
    widths = pilot.grid(band, 0.0005)[1]
    step = min(widths) / 10
    # Check the predicate's data-dependent part with one definitely dense period.
    if not pilot.dense_count(*series[:3], np.asarray([step * 8]), widths, weighted):
        return last + 1, 0
    a, b = 0, last + 1
    while a < b:
        mid = (a + b) // 2
        f = 1 / hi + mid * df
        if mid == last:
            f = min(f, 1 / lo)
        wrap = int(np.ceil((1 / f) / step))
        if wrap <= 10 or wrap < 8 * len(t):
            b = mid
        else:
            a = mid + 1
    return last + 1, last + 1 - a


def dimensions(series, setting):
    weighted, _ = pilot.SETTINGS[setting]
    return {band: list(count_without_grid(series, band, weighted)) for band in pilot.BANDS}


def check_head(h):
    require(
        canonical(h["plan"]) == canonical(schedule(h["shard"], h["practice"])), "planned visits"
    )
    host = h["host"]
    require(host["environment"] == ENV and len(host["cpus"]) == 1, "one CPU")
    require(
        host["python"] == "3.12.16"
        and host["platform"].startswith("Linux-")
        and "x86_64" in host["platform"],
        "host",
    )
    require(
        host["schedule"] == sha(ROOT / "docs/benchmarks/development275/schedule.py"), "schedule"
    )
    cpu = h["hardware"]
    require(host["model"] in cpu["models"] and cpu["cpus"] > 0, "machine")
    require(cpu["eligible"] is (set(cpu["flags"]) == pilot.FEATURES), "ISA")
    require(cpu["eligible"] or h["practice"], "AVX-512F unavailable")
    bins = h["binaries"]
    require(set(bins) == {"avx2", "wide"}, "two binaries")
    for k in ("native", "wheel"):
        require(
            len({b[k] for b in bins.values() if pilot.HEX.fullmatch(b[k])}) == 2, "installations"
        )


def check_science(science, index, setting, practice):
    series = population.read(index, practice)
    meta = population.metadata(index, practice, series)
    weighted, objective = pilot.SETTINGS[setting]
    require(science["weighted"] is weighted, "weights")
    population.check_science(science, series, meta, objective)
    require(science["counts"] == dimensions(series, setting), "independent dense count")
    for key in pilot.BANDS:
        out = science["bands"][key]
        require(out["sizes"][1] == science["counts"][key][0], "trial count")
        require(out["no_fit"] == [], "no undefined fields")


def validate(h, v, i, seen, expected, count):
    index, setting, arm = h["plan"][i]
    require(
        canonical([v["index"], v["setting"], v["arm"]]) == canonical([index, setting, arm]),
        "visit order",
    )
    mode = pilot.variant(arm)
    require(v["host"] == h["host"] and v["stack"] == pilot.scores.STACK, "stack")
    require(v["warnings"] == [] and v["outcome"] == expected, "unchanged result")
    require(type(v["pid"]) is int and v["pid"] > 0 and v["pid"] not in seen, "fresh interpreter")
    seen.add(v["pid"])
    require(type(v["kib"]) is int and v["kib"] > 0, "peak RSS")
    if mode == "stock":
        require(h["practice"] and v["native"] is v["build"] is v["wide"] is None, "stock")
    else:
        pilot.scores.check_build(v["build"])
        require(v["native"] == h["binaries"][mode]["native"], "native binary")
        actual = (count if h["hardware"]["eligible"] else 0) if mode == "wide" else None
        require(canonical(v["wide"]) == canonical(actual), "number of AVX-512 trials")
    route = None if mode == "stock" else [1, 0, 1, True]
    require(canonical(v["routes"]) == canonical({k: route for k in pilot.BANDS}), "dispatch")
    if h["practice"]:
        require(v["timings"] == {}, "untimed rehearsal")
        return
    require(
        set(v["timings"]) == {"read", "short_grid", "short", "long_grid", "long"}, "timed stages"
    )
    for pair in v["timings"].values():
        require(
            set(pair) == {"cpu", "wall"} and all(type(n) is int and n > 0 for n in pair.values()),
            "positive clocks",
        )
