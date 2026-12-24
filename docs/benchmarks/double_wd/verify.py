"""Check every journal, rebuild its period axes and refit all recorded maxima with Astropy."""

import argparse
import base64
import hashlib
import json
import subprocess
import zlib
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from docs.benchmarks.development275.schedule import ROOT, require
from docs.benchmarks.double_wd import audit, protocol
from docs.benchmarks.eclipse_grid.study import ARMS, REFERENCE, canonical, digest
from examples import double_wd_search as app

REVISION = "ad5f7e40a86cc14545d06059eaf6da5b6654b99a"
RUN = "50869003810"
JOURNALS = (
    "25dbc179e58b2296e5f74997da061ff731aa2f91ad09e0bbf6f7dd131de368a2",
    "3f3c93c1073f8d82c2324ab6e5e59629a186ac785c36f32577ecec2e032e9b5d",
    "9c7b29e2cc66124e4e640974547d25a2f007268679d8502e6af5076f76c06630",
    "c48811d1f24e54d8e2d7f8c5d0459d06cb09729ac82f420b832f0e91d4575cd6",
    "1d0e08297c77122fb0f9dd2bcb69dc71c8e7dbd587f7ca223df99b438be3c2d5",
    "b8cc5011d053a39471d5c4be0f06219bd5b09a95644d47bf515a6cbdeed1877a",
    "15bc920649fb0b687237268ba608e9402b6cfb0f7d5dc400c92b5bf8e675f8f3",
)
CHUNK = 100_000


def rows(raw):
    lines = raw.splitlines(keepends=True)
    events = [json.loads(line) for line in lines]
    require(b"".join(canonical(e) + b"\n" for e in events) == raw, "journal encoding")
    return events


def visit(result, item, head):
    """One successful fresh process. Exact native accounting on the Rust side."""
    require(result["arm"] == item["arm"] and result["practice"] is False, "arm")
    science = result["science"]
    require([science[k] for k in ("star", "through")] == [item["star"], item["through"]], "input")
    require(result["host"] == head["host"] and result["warnings"] == [], "host or warning")
    rust = item["arm"] not in REFERENCE
    require(result["stack"]["wheel"] == protocol.WHEEL, "wheel")
    require(digest(canonical(result["stack"]["stack"])) == protocol.STACK, "numerical modules")
    require(result["stack"]["native"] == (protocol.NATIVE if rust else None), "native module")
    require(result["rss_kib"] > 0, "memory")
    for key in ("cpu_ns", "wall_ns"):
        clock = result["costs"][key]
        require(set(clock) == {"prepare", *app.RANGES}, "clock")
        require(all(type(v) is int and v > 0 for v in clock.values()), "positive cost")
    require(set(science["bands"]) == set(result["route"]) == set(app.RANGES), "ranges")
    for key, band in science["bands"].items():
        calls = len(list(app.batches(band["count"])))
        expected = dict(calls=calls, accepted=0, declined=0, workers=0)
        if rust:
            expected.update(accepted=calls, workers=1)
        require(result["route"][key] == expected, "dispatch")


def decode(raw, shard):
    """Return one scientific record and four sets of costs for each observing window."""
    head, *events, end = rows(raw)
    plan = protocol.plan(shard)
    require(head["kind"] == "begin" and head["mode"] == "full", "header")
    require(head["shard"] == shard and canonical(head["plan"]) == canonical(plan), "plan")
    require(head["host"]["revision"] == REVISION, "revision")
    require(head["run"] == RUN and head["attempt"] == "1", "workflow")
    require(end["kind"] == "end" and end["visits"] == len(plan) == 8, "complete journal")
    require(len(events) == 16, "every start and finish")
    stamps = [e["at_ns"] for e in (head, *events, end)]
    require(stamps == sorted(stamps), "time order")
    records = {}
    pids = set()
    for i, item in enumerate(plan):
        start, finish = events[2 * i : 2 * i + 2]
        require([start["kind"], finish["kind"]] == ["start", "finish"], "event kind")
        require(start["index"] == finish["index"] == i and start["item"] == item, "event order")
        result = finish["result"]
        visit(result, item, head)
        require(result["pid"] not in pids, "fresh process")
        pids.add(result["pid"])
        rec = records.setdefault(
            item["through"], dict(science=result["science"], visits={}, host=head["host"])
        )
        require(canonical(rec["science"]) == canonical(result["science"]), "identical science")
        rec["visits"][item["arm"]] = {k: result[k] for k in ("costs", "rss_kib", "pid")} | {
            "order": i
        }
    require(set(records) == set(protocol.YEARS), "observing windows")
    require(all(set(r["visits"]) == set(ARMS) for r in records.values()), "arms")
    return head, records


def points(band):
    raw = zlib.decompress(base64.b64decode(band["points"], validate=True))
    values = np.frombuffer(raw, "<f8").reshape(-1, 4)
    require(len(values) == band["maxima"] > 0, "maximum count")
    require(np.all(np.diff(values[:, 0]) > 0), "maximum order")
    peak = band["peak"]
    first = [peak[k] for k in ("index", "period", "transit_time", "duration")]
    require(values[0].tolist() == first, "first maximum")
    return values


def science(record):
    """Rebuild inputs and choices without rerunning the full periodogram."""
    first, t, x = app.observations(record["star"], record["through"])
    require(first == record["first"] and len(t) == record["n"], "observations")
    require(float(t[-1]) == record["span"], "time span")
    require([digest(t), digest(x)] == [record["times"], record["values"]], "photometry")
    best = None
    for key in app.RANGES:
        band = record["bands"][key]
        count, df, widths = app.grid(key, float(t[-1]))
        require(
            [count, df, widths.tolist()] == [band[k] for k in ("count", "df", "widths")], "grid"
        )
        ties = points(band)
        ids = ties[:, 0].astype(np.int64)
        require(ids[-1] < count, "maximum index")
        require(app.periods(key, df, ids).tobytes() == ties[:, 1].tobytes(), "maximum period")
        best = app.choose(best, band["peak"] | {"band": key})
        if key != "short":
            require(record["standard" if key == "long" else "extended"] == best, "first winner")
    return t, x


def refit(record):
    t, x = science(record)
    model = app.BoxLeastSquares(t, x)
    total = 0
    for key in app.RANGES:
        band = record["bands"][key]
        ties = points(band)
        widths = np.array(band["widths"])
        for start in range(0, len(ties), 1000):
            block = ties[start : start + 1000]
            fit = app.power(model, block[:, 1].copy(), widths)
            require(np.all(fit.power == band["peak"]["power"]), "refit power")
            require(fit.transit_time.tobytes() == block[:, 2].tobytes(), "refit center")
            require(fit.duration.tobytes() == block[:, 3].tobytes(), "refit duration")
        masks = audit.members(model, t, ties)
        require(masks == {k: band[k] for k in masks}, "eclipse masks")
        total += len(ties)
    return total


def axis(task):
    key, df, count, expected = task
    h = hashlib.sha256()
    for start in range(0, count, CHUNK):
        h.update(app.periods(key, df, np.arange(start, min(start + CHUNK, count))))
    require(h.hexdigest() == expected, "complete period axis")
    return count


def load(*, git=False):
    require(len(set(JOURNALS)) == len(protocol.STARS), "journal inventory")
    heads, found = [], []
    for shard, expected in enumerate(JOURNALS):
        raw = (protocol.HERE / f"full{shard}.jsonl").read_bytes()
        require(digest(raw) == expected, f"journal {shard}")
        head, records = decode(raw, shard)
        heads.append(head)
        found.extend(records[y] for y in protocol.YEARS)
    require(all(h["sources"] == heads[0]["sources"] for h in heads), "same program")
    for name in ("METHOD.md", "TIMING.md", "protocol.py", "worker.py", "audit.py"):
        path = f"docs/benchmarks/double_wd/{name}"
        require(protocol.sha(ROOT / path) == heads[0]["sources"][path], f"frozen {name}")
    if git:
        actual = {
            name: digest(subprocess.check_output(["git", "show", f"{REVISION}:{name}"], cwd=ROOT))
            for name in protocol.FILES
        }
        require(actual == heads[0]["sources"], "measured revision")
    return found


def main(args):
    found = load(git=args.git)
    counts = dict(processes=4 * len(found), trials=0, no_fit=0, maxima=0)
    for r in found:
        bands = r["science"]["bands"].values()
        counts["trials"] += sum(b["count"] for b in bands)
        counts["no_fit"] += sum(b["no_fit"] for b in bands)
        if args.refit:
            counts["maxima"] += refit(r["science"])
        else:
            science(r["science"])
    if args.grids:
        tasks = [
            (k, b["df"], b["count"], b["fields"]["period"])
            for r in found
            for k, b in r["science"]["bands"].items()
        ]
        with ProcessPoolExecutor(2) as pool:
            counts["axes"] = sum(pool.map(axis, tasks))
        require(counts["axes"] == counts["trials"], "all period axes")
    require(counts["trials"] == 428_826_110, "trial count")
    print(counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--git", action="store_true", help="compare the measured Git revision")
    parser.add_argument("--grids", action="store_true", help="hash every trial period again")
    parser.add_argument("--refit", action="store_true", help="refit every maximum with Astropy")
    main(parser.parse_args())
