"""Offline audit of catalog order, exclusions and disjoint measurement windows."""

import argparse
import json
import lzma
from collections import Counter
from pathlib import Path

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_selection import sample, signals
from docs.benchmarks.eclipse_selection.sample import HERE, K, sha

FROZEN = {
    "selection": "e5a2fd37cb6baf5f33ce82f202daf9de33a023db662b61f4651ec0974bc2d428",
    "epochs": "ea94c7d669f0ba52f585a377504366cb73224e820aaa052382ee771307acb9aa",
    "later": "01424ee9be40532a394e4b2bc1025b54e2802b1d7a61a98c95134d5c9d423438",
}


def inspect(folder, cache=None):
    manifest = (folder / "selection.json").read_bytes()
    report = json.loads(manifest)
    require(sha(manifest) == FROZEN["selection"], "catalog selection")
    require(report["catalog_sha256"] == sample.FINGERPRINT, "catalog")
    require(report["pool"] == 317155, "declination cut")
    draws = report["draws"]
    ranks = [d["priority"] for d in draws]
    require(ranks == sorted(set(ranks)), "catalog order")
    require(draws[-1]["index"] == K - 1, "terminal position")
    for j, d in enumerate(draws):
        gaia = d["gaia"]
        require(d["rank"] == j and float(gaia["DE_ICRS"]) > -30, "discovery ordering")
        require(sample.priority(gaia["Source"]) == ranks[j], "permutation")
        if sample.near_known(gaia):
            require(d["status"] == "known position" and "index" not in d, "known exclusion")
            continue
        require(d["query"] == sample.query(gaia), "cone search")
        require((d["status"] == "included") == ("index" in d), "admission order")
        require((d["eligible"] < 100) == (d["status"] == "too few"), "epoch threshold")
        require(0 <= d["eligible"] <= d["returned"], "returned photometry")
    names = signals.sources(folder)
    for stem in ("epochs", "later"):
        file = folder / (stem + ".csv.xz")
        decoded = lzma.decompress(file.read_bytes())
        require(sha(decoded) == FROZEN[stem] == report[stem + "_sha256"], "frozen archive extract")
    early, late = (signals.load(folder / f"{k}.csv.xz") for k in ("epochs", "later"))
    require(tuple(early) == names and late.keys() <= early.keys(), "source list")
    by_source = {r["gaia"]["Source"]: r for r in draws}
    eligibility = Counter()
    groups = Counter()
    for i, name in enumerate(names):
        before, after = early[name], late.get(name, [])
        require(len(before) == by_source[name]["eligible"], "sample size")
        require(sample.status(before) == "included", "discovery metadata")
        require(all(map(sample.in_window, before)), "discovery date and filter")
        require(all(map(sample.later, after)), "validation date and filter")
        require(
            not {r["expid"] for r in before}.intersection(r["expid"] for r in after),
            "shared exposure",
        )
        require(
            not after or float(before[-1]["hjd"]) < float(after[0]["hjd"]), "chronological split"
        )
        eligibility[sample.status(after, minimum=10)] += 1
        signal = signals.assign(i, before)
        groups[signal.band, signal.seconds] += 1
    require(groups == dict.fromkeys(signals.GROUPS, K // 4), "injection groups")
    if cache is not None:
        reproduce(cache, report)
    used = [len(r) for r in early.values()]
    return dict(
        positions=len(draws),
        status=dict(Counter(d["status"] for d in draws)),
        discovery=sum(used),
        discovery_range=[min(used), max(used)],
        later=sum(map(len, late.values())),
        follow_up=dict(eligibility),
        flagged=sum(int(r["catflags"]) != 0 for rows in early.values() for r in rows),
    )


def reproduce(cache, report):
    """Rebuild from the original VizieR response and per-position CSVs. No network."""
    require((cache / "catalog.tsv").is_file(), "missing catalog")
    value, pool = sample.candidates(cache)
    require(value == sample.FINGERPRINT, "parent sources")
    for d, row in zip(report["draws"], pool[: len(report["draws"])], strict=True):
        require(d["gaia"] == row, "skipped priority")
        if not sample.near_known(row):
            require((cache / "inputs" / (row["Source"] + ".csv")).is_file(), "missing IRSA result")
    meta, records = sample.select(cache)
    for key, value in meta.items():
        require(value == report[key], key)
    require(sha(sample.table(records)) == report["epochs_sha256"], "discovery replay")
    later = [(row, sample.ordered(sample.fetch(cache, row)[1], sample.later)) for row, _ in records]
    require(sha(sample.table(later)) == report["later_sha256"], "later replay")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--folder", type=Path, default=HERE)
    parser.add_argument("--cache", type=Path)
    opts = parser.parse_args()
    print(json.dumps(inspect(opts.folder, opts.cache), indent=2))
