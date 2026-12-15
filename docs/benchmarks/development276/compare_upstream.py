"""Check each pytest outcome and each skip or expected failure reason."""

import hashlib
import json
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent


def digest(data):
    return hashlib.sha256(data).hexdigest()


def outcomes(file):
    root = ET.parse(file).getroot()
    (suite,) = root.findall("testsuite")
    assert suite.get("errors") == suite.get("failures") == "0"
    cases = {}
    for row in suite.findall("testcase"):
        key = (row.attrib["classname"].split("site-packages.")[-1], row.attrib["name"])
        assert key not in cases and key[0].startswith("astropy.")
        result = ("passed", "")
        if len(row):
            (skip,) = row
            assert skip.tag == "skipped" and skip.get("type") in ("pytest.skip", "pytest.xfail")
            result = (skip.attrib["type"], skip.attrib["message"])
        cases[key] = result
    assert int(suite.attrib["tests"]) == len(cases) > 0
    return cases


def check(folder):
    report = {}
    raw = {}
    for mode in ("stock", "scope"):
        file = folder / (mode + ".xml")
        raw[mode] = outcomes(file)
        record = json.loads((folder / (mode + ".json")).read_bytes())
        assert record["version"] == "7.2.4" and record["mode"] == mode and record["status"] == 0
        audit = record["audit"]
        if mode == "scope":
            assert audit["restored"] and audit["hits"] > 0 and audit["fallbacks"] == 0
        else:
            assert audit is None
        report[mode] = dict(record, xml=digest(file.read_bytes()))
    assert raw["stock"] == raw["scope"], "test identifiers, outcomes or reasons differ"
    groups = defaultdict(list)
    for key, (result, reason) in sorted(raw["stock"].items()):
        groups[result].append([*key, reason])
    report["common"] = {
        name: dict(count=len(rows), sha256=digest(json.dumps(rows).encode()))
        for name, rows in groups.items()
    }
    report["driver"] = digest((HERE / "upstream.py").read_bytes())
    return report


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable Python assertions")
    print(json.dumps(check(Path(sys.argv[1])), sort_keys=True, indent=2))
