"""Check the public wheel replay against stock results in independent experiments."""

import argparse
import json
from pathlib import Path

from docs.benchmarks.development275.schedule import require, sha
from docs.benchmarks.eclipse_budget import verify as budget
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.eclipse_selection import signals
from docs.benchmarks.eclipse_selection.completion import bridge
from docs.benchmarks.keller_sample import study
from docs.benchmarks.keller_sample.verify import read as earlier
from docs.benchmarks.release_replay import public

HERE = Path(__file__).resolve().parent
SCRIPT = "28cf432eb8f8410a6b6ae87e15078d5ff71ea372dc648f63417a82957b5f938a"
WHEEL = "27780a853804d9e98f5abf89cb1096b1d478f8974a103f248be68c7a69535d2c"
NATIVE = "f2a0bc58d4d4f357a201a4d10ce4f343a9c16e614db60629c1a737f177a5c5c0"
JOURNAL = HERE / "survey.jsonl"
RECORDED = "177a4dc78b1b5775380e3d77ed85ce4c648c3d634d64a8b6f6bf663ebab1e654"


def load(path):
    raw = path.read_bytes()
    if path.resolve() == JOURNAL.resolve():
        require(digest(raw) == RECORDED, "journal hash")
    header, *rows = map(json.loads, raw.splitlines())
    require(raw == b"".join(canonical(row) + b"\n" for row in (header, *rows)), "record encoding")
    return header, rows


def check_header(meta):
    require(meta["script"] == SCRIPT == sha(HERE / "run.py"), "replay script")
    entries = json.loads((public.INDEX / "builds.json").read_bytes())["wheels"]
    (wheel,) = [x for x in entries if x["host"] == "ubuntu-24.04" and x["python"] == "3.12"]
    require(meta["wheel"] == wheel["name"] and meta["sha256"] == wheel["sha"] == WHEEL, "wheel")
    require(meta["platform"].startswith("Linux-") and "x86_64" in meta["platform"], "host")
    require(meta["native"] == NATIVE, "native library")
    build = dict(meta["build"])
    require(build.pop("jackknife_variance_lanes") in (4, 8), "SIMD lanes")
    require(digest(canonical(build)) == budget.earlier.BUILD, "build")
    stack = dict(
        versions=[meta[k] for k in ("python", "astropy", "numpy")], modules=meta["modules"]
    )
    require(digest(canonical(stack)) == budget.earlier.STACK, "reference installation")
    require(
        meta["inputs"] == {"keller": sha(study.HERE / "epochs.csv"), "gaia": sha(signals.EPOCHS)},
        "photometry",
    )


def binaries():
    for i, name in enumerate(study.TARGETS):
        doc = earlier(i)
        require(digest(canonical(doc["stack"])) == budget.earlier.STACK, "known binary stack")
        record = doc["science"]
        yield dict(
            name=name,
            sample="keller",
            periods=sum(b["sizes"][1] for b in record["bands"].values()),
            routes={key: bridge.NATIVE for key in ("short", "long")},
            science=digest(canonical(record)),
        )


def candidates(docs):
    records = {}
    for doc in docs:
        require(digest(canonical(doc["stack"])) == budget.earlier.STACK, "Gaia stack")
        search = doc["outcomes"]["all"]
        for row in search["rows"]:
            name = row["Source"]
            require(name not in records, "duplicate Gaia source")
            bands = search["bands"][name]
            require(set(bands) == {"short", "long"}, "incomplete search")
            records[name] = dict(
                name=name,
                sample="gaia",
                periods=row["periods"],
                routes={k: bridge.route(b) for k, b in bands.items()},
                science=digest(canonical(bands)),
                row=digest(canonical(row)),
            )
    return records


def compare(rows, reference):
    require(len(rows) == len(reference) == 97, "all sources")
    counts = {"keller": 0, "gaia": 0}
    fallback = []
    for actual, expected in zip(rows, reference, strict=True):
        name = expected["name"]
        require(canonical(actual) == canonical(expected), f"mismatched replay for {name}")
        counts[expected["sample"]] += actual["periods"]
        fallback.extend(
            (name, k) for k, route in actual["routes"].items() if route == bridge.DELEGATED
        )
    require(counts == {"keller": 428_950_215, "gaia": 790_775_640}, "trial counts")
    require(fallback == [(signals.sources()[19], "short")], "dispatch")
    return dict(
        stars=len(rows), periods=sum(counts.values()), native=194 - len(fallback), fallback=fallback
    )


def verify(path=JOURNAL):
    header, rows = load(path)
    check_header(header)
    gaia = candidates(budget.all_records())
    require(set(gaia) == set(signals.sources()), "Gaia catalog")
    return compare(rows, [*binaries(), *(gaia[name] for name in signals.sources())])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("path", nargs="?", type=Path, default=JOURNAL)
    print(verify(cli.parse_args().path))
