"""Recover selections from the original release comparison without running a clock."""

import argparse
import json

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.development309.run import canonical
from docs.benchmarks.infrared_alerts import audit, search, study

ARCHIVE = "8060abd64995722ccbbd9e4ec41423fe1d3139864ef3f31e6bb901f6b975484b"
RAW = "8ab1a99578742c0f4cdb397d5f906eb36f7627860c5f385661959152a742dff7"
PATH = search.HERE / "evidence" / "stock.json.xz"


def read(*, refit=False, path=PATH):
    require(sha(path) == ARCHIVE, "alert archive")
    v = search.visits()
    r = audit.reconstruct(v, path.read_bytes(), RAW, refit=refit)
    return v, r


def compare(*, refit=True):
    """Optionally refit every series in Astropy, then verify the native dispatch too."""
    v, r = read(refit=refit)
    expected = audit.fingerprint(r)
    before = study.calendar.identity(v)
    import rastropy
    from rastropy.stats import bayesian_blocks

    with rastropy.capture_dispatch(details=True) as d:
        rust = search.evaluate(v, bayesian_blocks)
    require(d == {("stats.bayesian_blocks", "rust", "measures"): 57154}, "dispatch")
    require(before == study.calendar.identity(v), "unchanged observations")
    audit.verify(v, rust)
    require(audit.fingerprint(rust) == expected, "full decisions")
    require(audit.archive(rust)[1] == RAW, "results and calendar counts")
    return {"result": expected, "dispatch": list(d.items()), "astropy_refit": refit}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--both", action="store_true", help="also refit with the Rust solver")
    parser.add_argument("--refit", action="store_true", help="refit with Astropy")
    opt = parser.parse_args()
    result = compare(refit=opt.refit) if opt.both else audit.fingerprint(read(refit=opt.refit)[1])
    print(json.dumps(json.loads(canonical(result)), indent=2))
