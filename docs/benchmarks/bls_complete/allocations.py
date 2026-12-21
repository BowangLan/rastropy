"""Keep the original study intact and check a separate six-target allocation ledger."""

import json
import subprocess

from docs.benchmarks.bls_complete import reference, study, verify
from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.eclipse_grid.study import digest

SUPPLEMENT = ((50814477333, 156820769948, "b51ca59aad70415057f5d0091e043353e0062210"),)
WORKFLOW = ".github/workflows/bls-six-systems.yml"
PLAN = "docs/benchmarks/bls_complete/SIX.md"
PROTOCOL = {
    WORKFLOW: "ed43ba6b675889d04d8a1405287d0fcee888611afe46e48039567b29a933f5f5",
    PLAN: "43e62b0c84c71e7606af7a7b3aa0040fccb16f5c2418fbc12682ae296e7d754e",
}
LEDGER = "f40734f028dffe9d9bcd5035f0a2f55aeaeae4e6d95075c543ebd0c8cc4ed7ef"


def inventory(*, git=False):
    path = study.HERE / "six.json"
    require(sha(path) == LEDGER, "six-system registry")
    rows = json.loads(path.read_bytes())
    require(0 < len(rows) == len(SUPPLEMENT) <= 3, "at most three supplemental requests")
    for row, expected in zip(rows, SUPPLEMENT, strict=True):
        verify.check_archive(row)
        require(row["name"] == "six-systems", "supplemental archive")
        require((row["run"], row["job"], row["revision"]) == expected, "supplemental identity")
        if git:
            for name, expected_sha in PROTOCOL.items():
                raw = subprocess.check_output(
                    ["git", "show", row["revision"] + ":" + name], cwd=ROOT
                )
                require(digest(raw) == expected_sha, "unchanged allocation protocol")
    all_rows = rows + verify.inventory()
    for field in ("job", "archive", "artifact"):
        require(len({r[field] for r in all_rows}) == len(all_rows), "distinct " + field)
    require(len({r["run"] for r in all_rows}) == 1 + len(rows), "distinct manual runs")
    return rows


def groups(initial, extra):
    """Never substitute a later measurement if any work ran on a prior allocation."""
    require([m["shard"] for m in initial] == list(range(study.SHARDS)), "five initial jobs")
    require([m["shard"] for m in extra] == [4] * len(extra) and len(extra) <= 3, "six-system jobs")
    for m in [*initial, *extra]:
        if m["hardware"]["eligible"]:
            expected = study.schedule(m["shard"], False)
            actual = [[v["index"], v["setting"], v["arm"]] for v in m["visits"]]
            require(actual == expected, "complete job")
        else:
            require("visits" not in m and "head" not in m, "no measurement without instructions")
    require(
        not any(m["hardware"]["eligible"] for m in (initial[4:5] + extra)[:-1]),
        "cannot repeat an eligible job",
    )
    primary = [h for h in initial if h["hardware"]["eligible"]]
    more = [h for h in extra if h["hardware"]["eligible"]]
    both = primary + more
    require(len({v["shard"] for v in both}) == len(both), "no overlapping jobs")
    result = {}
    if primary:
        result["initial"] = primary
    if more:
        result["six"] = more
    if more and len(both) == study.SHARDS:
        require(sum(len(m["visits"]) for m in both) == 528, "combined coverage")
        require(sum(m["dense"] for m in both) == 4 * reference.DENSE, "eligible periods")
        result["combined"] = both
    return result


def read(*, git=False, grids=False, refit=False):
    if git:
        require(study.sources(verify.REVISION) == verify.SOURCES, "source revision")
    rows = inventory(git=git)
    answers, counts = reference.recover(git=git, grids=grids, refit=refit)
    original = verify.original(answers)
    supplement = [verify.allocation(f"six{i}", 4, r, answers) for i, r in enumerate(rows, 1)]
    return original, supplement, groups(original, supplement), counts
