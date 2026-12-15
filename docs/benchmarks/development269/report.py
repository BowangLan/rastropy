"""Independently audit and summarize the M17 series without network access."""

import argparse
import hashlib
import itertools
import json
import math
import random
from pathlib import Path
from statistics import median

import numpy as np

HERE = Path(__file__).resolve().parent
ARMS = ["stock", "control", "reuse"]
SEED = 20261215
FIELDS = {
    "medium": (2, 1995, 514),
    "large": (4, 2201, 943),
    "super": (8, 2201, 1800),
}
LINES = [
    23,
    24,
    25,
    26,
    27,
    29,
    30,
    57,
    58,
    84,
    100,
    122,
    136,
    164,
    178,
    179,
    193,
    202,
    203,
    204,
    220,
    221,
    222,
    257,
    284,
    302,
]


def check(ok, what):
    if not ok:
        raise ValueError(what)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def signature(data):
    return sha(json.dumps(data, sort_keys=True, allow_nan=False).encode())


def verified_inputs(root, data):
    env = data["environment"]
    check((env["seed"], env["rounds"]) == (SEED, 7), "protocol")
    check(
        len(env["affinity"]) == 1
        and all(
            env["settings"][k + "_NUM_THREADS"] == "1"
            for k in ("OMP", "OPENBLAS", "MKL", "RAYON", "NUMEXPR")
        ),
        "single CPU",
    )
    study = root / "docs/benchmarks/development269"
    for name, path in {
        "manifest_sha256": study / "inputs.json",
        "consumer_lock": study / "consumer/uv.lock",
        "worker_sha256": root / "benchmarks/m17.py",
        "series_sha256": root / "benchmarks/m17_series.py",
    }.items():
        check(sha(path.read_bytes()) == env[name], name)
    inputs = json.loads((study / "inputs.json").read_bytes())
    check(sha(inputs["sesame.txt"]["body"].encode()) == inputs["sesame.txt"]["sha256"], "resolver")
    check(len(inputs) == 11 and len(set(v["sha256"] for v in inputs.values())) == 11, "input count")
    return inputs


def geometry(evidence, tier, inputs):
    _, ny, nx = FIELDS[tier]
    full = tier == "super"
    check(evidence["coordinate"] == [275.19583333, -16.17166667], "target coordinate")
    check(not evidence["warnings"] and not evidence["stderr"], "diagnostics")
    check(
        evidence["stdout"] == ("(2201, 1800)\n(2623, 2424)\n(1800, 2201)\n" if full else ""),
        "shape displays",
    )
    check([s[0] for s in evidence["steps"]] == (LINES if full else []), "source order")
    check(evidence["requests"] == [inputs["sia.xml"]["url"]] * (2 if full else 0), "SIA")
    check(
        len(evidence["headers"]) == 1 + full and all("RA---TAN" in s for s in evidence["headers"]),
        "WCS",
    )
    check(len(set(evidence["headers"])) == 1, "output WCS consistency")
    arrays = evidence["arrays"]
    required = {"ordinary." + k for k in ("array", "footprint", "array_bgmatch", "_")}
    if full:
        required.update(("plot.array", "plot.footprint"))
        check(arrays["ordinary.array"] == arrays["plot.array"], "plot mosaic")
        check(arrays["ordinary.footprint"] == arrays["plot.footprint"], "plot footprint")
        tables = evidence["tables"]
        check(tables["ordinary"] == tables["plot"], "selections")
        check(
            tables["ordinary"][1] == [inputs[f"{i}.fits.gz"]["url"] for i in range(8)], "tile order"
        )
    check(
        set(evidence["plot_sha256"]) == ({"png", "svg", "pdf"} if full else set()), "plot formats"
    )
    check(set(arrays) == required, "mosaics")
    check(arrays["ordinary._"] == arrays["ordinary.footprint"], "match footprint")
    check(arrays["ordinary.array_bgmatch"] != arrays["ordinary.array"], "background effect")
    for a in arrays.values():
        check(a["shape"] == [ny, nx] and a["strides"] == [8 * nx, 8], "geometry")
        check(
            a["dtype"] == "<f8" and a["finite"] == nx * ny and a["nbytes"] == nx * ny * 8, "pixels"
        )
        check(a["owned"] is True and a["writeable"] is True, "array flags")
        check(len(bytes.fromhex(a["sha256"])) == 32, "array digest")
    check(all(len(bytes.fromhex(v)) == 32 for v in evidence["plot_sha256"].values()), "plot digest")


def check_interruption(data, study):
    check(
        data["environment"]["commit"] == "1168fb07178c5ca55aad59bf273530c0bb5d3328",
        "worker revision",
    )
    check(
        sha((study / "resume.py").read_bytes())
        == "f6221e47d91c328a6cafa3343a3465607d4d163bf94ebd848b866d532ae365db",
        "continuation code",
    )
    samples = data["samples"]
    prefix = "".join(json.dumps(s, allow_nan=False) + "\n" for s in samples[:52])
    check(
        sha(prefix.encode()) == "bf347c6c2f09a764c78c65fce3be04219f14cebb439f7d07a3942a4cf61105c5",
        "earlier journal",
    )
    second = "".join(json.dumps(s, allow_nan=False) + "\n" for s in samples[:62])
    check(
        sha(second.encode()) == "c3cf1c94f559385ae07fa0b605155b971a3179a4aa2b80d8dbc116d7afca0009",
        "second journal",
    )
    lines = []
    for i, s in enumerate(samples[:53]):
        name = f"{s['tier']}-{s['round']}-{s['arm']}.json"
        lines.append(f"start {name}")
        if i < 52:
            lines.append(f"accepted {name} {round(s['elapsed_ns'] / 1e9, 4)} s")
    check(lines == (study / "first-attempt.txt").read_text().splitlines(), "interruption log")


def verify(data, root, raw=None):
    inputs = verified_inputs(root, data)
    build = data["build"]
    check(
        build["versions"]["astropy"] == "7.2.4" and build["versions"]["reproject"] == "0.21.0",
        "build",
    )
    check(len(bytes.fromhex(build["native_sha256"])) == 32, "native digest")
    check(len(data["samples"]) == 72 and set(data["observations"]) == set(FIELDS), "series size")
    rng = random.Random(SEED)
    pos = 0
    for tier, (n, _, _) in FIELDS.items():
        e = data["observations"][tier]
        geometry(e, tier, inputs)
        first_route = None
        orders = list(itertools.permutations(ARMS))
        rng.shuffle(orders)
        orders.insert(0, tuple(ARMS))
        orders.append(rng.choice(orders[1:]))
        for i, order in enumerate(orders):
            for arm in order:
                point = data["samples"][pos]
                pos += 1
                check((point["tier"], point["round"], point["arm"]) == (tier, i, arm), "order")
                check(point["evidence_sha256"] == signature(e), "observation")
                row = {
                    k: v
                    for k, v in point.items()
                    if k not in ("evidence_sha256", "record_sha256", "round")
                }
                row.update(**build, evidence=e)
                check(point["record_sha256"] == signature(row), "worker digest")
                if raw:
                    path = raw / f"{tier}-{i}-{arm}.json"
                    check(json.loads(path.read_bytes()) == row, "raw result")
                stages = point["stages_ns"]
                check(
                    len(stages) == (3 if n == 8 else 2)
                    and all(type(t) is int and t > 0 for t in stages),
                    "stages",
                )
                check(
                    sum(stages) <= point["elapsed_ns"] and point["peak_kib"] > 0, "clock or memory"
                )
                route = point["route"]
                if arm != "reuse":
                    check(route is None, "control routing")
                else:
                    if first_route is None:
                        first_route = route
                    check(route == first_route and route["fallbacks"] > 0, "unstable routing")
                    check(route["stores"] == route["misses"] == 4 * n, "miss count")
                    check(route["hits"] == 4 * n * (len(stages) - 1), "hit count")
                    check(
                        0 < route["peak_bytes"] <= 640 * 2**20 and route["evictions"] == 0,
                        "retention",
                    )
                    check(route["restored"] and route["retained_bytes"] == 0, "restoration")
    if raw:
        lines = (raw / "events.jsonl").read_bytes().splitlines()
        check([json.loads(s) for s in lines] == data["samples"], "journal")


def interval(a, b):
    idx = np.random.default_rng(SEED).integers(0, 7, (2000, 7))
    ratios = np.median(np.asarray(a)[idx], axis=1) / np.median(np.asarray(b)[idx], axis=1)
    return np.percentile(ratios, [2.5, 97.5]).tolist()


def verdict(ratio, ci, aa, noise):
    limit = max(0.05, 2 * abs(aa - 1))
    if noise[0] < 0.95 or noise[1] > 1.05 or 1 - limit <= ratio <= 1 + limit:
        return "inconclusive"
    if ratio > 1 and ci[0] > 1:
        return "faster"
    if ratio < 1 and ci[1] < 1:
        return "slower"
    return "inconclusive"


def summaries(data):
    result = []
    for tier, (n, ny, nx) in FIELDS.items():
        groups = [
            [s for s in data["samples"] if s["tier"] == tier and s["round"] and s["arm"] == arm]
            for arm in ARMS
        ]
        check(all(len(g) == 7 for g in groups), "paired rounds")
        times = [[s["elapsed_ns"] for s in g] for g in groups]
        a, b, c = times
        ratio = median(a) / median(c)
        aa = median(a) / median(b)
        ci, noise = interval(a, c), interval(a, b)
        check(all(map(math.isfinite, ci + noise)), "intervals")
        result.append(
            dict(
                tier=tier,
                n=n,
                pixels=nx * ny,
                ratio=ratio,
                aa=aa,
                ci=ci,
                noise=noise,
                outcome=verdict(ratio, ci, aa, noise),
                times=times,
                rss=[max(s["peak_kib"] for s in g) / 1024 for g in groups],
                first=[median(s["stages_ns"][0] for s in g) for g in groups],
                last=[median(s["stages_ns"][-1] for s in g) for g in groups],
                route=groups[2][0]["route"],
            )
        )
    return result


def report(results):
    lines = [
        "# Repeated WCS grids in 2MASS mosaics",
        "",
        "Times are medians in seconds over seven rounds. A and B are independent",
        "stock workers. All intervals use paired 95% bootstrap percentiles.",
        "[Protocol](METHOD.md) · [Worker records](measurements.json) · "
        "[Interactive chart](results.html)",
        "",
        "| Tiles | A | B | Reuse | A / reuse | Interval | A / B | Interval | Verdict |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]

    def bounds(x):
        return f"{x[0]:.3f}–{x[1]:.3f}"

    for s in results:
        a, b, c = [median(g) / 1e9 for g in s["times"]]
        lines.append(
            f"| {s['n']} | {a:.3f} | {b:.3f} | {c:.3f} | {s['ratio']:.3f}× | {bounds(s['ci'])} | "
            f"{s['aa']:.3f} | {bounds(s['noise'])} | {s['outcome']} |"
        )
    lines.extend(
        [
            "",
            "First and last are the initial coadd and the final background-matched coadd.",
            "These intervals lie inside the workflow clock. Their medians need not add",
            "to the overall median. RSS is the largest timed worker peak in MiB.",
            "",
            "| Tiles | First A / reuse (s) | Last A / reuse (s) | Entries | Hits | "
            "Cached MiB | RSS A / B / reuse |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for s in results:
        r = s["route"]
        times = [
            " / ".join(f"{t / 1e9:.3f}" for t in stage[::2]) for stage in (s["first"], s["last"])
        ]
        rss = " / ".join(f"{x:.1f}" for x in s["rss"])
        lines.append(
            f"| {s['n']} | {times[0]} | {times[1]} | {r['stores']} | {r['hits']} | "
            f"{r['peak_bytes'] / 2**20:.1f} | {rss} |"
        )
    return "\n".join([*lines, ""])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--raw", type=Path, help="also compare to all worker JSON files and event journal"
    )
    parser.add_argument("--generate", action="store_true")
    args = parser.parse_args()
    data = json.loads((HERE / "measurements.json").read_bytes())
    verify(data, HERE.parents[2], args.raw)
    check_interruption(data, HERE)
    results = summaries(data)
    table = report(results)
    payload = json.dumps(results, separators=(",", ":"), allow_nan=False)
    page = HERE / "results.html"
    prefix, rest = page.read_text().split('id="samples">')
    old, suffix = rest.split("</script>", 1)
    path = HERE / "REPORT.md"
    if args.generate:
        page.write_text(prefix + 'id="samples">' + payload + "</script>" + suffix)
        path.write_text(table)
    else:
        check(old == payload and path.read_text() == table, "stale presentation")
    print(table)


if __name__ == "__main__":
    main()
