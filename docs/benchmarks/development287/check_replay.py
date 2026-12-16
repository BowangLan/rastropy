"""Exercise the local reporting path with the original on-disk record format."""

import io
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

from analysis import read, report, summarize
from run import BLOCKS, HERE, canonical
from summarize import load

from docs.benchmarks.development275.schedule import require, sha


def local():
    folder = HERE / "local"
    for tier, digest in (
        ("guide", "780e2779cb30204080b16eb812ff6874e304d57519c418085228c3ba6dfc7fdb"),
        ("medium", "8556c78f33e55672d688c38067d6477dfb858d322bde9dce4cebbe82376fe7bf"),
    ):
        require(sha(folder / f"{tier}.json") == digest, tier)
    docs = load(folder)
    rows = summarize(docs)
    require(len(rows) == 4 and all(not row["stable"] for row in rows), "local controls")
    output = io.StringIO()
    with redirect_stdout(output):
        report(local=docs)
    require(output.getvalue() == (folder / "REPORT.md").read_text(), "local report")


def check(folder):
    def write(doc):
        (folder / f"{doc['tier']}.json").write_bytes(canonical(doc) + b"\n")

    def rejected(reason):
        try:
            load(folder)
        except ValueError as exc:
            require(reason in str(exc), str(exc))
        else:
            raise AssertionError(reason)

    rejected("expected raw records")
    for prefix, name in (("initial-", "INITIAL"), ("", "REPORT")):
        for tier in BLOCKS:
            write(read(tier, prefix))
        output = io.StringIO()
        with redirect_stdout(output):
            report(local=load(folder))
        archive = (HERE / f"{name}.md").read_text()
        for text in (archive, output.getvalue()):
            require(text.count("× [") == 30, "expected three ratios for each case")
        expected = [line for line in archive.splitlines() if "× [" in line]
        actual = [line for line in output.getvalue().splitlines() if "× [" in line]
        require(actual == expected, "round trip")

    write(read("guide", "initial-"))
    rejected("mixed revisions")
    for tier in ("medium", "large", "super"):
        (folder / f"{tier}.json").unlink()
    require(list(load(folder)) == ["guide"], "single case")
    doc = read("guide")
    doc["samples"].pop()
    write(doc)
    rejected("order")
    doc = read("guide")
    doc["gate"]["reduction"]["arrays"]["04.img"] = "0" * 64
    write(doc)
    rejected("unknown stock CPU profile")
    doc = read("guide")
    doc["sources"]["src/rastropy/_ccd_median.py"] = "0" * 64
    write(doc)
    rejected("sources")
    doc = read("guide")
    doc["warmup"]["control"]["reduction"][0]["output"] = "0" * 64
    write(doc)
    rejected("observed output")


if __name__ == "__main__":
    local()
    with tempfile.TemporaryDirectory() as root:
        check(Path(root))
    print("Verified three raw reports, single-tier replay and six invalid inputs")
