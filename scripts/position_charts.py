"""Rebuild the original and current comparisons of sky-position workflows."""

import argparse
import json
import re
from statistics import median

import numpy as np

from scripts.benchmark_charts import GUIDES, STUDIES, chart, summarize

HERE = STUDIES / "development323"
CURRENT = STUDIES / "development324"
SIZES = {"medium": 8192, "large": 65536, "super": 262144}
STAGES = {"constructor": "SkyCoord", "total": "File to file"}
CALL = 'SkyCoord(lines, unit="deg")'
SCOPE = "accelerate_angle_parsing"
SEED = 3232026


def read(tier, study=HERE):
    return json.loads((study / f"{tier}.json").read_bytes())


def measurements(tier, stage, *, cpu=False, study=HERE):
    """Default to the archived inputs used by development323/analysis.py."""
    sdss = tier == "sdss"
    recent = study == CURRENT
    rounds = (
        {"medium": 20, "large": 10, "super": 10, "sdss": 12}
        if recent
        else {"medium": 16, "large": 12, "super": 8}
    )
    samples = read(tier, study)["records"][1:]
    if len(samples) != rounds[tier]:
        raise ValueError("Missing paired records")

    def elapsed(arm):
        return (arm["clocks"] if sdss else arm["ns"][stage])[int(cpu)]

    def clocks(arm):
        return np.array([elapsed(row["arms"][arm]) for row in samples])

    stock, current, repeat = map(clocks, ("stock", "current", "control"))
    seed = 3242026 if recent else SEED
    m = summarize(stock, current, repeat, seed)
    m.update(
        scope=SCOPE,
        call="SkyCoord(names, unit=(u.hourangle, u.deg))" if sdss else CALL,
        rounds=len(samples),
        repeat=median(repeat) / 1e6,
        control=median(stock / repeat),
        numeric=median(clocks("fixed" if sdss else "numeric")) / 1e6,
    )
    if recent and not sdss:
        previous = clocks("previous")
        paired = previous / current
        n = len(samples)
        idx = np.random.default_rng(seed).integers(n, size=(10000, n))
        lo, hi = np.percentile(np.median(paired[idx], axis=1), [2.5, 97.5])
        m.update(previous=median(previous) / 1e6, change=(median(paired), lo, hi))
    if not m["stable"]:
        m.update(ratio=None, note="Noisy repeat")
    return m


def rows(stage, study=CURRENT):
    for tier, n in SIZES.items():
        yield (
            f"{n:,} positions",
            "ICRS decimal degrees" if stage == "constructor" else "ICRS text → Galactic text",
            measurements(tier, stage, study=study),
        )


def sdss_row():
    return (
        "SDSS · Galactic cut",
        "105,783 names · |b| ≥ 45°",
        measurements("sdss", "total", study=CURRENT),
    )


def figures(study):
    data = [
        (CALL, "In-memory decimal pairs", measurements("super", "constructor", study=study)),
        (
            "File to file",
            "Read, construct, transform, write",
            measurements("super", "total", study=study),
        ),
    ]
    if study == CURRENT:
        yield (
            "sky-positions",
            "Sky coordinates",
            [
                (CALL, "ZTF · 262,144 decimal pairs", data[0][2]),
                ("ZTF · File to file", "Same positions → Galactic text", data[1][2]),
                sdss_row(),
            ],
        )
    else:
        yield "ztf-positions", "ZTF · 262,144 positions", data
    for stage, label in STAGES.items():
        yield f"ztf-{stage}", f"ZTF · {label}", list(rows(stage, study))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    for study in (HERE, CURRENT):
        for name, title, data in figures(study):
            for mobile in (False, True):
                path = study / (name + ("-mobile" if mobile else "") + ".svg")
                content = chart(title, data, mobile).encode()
                if not check:
                    path.write_bytes(content)
                elif path.read_bytes() != content:
                    raise SystemExit(f"Refresh {path.name}")
            if check:
                page = GUIDES / "coordinates.md" if name == "sky-positions" else study / "README.md"
                alt = re.search(rf'src="[^"]*{name}\.svg" alt="([^"]+)"', page.read_text())
                ratios = [f"{m['ratio']:.2f}×" for _, _, m in data if m["stable"]]
                if not alt or SCOPE not in alt[1] or re.findall(r"[\d.]+×", alt[1]) != ratios:
                    raise SystemExit(f"Check {name} description in {page}")


if __name__ == "__main__":
    main()
