"""Replay the registered ZTF comparisons and the original records they must match."""

import argparse
import json

from docs.benchmarks.bls_screen import study
from docs.benchmarks.development275.schedule import ROOT, require, sha
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.keller_sample import verify as original

REVISION = "c5ed4346bd43cd2fedd4f9b64246ef5a22886db8"
RUN = 50691909323
JOBS = (156420909376, 156420909098, 156420909498, 156420909362, 156420909405)
FILES = {
    "preview": dict(
        files=312, combined="bbadd518954772dd0b695a6f86ac1cb8b7a3f8087cac2c19d3967da1bd8b330c"
    ),
    "current": dict(
        files=377, combined="ea0959b0764864401f847072f3e455ceb1a46b03c59a6840e64a7b3f60e337db"
    ),
}
HASHES = (
    "5556d46deb9dd336d68ed4a550221d0290cfd46dfca20183270cf9e391e3d9d7",
    "e47c0260ce432ff7803921ef9a516b43903682f13623def851a0ac42df44ab25",
    "7ad163afa5b11d1eb3f022e1d0eec026df2c2722662cb3c82081023f28292f3e",
    "cffb53d89df2236b1eeb329cae7c3fb2a3e72dd8d5e3f99eebbc191b1d635e7d",
    "2a697772b7d9414cce1aad8ef681ef816379509a44c1e2d5a25287ed4f1b571a",
    "92dd180146d01018b0f6c1d4c86fe4e3f604f1a9e3b1abd6c83545a1465b4072",
    "1cac07cf44ee4a8f4c9a7e6c211b0ed23125959442d0cd554c79b2742fdd910f",
    "ce100c711e158cb6d2cce11cf7b3d7599d30e87bd271c2f017472e049d62395f",
    "258b42154de478ec78735f0676bb3fd7f63339cae331cf8d9772b120f87af4b5",
    "397bfbd6eb441694dc9f2186dd4b592d9520a29c9b8e4736b9ef2e585ac7d5f5",
    "7880951f4cd92484441dbf30951bbd3c0d2060608011a7cdba45acd0c5ab0aa9",
    "3fa3fb7a8396c2f2eaaaa1b27bd0e1cc51bde5bca5a8687fd8e1ba9267fa89fa",
    "599a9455a03232f63adab1a60a7374ffbe20c7c6def223bc69fb5c20ba1b9925",
    "4434878d545d29a22a4d09e7a64cda4cce54237c3d742558466e48306818552e",
    "6f0ac24039bf517f681b1563a96a7dbdff9e859ac81b81e1b9fbb336f9fc64a3",
    "0d3e02ecf9dae8c325431232639ff58297179caecdf6ce4acb35e51d3fd7b8ef",
    "015a2fa8d0182d3cc1864c9d404846920b1cb56041c625e5afe3b9fe3f2750f4",
    "e94566dee02ec7d2fbd5fdd553bfcd104ffff0f14260814033c2291fd73382b5",
    "4e676de92bbfe38c4f07276c7189538a7490eaf21eb5ad2ea4368bc295ac401e",
    "27eec42ac9e7bd6abdc2267d9c926f1e586388342eda18bf9adf76a6c49be7d6",
    "79914fc81d96d6040f57a70b2f4e61f2a6a80a22051ef4c5e9d70eaa2021ad25",
    "6989e45ab9c0e7af5fff5c717caf15b90a475880c07d55f011ab2139d096309b",
    "8e8d4397677035a63a83c256173ea96c8a390cf77836f0ae11a3a328acfba78a",
    "55f9a24b2549202ba29c4781c7150e7ee5d821cac93277e0233aac7d6204cf88",
    "4f90748bb32a09ee1fde122104f4b41842d34125c78023d58ff325eafa5ab4d8",
    "ffbcce7f1f3cfa8575566bdcccd3d5c1ead704da8197f70a869eae6236f3361b",
    "f1396935458b3063609d9aafba2e3d3a31926edbf8e034fc9bbe48ef10bacf02",
    "5941dd0ba60143806709d7e340b072354d138db1e60361879c32834b190b1cb7",
    "4feed3d85b90f6a5854e94533f9c0eefac41110d3e1dbbaad8cbbdecb3a699b5",
    "4daa6d5b760a67f9a4c0f7f8c88f2ff8352fcfe534a3e3ea1befd31e8fbbf477",
    "d8be16e4638d0af067ef759c517ad97f597f1d74a7063ed58ba41ae61551bfe0",
    "e1fb8154c1d158351bd7619215942a007b09e46dbadf55d197f220df55ad7117",
    "1af62509ddd817ac27a497b3d167d77cb84190b14df09ad8eec6001c1b419d4b",
)


def identity(doc):
    require(doc["run"] == str(RUN) and doc["attempt"] == "1", "hosted run")
    host = doc["host"]
    require(host["revision"] == REVISION, "release revision")
    require(
        host["schedule"] == sha(ROOT / "docs/benchmarks/development275/schedule.py"), "schedule"
    )
    require(host["model"] and host["python"] == "3.12.16", "host")
    require(doc["sources"] == FILES, "source list")
    for arm in study.CANDIDATES:
        require(doc["builds"][arm]["crate_version"] == "0.13.0", "crate")
    require(doc["builds"]["preview"] == doc["builds"]["current"], "compile settings")


def read(index, *, grids=False, expected=None):
    require(type(index) is int and 0 <= index < len(study.TARGETS), "star")
    raw = (study.HERE / f"screen{index:02d}.json").read_bytes()
    require(digest(raw) == (HASHES[index] if expected is None else expected), "raw measurement")
    doc = json.loads(raw)
    require(raw == canonical(doc) + b"\n", "encoding")
    identity(doc)
    study.verify(doc, index)
    if grids:
        original.read(index, full=True)
    return doc


def all_records(*, git=False, grids=False):
    require(len(set(HASHES)) == len(HASHES) == len(study.TARGETS), "coverage")
    if git:
        require(study.sources(REVISION) == FILES, "Git sources")
        original.verify_git()
    docs = [read(i, grids=grids) for i in range(len(HASHES))]
    same_runner = {}
    reference = docs[0]["stack"]
    for doc in docs:
        key = doc["shard"]
        machine = [doc[k] for k in ("host", "builds", "binaries", "features")]
        require(same_runner.setdefault(key, machine) == machine, "changed conditions")
        require(doc["stack"] == reference, "reference stack")
    require(len(same_runner) == len(JOBS) == study.SHARDS, "five runners")
    total = sum(b["sizes"][1] for d in docs for b in d["science"]["bands"].values())
    require(total == 428_950_215, "trial count")
    return docs


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--git", action="store_true", help="verify the measured source trees")
    cli.add_argument(
        "--grids", action="store_true", help="reconstruct complete grids and input state"
    )
    args = cli.parse_args()
    records = all_records(**vars(args))
    n = sum(len(d["visits"]) for d in records)
    print(f"Verified {len(records)} stars, {n} visits and {n * 2} band searches")
