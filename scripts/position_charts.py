"""Rebuild comparisons of Astropy and Rastropy on ZTF sky positions."""

import argparse
import json
import re
from statistics import median

import numpy as np

from scripts.benchmark_charts import ROOT, STUDIES, chart, summarize

HERE = STUDIES / "development323"
SIZES = {"medium": 8192, "large": 65536, "super": 262144}
STAGES = {"constructor": "SkyCoord", "total": "File to file"}
CALL = 'SkyCoord(lines, unit="deg")'
SCOPE = "accelerate_angle_parsing"
SEED = 3232026


def read(tier):
    return json.loads((HERE / f"{tier}.json").read_bytes())


def measurements(tier, stage, *, cpu=False):
    rows = read(tier)["records"][1:]
    if len(rows) != {"medium": 16, "large": 12, "super": 8}[tier]:
        raise ValueError("Missing paired records")

    def clocks(arm):
        return np.array([row["arms"][arm]["ns"][stage][int(cpu)] for row in rows])

    stock, current, repeat, numeric = map(clocks, ("stock", "current", "control", "numeric"))
    result = summarize(stock, current, repeat, SEED)
    result.update(
        scope=SCOPE,
        call=CALL,
        rounds=len(rows),
        repeat=median(repeat) / 1e6,
        control=median(stock / repeat),
        numeric=median(numeric) / 1e6,
    )
    if not result["stable"]:
        result.update(ratio=None, note="Noisy repeat")
    return result


def rows(stage):
    for tier, n in SIZES.items():
        yield (
            f"{n:,} positions",
            "ICRS decimal degrees" if stage == "constructor" else "ICRS text → Galactic text",
            measurements(tier, stage),
        )


def figures():
    yield (
        "ztf-positions",
        "ZTF · 262,144 positions",
        [
            (CALL, "In-memory decimal pairs", measurements("super", "constructor")),
            ("File to file", "Read, construct, transform, write", measurements("super", "total")),
        ],
    )
    for stage, label in STAGES.items():
        yield f"ztf-{stage}", f"ZTF · {label}", list(rows(stage))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    for name, title, data in figures():
        for mobile in (False, True):
            path = HERE / (name + ("-mobile" if mobile else "") + ".svg")
            content = chart(title, data, mobile).encode()
            if not check:
                path.write_bytes(content)
            elif path.read_bytes() != content:
                raise SystemExit(f"Refresh {path.name}")
        if check:
            page = (ROOT if name == "ztf-positions" else HERE) / "README.md"
            alt = re.search(rf'src="[^"]*{name}\.svg" alt="([^"]+)"', page.read_text())
            ratios = [f"{m['ratio']:.2f}×" for _, _, m in data if m["stable"]]
            if not alt or SCOPE not in alt[1] or re.findall(r"[\d.]+×", alt[1]) != ratios:
                raise SystemExit(f"Check {name} description in {page}")


if __name__ == "__main__":
    main()
