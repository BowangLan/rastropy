"""Check both frequency representations at all recorded maxima on the same observations."""

import argparse
import json

from docs.benchmarks.bls_precision import study
from docs.benchmarks.bls_precision.study import CASES, FILES, FOLDS, HERE, original
from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.record_checks import git_sources

REVISION = "fb8df0e4ac831261564821dc6c86dd63435e49f4"
RUN = 50680854701
SOURCE = dict(
    files=372, combined="bd783bd7f9c560c93d232b5bb894f2199189e14190438673170ac17fad3a6d41"
)
HASHES = (
    "977d85d704167c4e5ae46cbcb820cce70d341a3cf1ab10cc757ead94a8d0c0e9",
    "4e59c0dd30b3cdc5b153460e75e11801e225c5062b89ac07c6c3c2cf568c84a8",
    "41609b021b0b73955c9c0e65c7a2ddfba9c1bf68a11c7658089ddd50a86c7d24",
    "30ed56751b03d81a993a8cb74fb8b220567455f3a636dad2361a42ec807b9063",
    "81eac2a476571dc14d12fe0b8cbf355c5a546984ec93de2b43ce7f76677d8fbd",
    "5e809e264c59ef099394bead919171adbfb073fecf000f510cb88827892e6198",
    "92cb442e45a71d12977faff7aa4573a7b292210056cfe3679d7c80ce5567258c",
    "eb61a2567a8744e6db18092d52afe900661fd876163c8096467c32252b038fea",
    "b810ee866a520dd2ae844cdba7406c54d2e49fcaf2373b35950a3bd6c2a4f35a",
    "7d0aa60f8aceec7e074868da0ff91b9373726b9850e82b4ba446a871375129bc",
    "8718c40043eb6e3554ec98b0bcb8d1850ed388257cd5b69dcd60b043094cbed2",
    "0cf6fd97af6544c58e69eb5baeb5a36d6bc647cb08183b664fc3aa9051818865",
    "d0ae35646d4c138a8f8333411723d1d9ec3da84871640a30e513b3f5e0a275a4",
    "8292d534cd845409a39278ed21b8f9af412e43ae3b0b15de574a822015fda534",
    "d06a90816dfe4bdd24e1b984a6a6cd755b2d387c6edbcfbb16ce6b09abc8ead1",
    "70c12cf9529874ee9bb346e83cf61401e985e63feb939be5e228e2e0af20911e",
    "a012a5c7abd751b95080154238c75c3591aef50538d8a68afed930509ed46a52",
    "392cc340f9f9bf36fcc0cc9ea7c61c3c0bef06389267f1cecec784298e9992ed",
    "5b3496c749cea613d1d86e0c98dba150ee19d98407d72bb5285e6901760518ca",
    "0d29161d5ea8bf4decbc513aebe768e76e4a27395def37f3c73d93ad9e657e44",
    "828c9cf848afecbbe91fecfc4976ec4e944f7077646ad57658c9cb3e67c45a6d",
    "29da3011ee652177b8528fa1d44adf7e57382fbb4724dfd7a58869c9ab9ee3a3",
    "beb329aca309f9bb5f7a0ff2d1af5fff304d5acc165ab727a1fac3317462e4fd",
    "dc09414d10524c01f9877f45e90f4a7a91854bd687e77fc4bc1432bddd27f182",
    "062e7c041b480b9666ee8346ae30eabb50fd0a246d76726bfa7805b86dc355f2",
    "93307f7dad7353e2ce241e3deed25f5bac7e39a425cb4b3e1a2971958bafd11d",
    "22c382c4a28daca50779b877007998d66cafcb418b7c02ab20db0d51bc5f6c21",
    "fcc915c08812077d1940ef58838023c1290a8122d0ba0eca23522422d146afcc",
    "762cf2893059afb4621cae11739bc5cff01aecff7a8333eff1b8a13d20bda503",
    "9d08ef039f4776477c9abf4cfee255041e8124bcbe2ad1c7aa6f78c828beb12e",
    "bc1066601c87d5099be1074ac8d77b0b66c6c954272e7a78269d43ed8d4df60d",
    "90cd5103f8a78df956ede8411ee151ea00b33fc1a584508b0f1d7986a70f5af6",
    "b6fcc86c32a5772bee131c1ec197d4bd0edf5291c328ab642f8fbb67bdc15867",
)


def audit_git():
    """Verify the runner and package inputs from the original two trees."""
    package = (HERE / "sources.txt").read_text().splitlines()
    hashes = git_sources(REVISION, FILES, package)
    require(dict(files=len(hashes), combined=digest(canonical(hashes))) == SOURCE, "measured tree")
    for p in FILES:
        if p.startswith(("docs/", "examples/", "benchmarks/")):
            require(sha(ROOT / p) == hashes[p], p)


def read(index, *, full=False):
    require(type(index) is int and index in CASES, "index")
    raw = (HERE / f"cast{index:02d}.json").read_bytes()
    require(digest(raw) == HASHES[index], "record hash")
    doc = json.loads(raw)
    require(raw == canonical(doc) + b"\n", "record encoding")
    require(doc["run"] == str(RUN) and doc["attempt"] == "1", "hosted attempt")
    require(doc["sources"] == SOURCE and doc["host"]["revision"] == REVISION, "sources")
    require(len(doc["visits"]) == 2, "visits")
    require(doc["science"]["smoke"] is False, "full grid")
    study.verify(doc, index, full=full)
    return doc


def pairs(*, git=False, full=False):
    require(len(HASHES) == len(CASES) == len(set(HASHES)), "source coverage")
    if git:
        audit_git()
    initial = original.all_records(git=git, full=full)
    matched, runners = [], {}
    for i, first in enumerate(initial):
        second = read(i, full=full)
        signature = [second[k] for k in ("host", "binaries", "stack", "build")]
        require(runners.setdefault(i % FOLDS, signature) == signature, "within-job build drift")
        require(first["stack"] == second["stack"], "reference stack")
        require(first["science"]["name"] == second["science"]["name"], "source")
        matched.append((first["science"], second["science"]))
    require(len(runners) == FOLDS, "runner coverage")
    require(
        sum(b["sizes"][1] for _, d in matched for b in d["bands"].values()) == 428_950_215,
        "period coverage",
    )
    return matched


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--git", action="store_true", help="audit the inputs of both measured commits")
    cli.add_argument("--grids", action="store_true", help="rebuild all input and rounded grids")
    args = cli.parse_args()
    compared = pairs(git=args.git, full=args.grids)
    print(f"{len(compared)} matched sources, two grids each, both frequency representations")
