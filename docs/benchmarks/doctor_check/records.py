"""Generate the two verification tables from the pinned assets and the native job reports."""

import argparse

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.doctor_check import catalog as c

LABEL = {"x86": "Linux x86-64", "arm": "Linux ARM64", "apple": "Apple Silicon"}


def section(edition):
    tag = c.TAGS[edition]
    ref = c.REFERENCE[edition]
    kind = "Full" if edition == 7 else "Time-series"
    local = f"../../releases/{tag}"
    lines = [
        f"## {kind} preview with Astropy {ref}",
        "",
        f"[Install]({c.REPO}/releases/tag/{tag}) · [All hashes]({local}/builds.json) · "
        f"[Checksums]({local}/SHA256SUMS) · [Requirements]({local}/timeseries.txt)",
        "",
        "| CPython | System | Native SHA-256 prefix | Tests | Equal | Weighted |",
        "|---|---|---|---:|---:|---:|",
    ]
    for stem, (row, doc) in c.read(edition).items():
        label = LABEL[c.HOSTS[row["host"]][0]]
        job = f"{c.REPO}/actions/runs/{row['run']}/job/{row['id']}"
        record = f"[`{row['native'][:16]}`]({edition}/{stem}.json)"
        lines.append(
            f"| {row['python']} | {label} | {record} | [{row['passed']:,}]({job}) "
            f"| {doc['unweighted']['compared']:,} | {doc['weighted']['compared']:,} |"
        )
    return "\n".join(lines)


def page():
    return f"""# Identify a Rastropy preview

Run `rastropy doctor --probe` in the environment you use for analysis.
Find your **native SHA-256 prefix** below, then follow it to compare
the entire 64-digit `enabled.native_sha256`. The wheel digest covers
the whole package. Two wheels can report the same version yet contain
different code. Record both digests, the CPU and your lockfile.

See the [18 fresh installations](DOWNLOADS.md) for results with
the public downloads, including three different WISE candidate files
and a full-grid check of both eclipse searches on Python 3.12.

The [five offline tests](../../profile.md#verify-the-installed-build)
compare Astropy results and binding restoration. A normal installation
uses Rust for measured data, a likelihood grid and a weighted SNR grid.
Astropy handles ten events and seven trial periods. Each build job also
set `RASTROPY_DISABLE_ACCELERATION=1` and required zero native calls,
matching results and CLI status 3. These probes check the two time-series
paths. They cannot qualify all Astropy calls on your computer.

{section(7)}

{section(8)}

## What the numbers mean

**Tests** counts passing tests in the installed wheel job. Cases
vary by architecture and edition. Each job also ran 8,192 randomized
grids with equal weights and 8,192 with nonuniform or non-unit weights.
**Equal** and **Weighted** count the periods with a defined fit out of
172,808 per set. These counts apply separately to likelihood and depth
SNR, which share the inputs. The processors and numerical libraries can
produce different fixtures at a boundary even from the same seed.

The [grid checks](../../../scripts/check_preview_routes.py) compare
all seven fitted arrays byte for byte with the local Astropy C
implementation on defined periods. A missing fit requires rejecting
the **whole** native call. When the grid also contains defined periods,
the checker makes another call on those periods to compare them.
The JSON records distinguish missing periods (`no_fit`) from rejected
grids (`delegated`). The counts are finite observations, with no
frequency or speed inference for a user's data.

## Recheck the evidence

The [workflow](../../../.github/workflows/preview-wheels.yml) built
the [pinned source]({c.REPO}/tree/{c.REVISION})
on each host. [Preparation](prepare.py) checks the archived job
files, their digests, the contents and `RECORD` of each wheel, the
source distribution, platform tags and the digest printed by
`doctor`. The public requirements and checksum files were generated
from those records. We downloaded all 24 release assets again,
including 18 wheels. All bytes agreed. The new releases leave
[earlier builds](../../wheels.md#reproduce-the-earlier-97-star-replay)
available. The full preview predates the
[mean restoration change](../../default-mean.md#declining-a-late-invalid-value).

From a checkout with the [locked environment](../../../README.md#install-with-uv),
check the published manifests and tables offline.

```sh
uv run --locked --no-sync python -B -m docs.benchmarks.doctor_check.catalog
uv run --locked --no-sync python -B -m docs.benchmarks.doctor_check.records --check
uv run --locked --no-sync python -m pytest -q tests/test_verified_preview_downloads.py
```

To check the public distribution on a supported host, give each edition a
new directory. Allow time and memory for both full period grids. The
script installs all three Python versions and validates installed bytes.
It compares Bayesian Blocks on 84 ZTF series and on 823 WISE sources.
On Python 3.12 it also runs [two complete ZTF grids](eclipses.py)
with `objective="snr"` and the reported errors of J1637+4917.
Separate processes run stock Astropy and the one-worker scope. Checks
cover all returned arrays, the first peak, ties, membership, dispatch
and unchanged input and binding state. The 897 observations in
[epochs.csv](../keller_sample/epochs.csv) cover a longer window than
the 837-point [first-year study](../keller-bls/README.md). There is no
timing comparison in this check.

```sh
mkdir -p benchmark-results
bash docs/benchmarks/doctor_check/download.sh 7 benchmark-results/check-7
bash docs/benchmarks/doctor_check/download.sh 8 benchmark-results/check-8
```
"""


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    path = c.HERE / "README.md"
    if parser.parse_args().check:
        require(path.read_text() == page(), "wheel tables")
    else:
        path.write_text(page())
