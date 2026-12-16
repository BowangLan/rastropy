"""Diagnose an absolute checkout path in Lightkurve metadata without editing the replay."""

import argparse
import hashlib
import json
from pathlib import Path

from docs.benchmarks.development272.report import CELLS, K, read, signature
from docs.benchmarks.development275.schedule import ROOT, require, sha


def compare(folder, source, target):
    prefix = Path("docs/benchmarks/development209/raw")
    products = {
        str(source / prefix / name): str(target / prefix / name)
        for name in read(K / "data.json")
        if name.endswith(".fits")
    }
    require(len(products) == 17 and source != target, "need two roots and 17 distinct products")
    result = hashlib.sha256()
    metadata = dict(type="builtins.str", value="FILENAME")
    counts = {}
    seen = set()

    def visit(obj):
        if isinstance(obj, list):
            return sum(map(visit, obj))
        if not isinstance(obj, dict):
            return 0
        if obj.get("key") == metadata:
            item = obj["value"]
            value = item["value"]
            require(item["type"] == "builtins.str" and value in products, "unknown FILENAME")
            seen.add(value)
            item["value"] = products[value]
            return 1
        return sum(map(visit, obj.values()))

    for cell in CELLS:
        stem = folder / f"cell-{cell:02}"
        record = read(stem.with_suffix(".json"))
        record.pop("clocks")
        counts[stem.name] = visit(record["snapshot"])
        result.update(json.dumps(record, sort_keys=True, separators=(",", ":")).encode())
        for suffix in ("-started.json", "-display.json", ".stdout", ".stderr"):
            result.update(sha(stem.with_name(stem.name + suffix)).encode())
    require(seen == set(products), "incomplete product set")
    return dict(
        original=signature(folder),
        translated=result.hexdigest(),
        occurrences=counts,
        products=len(seen),
        target=str(target),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observations", type=Path)
    parser.add_argument("--source", type=Path, default=ROOT)
    parser.add_argument("--target", type=Path, default=Path("/home/runner/work/rastropy/rastropy"))
    args = parser.parse_args()
    print(json.dumps(compare(args.observations, args.source, args.target), indent=2))
