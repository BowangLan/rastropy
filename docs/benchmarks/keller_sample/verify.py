"""Recheck all matched processes, periodograms, masks and table labels offline."""

import argparse
import json
import re

from docs.benchmarks.development275.schedule import ENV, ROOT, require, sha
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.keller_sample.archive import HERE
from docs.benchmarks.keller_sample.study import FILES, SHARDS, TARGETS, verify
from docs.benchmarks.period_checks import check_window
from docs.benchmarks.record_checks import git_sources
from examples.keller_population import read as photometry

REVISION = "61d7e068c9e2af87f06fa2e6cba9cbe0d26eadfd"
RUN = 50661074506
JOBS = (156323751822, 156323751562, 156323751747, 156323751793, 156323751814)
PROJECT = "https://github.com/BowangLan/rastropy"
HASHES = (
    "6ae6582d27f6bff402f33f146f3577da5694c2e5a9df1d238b41835185551876",
    "0467b00acbdaf8ba36710b346757c4787d0fc683b841bf8f2f760960dd795a11",
    "60b1316b7b6e20b8c2c045e56ed58502d5f0527515a8cb0246be39b371303b18",
    "7cbb244001ef23ad2349e0be24f7299e095ff85b4f436b6e8301194d1000f637",
    "d55c322f0032df1e20b935ebe0eb07d9626a679db8357487b724ae9975d7bc96",
    "e2cc4e2b7c4f8ccbd975a10d8ad22189a470bc3d6359fa1e24e346c7d02726c7",
    "34b87f8b27d94ee77ec52a5ad656f3c40925faf27cadf930f415ca7f662b1c2f",
    "a21d584b0ffedccf152bab240ab4858c6f37af93c24f5b816154767db512212f",
    "e8a9cea41dcad04de5678c93e50806398c4322da08cc2e80371a022b8c33d729",
    "30aee05a97fc13ca67ffa1dc8936e8481895e693cbdbf506fac0400d0b0b4037",
    "7ffd440dc6e9b3f00cf820e8fc401e2f6f525d7e2b3c883c26c7b4348d81d9fb",
    "efd0e26d53b4d74a19931b109e9b5d5991d0c9a9e5d90203725402cf57c0e161",
    "f0ad19f8c106e8a0ad19f6441ff60aa7506fb2dd1ff2097cbbc139a008d71cd7",
    "712a3873314db5635bcee26f0eb4985957f1371541bec26f87c385348796b7aa",
    "e12bf1560ef3b06e019e3649215706c7a66d242f1fcfa6fa4ab06379e3d2c7da",
    "021540070f9c3e2292597147d833c4bfa8bb1f5b9f70aea2aa428a50e77e34cf",
    "dc6e9d12bec29dcebf6ef5ddf2f50b33f8bd4d215400f85eea74f9bc309bdac4",
    "7c089b8de4f62016f71f6f77e1f2468bbaa39184395b40352565461fe345699d",
    "741dfe6fc0575ee79e067875bbbfbafedbfc44588da0fbc9e0864068ecc46a19",
    "800c1df341360166061cab1daea633e27758001ecfd31dcd4dc361ca85999831",
    "ab006580d535f1cc6cf3399395755d366badf320112cf5ae23bb1996b52288bc",
    "c243608b787ee85f96cd38e75d2378f83bc9a25b05f3b4abe1ae7ff097d6dc80",
    "0b0a1e03a4faffeeed2252e67b580a7a77c44d088fa470b5686bb138348fbf4b",
    "785ffbc26b68af5d5229ed05006d31d4927b8d8bdeeb2d60266a3d5d38f14199",
    "c788875defb9227d2e9158f5751657b1a990823237a48bbb3a6dd97966bd51e9",
    "fa0329badb5211b187b77e400da5981069b393a736700437d324ea8a9b69a511",
    "0ff075f90a15b46da23dab2d00ae626bfe3d0666873fa372cacf26779c0e84c3",
    "f00818a916b9129ce02eb5cbd9fb43822b0a5c9edc60c3b3097d12847e17d4f1",
    "8489bbd19e38eb36c20a96a1c394b8790164e0584b6d26df6650a718cd99119a",
    "8abf6d3d79c9483193f22675a53b1e8fcc648e49d8fa039f36a625ac415db4ba",
    "dec150acbd37aa58c9c8d71819e860acb2e71eccfa93b588f5fc0e845fa30ed7",
    "b5fddd8e532b6ece129ed958b081688e61d84c41c128c4418504fc1c42387a25",
    "a106d988651ea2989dcde648f1ed93c8992566ff1493708e3a388e023e0282af",
)


def verify_git():
    names = (HERE / "sources.txt").read_text().splitlines()
    files = git_sources(REVISION, FILES, names)
    for name in FILES:
        if name.startswith(("docs/", "examples/", "benchmarks/")):
            require(sha(ROOT / name) == files[name], name)
    return {"files": len(files), "combined": digest(canonical(files))}


def check_result(doc, index, *, full=False):
    verify(doc, index)
    require(doc["run"] == str(RUN) and doc["attempt"] == "1", "run and attempt")
    require(doc["sources"]["files"] == 327, "source file count")
    host = doc["host"]
    require(host["revision"] == REVISION and host["environment"] == ENV, "runtime")
    require(len(host["cpus"]) == 1 and host["python"] == "3.12.16", "one CPU")
    require(host["platform"].startswith("Linux-") and "x86_64" in host["platform"], "platform")
    require(host["schedule"] == sha(ROOT / "docs/benchmarks/development275/schedule.py"), "plan")
    require(set(doc["binaries"]) == {"wheel", "native"}, "release artifacts")
    expected = {
        "astropy.timeseries.periodograms.bls." + k for k in ("_impl", "core", "methods")
    } | {"numpy._core._multiarray_umath"}
    modules = doc["stack"]["modules"]
    require(set(modules) == expected, "reference modules")
    for key in (*doc["binaries"].values(), *modules.values(), doc["sources"]["combined"]):
        require(re.fullmatch(r"[a-f0-9]{64}", key), "digest")
    t, flux, _ = photometry(HERE / "epochs.csv", TARGETS[index])
    for band, result in doc["science"]["bands"].items():
        require(result["true"] is None, "no injected signal")
        check_window(band, t, flux, result, full)


def read(index, *, full=False):
    require(type(index) is int and 0 <= index < len(TARGETS), "target index")
    raw = (HERE / f"target{index:02d}.json").read_bytes()
    require(digest(raw) == HASHES[index], "hosted record")
    doc = json.loads(raw)
    require(raw == canonical(doc) + b"\n", "record encoding")
    check_result(doc, index, full=full)
    return doc


def all_records(*, full=False, git=False):
    require(len(HASHES) == len(TARGETS) and len(set(HASHES)) == len(HASHES), "completeness")
    docs = [read(i, full=full) for i in range(len(TARGETS))]
    sources = verify_git() if git else docs[0]["sources"]
    uniform = {}
    for d in docs:
        require(d["sources"] == sources, "source revision")
        signature = [d[k] for k in ("host", "binaries", "stack", "build")]
        require(uniform.setdefault(d["shard"], signature) == signature, "runner or build drift")
    require(set(uniform) == set(range(SHARDS)), "runners")
    total = sum(b["sizes"][1] for d in docs for b in d["science"]["bands"].values())
    require(total == 428950215, "trial count")
    return docs


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--git", action="store_true", help="audit Git inputs at the measured revision")
    p.add_argument("--grids", action="store_true", help="regenerate all grids and model state")
    args = p.parse_args()
    records = all_records(git=args.git, full=args.grids)
    print(f"Verified {len(records)} systems and {sum(len(r['visits']) for r in records)} visits")
