"""Regenerate the cosmic-ray comparisons from the saved paired wall clocks."""

import argparse
import json
import re
from statistics import mean

import numpy as np

from scripts.benchmark_charts import ROOT, STUDIES, chart, summarize

HERE = STUDIES / "development325"
SIZES = {"medium": "512 × 544", "large": "1,536 × 1,568", "super": "4,128 × 2,080"}
ROUNDS = {"medium": 16, "large": 12, "super": 8}
SEED = 2842026
CALL = "ccdproc.cosmicray_lacosmic(ccd, sigclip=5, gain=1.1, readnoise=5.0)"
SCOPE = "accelerate_ccdproc"


def measure(doc, case):
    tier = doc["tier"]
    rounds = doc["samples"]
    n = 1 if case == "clean" else {"medium": 5, "large": 3, "super": 1}[tier]
    count = 17 if case == "clean" else 1
    if len(rounds) != ROUNDS[tier]:
        raise ValueError("Incomplete detector run")

    def times(arm):
        values = []
        for row in rounds:
            group = row["arms"][arm][case]
            token = count if arm == "current" else 0 if arm == "previous" else None
            if len(group) != n or any(x["route"] != token or x["wall"] <= 0 for x in group):
                raise ValueError("Changed detector dispatch or batch")
            values.append(mean(x["wall"] for x in group))
        return np.array(values)

    stock, repeat, previous, current = map(times, ("stock", "control", "previous", "current"))
    m = summarize(stock, current, repeat, SEED)
    m.update(scope=SCOPE, call=CALL, rounds=len(rounds), previous=float(np.median(previous)) / 1e6)
    if not m["stable"]:
        m.update(note="Noisy repeat", ratio=None)
    return m


def rows(case):
    label = "cosmicray_lacosmic" if case == "clean" else "Internal median · 7 pixels"
    for tier, shape in SIZES.items():
        doc = json.loads((HERE / f"{tier}.json").read_bytes())
        if doc["tier"] != tier:
            raise ValueError("Wrong detector input")
        yield label, f"Palomar · {shape}", measure(doc, case)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    for case, name, title in (
        ("clean", "palomar", "Cosmic-ray cleaning"),
        ("filter7", "median", "Separable median"),
    ):
        points = list(rows(case))
        for mobile in (False, True):
            path = HERE / (name + ("-mobile" if mobile else "") + ".svg")
            stock = "CCDProc" if case == "clean" else "Original"
            content = chart(title, points, mobile, stock_label=stock).encode()
            if not check:
                path.write_bytes(content)
            elif path.read_bytes() != content:
                raise SystemExit(f"Refresh {path.name}")
        if check:
            for folder in [HERE, ROOT] if case == "clean" else [HERE]:
                page = (folder / "README.md").read_text()
                alt = re.search(rf'src="[^"]*{name}\.svg" alt="([^"]+)"', page)
                ratios = [f"{m['ratio']:.2f}×" for _, _, m in points if m["stable"]]
                if (
                    not alt
                    or SCOPE not in alt[1]
                    or re.findall(r"[\d.]+×", alt[1]) != ratios
                    or f"{name}-mobile.svg" not in page
                ):
                    raise SystemExit(f"Check {name} chart description in {folder}")


if __name__ == "__main__":
    main()
