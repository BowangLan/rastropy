"""Check the five-region and full catalog archives without PyArrow or survey files."""

import json
import re

from benchmarks import quality_catalog as q
from docs.benchmarks.development273 import verify_fits
from docs.benchmarks.development274.report import HERE, JOBS, require, verify_plan

digest = q.original.digest
PRIOR = HERE.parent / "development249"
MANIFEST = PRIOR / "raw/shards.json"
SHARDS_HASH = "4261ab5e728985384a4aa14a3a7384191388c8d8ce613698416ba4e78462d119"
REGIONS_HASH = "04ac71fc4e3693a0330fe74d15de5232c9a148068b8e9c1c6c7eaa77a7ab47cf"
WHOLE_HASH = "2a5d6205b40fdf9cfb48ef7b3da5abf058a4cd4ed219c14ef81c35255656ceda"


def check(regions, whole, plan):
    require(digest(MANIFEST) == SHARDS_HASH == regions["manifest"], "source manifest")
    require(regions["pipeline"] == plan["pipeline"], "pipeline")
    require(regions["minimum"] == 20 and regions["batch"] == 32768, "policy")
    for record, script in [(regions, "regions.py"), (whole, "whole.py")]:
        require(record["script"] == digest(HERE / script), script)
        require(record["native"] == plan["native"], "release")
        require(record["versions"] == plan["versions"], "versions")
    files = regions["files"]
    manifest = json.loads(MANIFEST.read_bytes())
    require(len(files) == len(manifest) == 5, "file count")
    # The earlier study used a different minimum. Compare the counts
    # before its eligibility cut and use only monotonicity afterwards.
    earlier = {}
    for line in (PRIOR / "METRICS.md").read_text().splitlines():
        if re.match(r"^\| \d{3} \| ", line):
            pix, *values = line.strip("| ").replace(",", "").split(" | ")
            earlier[pix] = list(map(int, values))
    for row, (pix, info) in zip(files, manifest.items(), strict=True):
        n, groups, raw, good, usable, sources, _ = earlier[pix]
        require(row["file"] == info["name"] and row["sha256"] == info["sha256"], "file identity")
        require(row["objects"] == info["rows"] == n, "row count")
        require(row["row_groups"] == groups, "row groups")
        require((row["raw"], row["good"]) == (raw, good), "quality counts")
        require(sources <= row["eligible"] <= n, "eligible records")
        require(0 <= row["masked"] <= raw - good and row["visits"] <= raw, "mask count")
        visible = row["visits"] - row["masked"]
        require(max(20 * row["eligible"], usable) <= visible <= good, "visible visits")
        require(good - visible <= 19 * (n - row["eligible"]), "rejected visits")
        require(row["batches"] == (n + 32767) // 32768, "batches")
        require(row["rust_groups"] == row["batches"], "group dispatch")
        require(re.fullmatch("[0-9a-f]{64}", row["paired_state"]), "state digest")
    require(whole["example"] == digest(q.ROOT / "examples/ztf_catalog.py"), "example")
    require(whole["comparator"] == digest(verify_fits.HERE / "fits_check.py"), "comparator")
    sources = whole["python_sources"]
    require(set(sources) == set(q.PYTHON_FILES), "catalog sources")
    changed = {k for k, v in sources.items() if v != plan["python_sources"][k]}
    require(changed == {"table/grouped.py", "_table_scope.py"}, "batching changes")
    path = verify_fits.HERE / "stock.json"
    require(digest(path) == whole["stock"] == verify_fits.STOCK_HASH, "stock archive")
    ref = verify_fits.read(path, "fits_reference.py")
    require(ref["versions"] == whole["versions"], "stock reference")
    require(ref["tile"] == whole["tile"] == plan["tile"], "tile")
    require(re.fullmatch("[0-9a-f]{64}", whole["catalog"]), "catalog digest")
    batches = ref["batches"]
    expected = [{k: b[k] for k in ("start", "eligible", "fits")} for b in batches]
    require(whole["batches"] == expected and len(expected) == 14, "stock batch")
    tile = next(r for r in files if r["sha256"] == whole["tile"])
    require(whole["good"] == tile["good"], "good visits")
    mapping = {"raw": "raw", "visits": "kept", "masked": "masked", "sources": "eligible"}
    for name, source in mapping.items():
        require(whole[name] == sum(b[source] for b in batches), name)
        require(whole[name] == tile["eligible" if name == "sources" else name], "tile totals")
    route = ["table.read_lightcurves", "rust", "masked", tile["row_groups"]]
    require(whole["dispatch"] == [*q.BASE, route], "catalog dispatch")
    fields = ("objects", "raw", "good", "eligible", "visits", "masked", "batches", "rust_groups")
    return {name: sum(row[name] for row in files) for name in fields}


def load():
    parts = HERE / "regions.json", HERE / "whole.json"
    require(digest(parts[0]) == REGIONS_HASH, "region archive")
    require(digest(parts[1]) == WHOLE_HASH, "whole archive")
    return check(*[json.loads(p.read_bytes()) for p in parts], verify_plan(JOBS))


if __name__ == "__main__":
    print(json.dumps(load(), indent=2))
