"""Compare per-test identities and outcomes from the four upstream runs."""

import argparse
import hashlib
import json
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path


def outcomes(path, package):
    rows = []
    for test in ET.parse(path).iter("testcase"):
        module = test.attrib["classname"]
        # Remove runner-specific path components from the class name.
        module = module[module.index(package + ".") :]
        outcome = "passed"
        for node in test:
            if node.tag == "skipped":
                outcome = "xfail" if node.get("type") == "pytest.xfail" else "skipped"
            elif node.tag in {"failure", "error"}:
                raise ValueError((path, test.attrib["name"], node.tag))
        rows.append((module, test.attrib["name"], outcome))
    if not rows:
        raise ValueError(f"No tests in {path}")
    return sorted(rows)


def compare(folder, package):
    records = []
    for backend in ("original", "reuse"):
        key = f"{package}-{backend}"
        meta = json.loads((folder / (key + ".json")).read_bytes())
        if meta["status"] or (meta["package"], meta["backend"]) != (package, backend):
            raise ValueError(key)
        records.append(outcomes(folder / (key + ".xml"), package))
    if records[0] != records[1]:
        raise ValueError(f"{package} test identities or outcomes differ")
    audit = meta["audit"]
    if audit["hits"] < 1 or audit["active"] or not audit["restored"] or audit["entries"]:
        raise ValueError(f"scope not exercised or restored in {package}")
    return {
        "tests": len(records[0]),
        "outcomes": dict(Counter(r[2] for r in records[0])),
        "matching_outcomes_sha256": hashlib.sha256(json.dumps(records[0]).encode()).hexdigest(),
        "scope": audit,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(json.dumps({k: compare(args.folder, k) for k in ("astropy", "gammapy")}, indent=2))
