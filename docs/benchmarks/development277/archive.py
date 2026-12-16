"""Verify each process independently and keep each runner and build separate."""

import argparse
import json
import re
from pathlib import Path
from unittest.mock import patch

import diagnose
import run
from diagnose import compare
from report import PHOTONS, chart, collect, render, summarize, validate
from run import CASES, HERE, SCHEDULES, digest, read, require

LOCAL = {"original": 4, "adapted": 4, "medium": 36, "large": 16, "super": 4}
SETTINGS = {
    "reused": (
        "Shared duration row",
        PHOTONS,
        "0ee713c00db01384cd0b30ee90b0ee62cf98743a",
        "6751a7934af188efab71e923717e2af60514c0261c2f85b199a60750f73be067",
        "2e6d589f75c0d3d85e79a3d0d0f993e5f14803f9d5027fc74ab7d132644b3e65",
    ),
    "initial": (
        "Per-cell duration splits",
        ("original", *PHOTONS),
        "e78654ab8b31d28f46db71ad8470412726fd7a44",
        "a6b9a91bcb22fdc7189c014744ecc901186bc44f46ca47e6f6cd7061f6743c8c",
        "d18e50ac99ca3e8c89d8beff60f7bbbc7634252c71cc7fdef39450775bce91e9",
    ),
    "local": (
        "Interrupted local run",
        CASES,
        "78dfc1441ddc2d1b8b2d1034e21f25a8e9c31df3",
        "2c8fa542eab84a653156c0118d4f9dc9182186b0b8f8f2b64eee48c08db8ecc7",
        None,
    ),
}


def gather(name, folder):
    cases = SETTINGS[name][1]
    data = collect(folder, cases, LOCAL if name == "local" else None)
    if name == "reused":
        data["diagnostics"] = {
            case: read(folder / "diagnostics" / f"{case}.json") for case in SCHEDULES
        }
    return data


def reconstruct(name, data):
    # Both frozen validators read ROOT/src/rastropy/time/_scales.py for
    # the measured arm. Resolve this path against the measured checkout.
    # Worker scripts, schedule and observations retain their original paths.
    root = HERE / "measured"
    require(
        run.sha(root / "src/rastropy/time/_scales.py")
        == "d3b8e9e3d3e7d2960b90e72a142fa7879fa705058d9c9a1159f88cce01bacc13",
        "measured adapter",
    )
    with patch.object(run, "ROOT", root), patch.object(diagnose, "ROOT", root):
        return _reconstruct(name, data)


def _reconstruct(name, data):
    _, cases, revision, binary, exported = SETTINGS[name]
    require(data["host"]["revision"] == revision, "measured revision")
    rows = validate(data, cases, LOCAL if name == "local" else None)
    files = {}
    for case, records in rows.items():
        for r in records:
            require(r["native"] in (None, binary), "measured binary")
            files[f"{case}/{r['number']:02d}-{r['arm']}.json"] = r
    if name == "reused":
        for case in SCHEDULES:
            diagnostic = data["diagnostics"][case]
            result = compare(case, diagnostic["rows"])
            require(result == diagnostic["result"], "diagnostic comparison")
            require(not any(result["changed_stock_fields"].values()), "runner parity")
            for r in diagnostic["rows"]:
                require(r["host"] == data["host"] and r["native"] in (None, binary), "runner")
            files[f"diagnostics/{case}.json"] = diagnostic
    if exported:
        require(digest(files) == exported, "GitHub job log digest")
    return rows


def tables(data):
    summaries = {}
    reference = {}
    print("# UTC shifts on Fermi LAT photon data\n")
    print("Each section uses its own Astropy controls. The GitHub runs use")
    print("separate machines. Direct comparison of times across runs cannot")
    print("isolate the effect of either change. The [study guide](README.md)")
    print("explains how to read these results and the schedule checks.\n")
    for name, (title, *_) in SETTINGS.items():
        archive = data[name]
        rows = reconstruct(name, archive)
        for case in PHOTONS:
            out = rows[case][0]["output"]
            require(reference.setdefault(case, out) == out, "cross-host photon products")
        measured = {k: series for k, series in rows.items() if k in PHOTONS and len(series) == 36}
        summary = [summarize(k, v) for k, v in measured.items()]
        summaries[name] = summary
        render(archive, measured, summary, "## " + title)
        print()
    print("## Scheduling checks\n")
    print("The diagnostic run was separate from the historical parity check.")
    print("It has no speed result. Differences are field names at the top level")
    print("after matching plot curves and normalizing target order.\n")
    print("| Tutorial | Changed fields from historical stock | Changed fields within runner |")
    print("|---|---|---|")
    for case in SCHEDULES:
        changes = data["reused"]["diagnostics"][case]["result"]["changed_reference_fields"]
        print(f"| {case.capitalize()} | {', '.join(changes) or 'None'} | None |")
    return summaries


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--publish", nargs=3, type=Path, metavar=("REUSED", "INITIAL", "LOCAL"))
    args = p.parse_args()
    files = {k: HERE / f"{k}.json" for k in SETTINGS}
    if args.publish:
        data = {k: gather(k, f) for k, f in zip(SETTINGS, args.publish, strict=True)}
    else:
        data = {k: read(f) for k, f in files.items()}
    summary = tables(data)
    html = HERE / "results.html"
    slot = r'(<script id="records" type="application/json">).*?(</script>)'
    content, count = re.subn(
        slot, lambda m: m[1] + chart(summary) + m[2], html.read_text(), flags=re.DOTALL
    )
    require(count == 1, "chart slot")
    if args.publish:
        for name, dest in files.items():
            dest.write_text(
                json.dumps(data[name], indent=2, allow_nan=False, sort_keys=True) + "\n"
            )
        html.write_text(content)
    else:
        require(content == html.read_text(), "chart data")


if __name__ == "__main__":
    main()
