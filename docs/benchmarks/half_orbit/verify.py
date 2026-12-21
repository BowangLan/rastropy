"""Check all requested stars and scenarios before using labels to compare recovery."""

import argparse
import json
from collections import Counter
from pathlib import Path

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.eclipse_grid.study import canonical
from docs.benchmarks.half_orbit import certificate, journal
from docs.benchmarks.half_orbit import study as s

RUNS = {"known": journal.KNOWN}


def check_item(item, ref, fields, *, grids=False, refit=False):
    i, case, setting = item.key
    group = "known" if case == "known" else "field"
    weighted, objective = s.SETTINGS[setting]
    series, meta = s.inputs(i, case, False, fields)
    require(canonical(meta) == canonical(ref["inputs"]), "reconstructed initial selection")
    require(item.result["input"] == s.signature(meta), "ordered input and weights")
    require(item.result["original"] == s.signature(ref), "full original answer")
    eligible = meta["info"]["eligible"]
    require(
        set(item.bands) == set(ref["bands"]) == (set(s.BANDS) if eligible else set()),
        "fitted bands",
    )
    require(not weighted or group == "known", "field weights")
    stat = Counter(cases=1, eligible=int(eligible))
    for name, report in item.bands.items():
        old = ref["bands"][name]
        require(old["objective"] == objective, "score")
        policy = s.policy(group, name, ref)
        stat.update(
            certificate.band(series, name, old, report, weighted, policy, grids=grids, refit=refit)
        )
    return stat


def reconcile(group, chosen, refs, *, grids=False, refit=False):
    fields = s.signals.load() if group == "field" else None
    stats = {}
    for k, item in chosen.items():
        require(k == item.key and k in refs, "case identity")
        stat = check_item(item, refs[k], fields, grids=grids, refit=refit)
        stats.setdefault(item.setting, Counter()).update(stat)
    return stats


def allocation(run, folder, shard, *, git=False, grids=False, refit=False):
    origin = json.loads((folder / "origin.json").read_bytes())
    raw = (folder / f"{run.group}{shard}.jsonl").read_bytes()
    journal.check_origin(run, shard, origin, raw)
    head, cases = journal.decode(raw, run, shard, git=git)
    print(head["group"], shard, head["host"]["model"], len(cases), flush=True)
    chosen = {item.key: item for item in cases}
    require(len(chosen) == len(cases), "distinct work")
    return reconcile(run.group, chosen, s.references(run.group), grids=grids, refit=refit)


def read(group="known", *, git=False, grids=False, refit=False):
    chosen, heads = journal.read(RUNS[group], git=git)
    refs = s.references(group)
    require(chosen.keys() == refs.keys(), "complete comparison")
    stats = reconcile(group, chosen, refs, grids=grids, refit=refit)
    for result in stats.values():
        require(result["periods"] == s.TRIALS[group], "period count")
        require(result["refit"] == result["subset_periods"], "all competitors")
        if group == "known":
            require(
                result["complete"] == 66 and result["cases"] == result["eligible"] == 33,
                "33 known systems",
            )
            require(
                result["reused"] + result["full_periods"] == s.TRIALS[group],
                "complete fit including unchanged widths",
            )
        else:
            require(result["cases"] == 384 and result["eligible"] == 383, "retained denominator")
            require(result["unchanged"] + result["subset"] == 766, "all eligible field bands")
    return chosen, refs, stats, heads


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=RUNS)
    parser.add_argument("--folder", type=Path)
    parser.add_argument("--shard", type=int)
    for field in ("git", "grids", "refit"):
        parser.add_argument("--" + field, action="store_true")
    args = parser.parse_args()
    flags = dict(git=args.git, grids=args.grids, refit=args.refit)
    if args.folder is None:
        require(args.shard is None, "--shard requires --folder")
        counts = read(args.group, **flags)[2]
    else:
        counts = allocation(RUNS[args.group], args.folder, args.shard, **flags)
    print(json.dumps(counts, sort_keys=True, indent=2))
