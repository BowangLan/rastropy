"""Reconcile the download job archives and installed results with the 18 public wheels."""

import argparse
import csv
import io
import json
import re

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.doctor_check import catalog as c
from docs.benchmarks.doctor_check import public, records
from docs.benchmarks.eclipse_grid.study import canonical, digest
from docs.benchmarks.infrared_survey import sensitivity

RUN = 50770878894
REVISION = "8d09f709452e9870aaeea016a94c4ec5b4695a87"
HERE = c.HERE / "downloads"
INDEX = "181f03fa1d5d740382c87eab484e7af150181c31155176abe09c9d12100e4506"
ARCHES = ("x86", "arm", "apple")
FIELDS = ("power", "depth", "depth_err", "transit_time", "depth_snr", "log_likelihood")


def validate_index(jobs):
    expected = [f"series-{v}-{h}" for v in c.TAGS for h in c.HOSTS]
    require(sorted(expected) == sorted(jobs), "complete jobs")
    for k in ("job", "artifact", "archive"):
        require(len({r[k] for r in jobs.values()}) == 6, "distinct " + k)
    for name, job in jobs.items():
        require(
            job["run"] == RUN and job["revision"] == REVISION and job["name"] == name,
            "download run",
        )
        require(
            all(type(job[k]) is int and job[k] > 0 for k in ("job", "artifact")), "job identifiers"
        )
        require(set(job["files"]) == {f"{py}.json" for py in c.PYTHONS}, "three records per job")
        for checksum in (job["archive"], *job["files"].values()):
            require(re.fullmatch("[a-f0-9]{64}", checksum), "digest")
    require(
        len({v for row in jobs.values() for v in row["files"].values()}) == 18, "distinct records"
    )


def installation(raw, v, host, py, wheel, record, checksum):
    doc = json.loads(raw)
    require(digest(raw) == checksum and raw == canonical(doc) + b"\n", "canonical archived report")
    require(doc["host"] == host and doc["python"] == py, "host and Python")
    public.check_install(doc, v, wheel, record)
    require(
        doc["enabled"]["versions"] == doc["disabled"]["versions"]
        and doc["native"] == doc["disabled"]["native_sha256"],
        "one environment",
    )
    require(
        all(type(row["calls"]) is int for row in doc["dispatch"]),
        "integer dispatch counts",
    )
    stem = c.key(host, py)
    prior = json.loads((c.HERE / "8" / (stem + "-science.json")).read_bytes())
    reconcile(stem, prior["infrared"], doc["infrared"])
    return doc


def reconcile(stem, before, after):
    """Require the observed host variation to match two previously reproduced conversions."""
    require(stem in {c.key(h, py) for h in c.HOSTS for py in c.PYTHONS}, "known build")
    if stem != "x86311":
        require(canonical(before) == canonical(after), "build-time infrared replay")
        return
    full, power, baseline = sensitivity.load()
    require(field_changes(before, after) == ["result"], "WISE selection")
    for version, reference, kind in ((before, baseline, "restricted"), (after, full, "default")):
        require(
            canonical(version["result"]) == canonical(reference["observed"]),
            "documented WISE conversion",
        )
        require(version["result"]["samples"] == power[kind]["visits"], "prepared visit arrays")
    require(before["result"]["edges"] == after["result"]["edges"], "WISE boundaries")


def field_changes(a, b):
    require(set(a) == set(b), "field inventory")
    return sorted(k for k in a if canonical(a[k]) != canonical(b[k]))


def compare(installations):
    require(
        set(installations) == {(v, h, p) for v in c.TAGS for h in ARCHES for p in c.PYTHONS},
        "matrix",
    )
    require(len({d["native"] for d in installations.values()}) == 18, "binary inventory")
    wise = {h: installations[7, h, "3.12"]["infrared"] for h in ARCHES}
    for (_, h, _), doc in installations.items():
        require(canonical(doc["infrared"]) == canonical(wise[h]), "infrared within a platform")
    for h in ARCHES[1:]:
        require(field_changes(wise["x86"], wise[h]) == ["result"], "WISE input")
        require(
            field_changes(wise["x86"]["result"], wise[h]["result"])
            == ["decisions", "file", "predictions", "samples"],
            "WISE platform results",
        )
    require(len({d["result"]["file"] for d in wise.values()}) == 3, "WISE CSV files")
    grids = {h: installations[7, h, "3.12"]["stock"]["science"] for h in ARCHES}
    for h in ARCHES:
        for v in c.TAGS:
            record = installations[v, h, "3.12"]
            for arm in ("stock", "rust"):
                require(
                    canonical(record[arm]["science"]) == canonical(grids[h]),
                    "both editions and solvers",
                )
    require(canonical(grids["arm"]) == canonical(grids["apple"]), "ARM platform consistency")
    baseline, other = grids["x86"], grids["arm"]
    require(field_changes(baseline, other) == ["bands"], "input and period decision")
    for k, a in baseline["bands"].items():
        b = other["bands"][k]
        require(field_changes(a["sha256"], b["sha256"]) == sorted(FIELDS), "BLS differences")
        require(
            field_changes(a["candidate"], b["candidate"]) == (["center"] if k == "short" else []),
            "peak differences",
        )
        allowed = {"candidate", "sha256"}
        require(set(field_changes(a, b)) <= allowed, "grid and labels")
    return grids, wise


def read():
    raw = (HERE / "index.json").read_bytes()
    require(digest(raw) == INDEX, "download inventory")
    jobs = json.loads(raw)
    validate_index(jobs)
    builds = {v: c.read(v) for v in c.TAGS}
    results = {}
    for v in c.TAGS:
        for host, (arch, *_) in c.HOSTS.items():
            job = jobs[f"series-{v}-{host}"]
            for py in c.PYTHONS:
                stem = c.key(host, py)
                raw = (HERE / str(v) / (stem + ".json")).read_bytes()
                results[v, arch, py] = installation(
                    raw, v, host, py, *builds[v][stem], job["files"][py + ".json"]
                )
    grids, wise = compare(results)
    return jobs, results, grids, wise


def table(jobs, results):
    rows = []
    for (v, h, py), r in results.items():
        job = jobs[f"series-{v}-{r['host']}"]
        version = r["enabled"]["versions"]
        epochs = r["infrared"]["result"]
        row = dict(
            edition=v,
            platform=records.LABEL[h],
            **version,
            job=job["job"],
            record=job["files"][py + ".json"],
            wheel=r["installation"]["downloaded"],
            installed=r["installation"]["installed"],
            native=r["native"],
            reference=r["reference"],
            ztf=r["boundaries"],
            wise_fits=epochs["fits"],
            wise_edges=epochs["edges"],
            wise_csv=epochs["file"],
        )
        for k in ("short", "long"):
            b = r["stock"]["science"]["bands"][k] if py == "3.12" else None
            row[k + "_trials"] = b["sizes"][1] if b else None
            for f in ("period", "power", "transit_time", "mask"):
                row[k + "_" + f] = b["sha256"][f] if b else None
        rows.append(row)
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode("ascii")


def page(jobs, results, grids, wise):
    links = []
    for v in c.TAGS:
        for host, (h, *_) in c.HOSTS.items():
            job = jobs[f"series-{v}-{host}"]
            url = f"{c.REPO}/actions/runs/{RUN}/job/{job['job']}"
            columns = [c.REFERENCE[v], f"[{records.LABEL[h]}]({url})"]
            for py in c.PYTHONS:
                row = results[v, h, py]
                path = f"downloads/{v}/{c.key(host, py)}.json"
                columns.append(f"[{row['enabled']['versions']['python']}]({path})")
            columns.append(f"`{wise[h]['result']['file'][:12]}`")
            links.append("| " + " | ".join(columns) + " |")
    installs = "\n".join(links)
    short, long = (grids["x86"]["bands"][k] for k in ("short", "long"))
    steps = grids["x86"]["decision"]["labels"]["keller"]["steps"][0]
    return f"""# Do both public previews reproduce Astropy?

**Yes, on all 18 fresh installations in this check.** Both editions
ran the ZTF and WISE Bayesian Blocks searches. On Python 3.12 we
also ran two complete eclipse grids on each of the three platforms
with each edition. Each result matched the Astropy installed in that
environment. Moving between machines can change results with either
library. These runs checked correctness without measuring speed.

## Find the record for your installation

Follow a Python version for the individual inputs, outputs and dispatch
counts. The system links open the installation logs. The final column
is the start of the SHA-256 of the WISE candidate file in all three
Python environments in that row.

| Astropy | System | CPython 3.11 | 3.12 | 3.13 | WISE CSV |
|---|---|---|---|---|---|
{installs}

[Download the summary CSV](downloads.csv) ·
[Check the installed binary](README.md) · [Install with uv](../../wheels.md)

## Which results travel across machines?

**Bayesian Blocks on ZTF.** The [example script](../../../examples/ztf_blocks.py)
wrote the same boundaries on all 84 light curves. The profile recorded
82 Rust calls and two calls handled by Astropy. Keeping those two
fallbacks in the comparison checks the script as a user runs it.

**Bayesian Blocks on WISE.** Each installation started from the same
317,755 exposures, selected 144,188 good rows and made 11,076 visits
for 823 sources. All 1,610 fits gave the same 13,349 boundaries across
all hosts. Within each installation, Astropy, the direct Rust import
and the acceleration scope also agreed on the baseline summaries,
predictions and CSV bytes.

The prepared fluxes and output files differed across systems. Even
the **same** Astropy 8 preview wheel on Linux x86-64 Python 3.11 gave
`47eb5b59…` in its [build job](8/x86311-science.json) and `23c4e2f0…`
in its [download job](downloads/8/x86311.json). These correspond to
the two previously reproduced
[NumPy conversions](../infrared_survey/README.md#why-can-a-replay-differ-on-another-computer).
The complete [comparison](downloads.py) checks those two exact results
and treats any other change as a failure. The earlier jobs did not
record which CPU instructions NumPy selected. A matching wheel hash
alone cannot guarantee an identical science file.

In a [follow-up with saved inputs](../wise_platform/README.md),
substituting either archived conversion reproduced the corresponding
file on all three platforms. Stock Astropy also reproduced the third
file using the saved Apple conversion. All 238 candidates kept their
rank. We cannot infer the earlier jobs' active instructions from this
experiment.

**Box least squares on ZTF J1637+4917.** We used the reported
uncertainties, depth signal-to-noise and all 897 observations. The
short and long grids contain {short["sizes"][1]:,} and {long["sizes"][1]:,}
periods. The same {short["inside"]} and {long["inside"]} measurements
fell in the winning short and long windows respectively on every host.
The long grid won at **{long["candidate"]["days"]:.12f} days**.
This is {steps:.2f} frequency steps from the published period and
misses the one-step criterion. Changing weights and the observing
interval changes the scientific question. See the
[first-year search](../keller-bls/README.md) with 837 observations
and the [equal-weight search](../keller_sample/README.md) with 897.

On each host, stock and scoped calls matched across every returned
array. Both ARM64 systems also agreed with each other. Comparing x86
with ARM, the trial periods and best durations agreed. Power, depth,
depth uncertainty, depth SNR, log likelihood and center time each
differed somewhere in both grids. The winning short center differed
by {abs(short["candidate"]["center"] - grids["arm"]["bands"]["short"]["candidate"]["center"]):.2g}
days. The long winner and the first-maximum decisions were identical.
The [trial-by-trial comparison](PHASE.md) traces 449 other changed
masks to the choice of phase bin. Inspect the individual exposures
in the [interactive diagram](compare.html).

## Reproduce or audit

The [six jobs]({c.REPO}/actions/runs/{RUN}) ran the
[download script]({c.REPO}/blob/{REVISION}/docs/benchmarks/doctor_check/download.sh)
in new uv environments. Each checked the public URL, downloaded wheel
and installed files except the installer-written `RECORD`, both
binary fingerprints and the enabled and disabled probes. The
[inventory](downloads/index.json) binds the jobs to their archived
reports and the file hashes printed by each worker.

From the locked checkout, check the reports and regenerate the tables
offline. See the [live replay instructions](README.md#recheck-the-evidence)
to rerun the calculations. Rechecking hashes and invariants cannot
establish equivalence outside these calls.

```sh
uv run --locked --no-sync python -B -m docs.benchmarks.doctor_check.downloads --check
uv run --locked --no-sync python -m pytest -q tests/test_verified_preview_downloads.py
```
"""


def files():
    data = read()
    return {"downloads.csv": table(*data[:2]), "DOWNLOADS.md": page(*data).encode()}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--check", action="store_true")
    opts = cli.parse_args()
    for name, raw in files().items():
        path = c.HERE / name
        if opts.check:
            require(path.read_bytes() == raw, "regenerate " + name)
        else:
            path.write_bytes(raw)
