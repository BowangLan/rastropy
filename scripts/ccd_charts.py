"""Regenerate the CCD arithmetic and cosmic-ray comparisons from the saved paired wall clocks."""

import argparse
import json
import re
from statistics import mean

import numpy as np

from scripts.benchmark_charts import GUIDES, STUDIES, chart, summarize

HERE = STUDIES / "development325"
FUSED = STUDIES / "development326"
REGIONS = STUDIES / "development331"
ARITHMETIC = STUDIES / "development327"
TILED = STUDIES / "development328"
TILED_ROUNDS = dict(guide=40, medium=20, large=20, super=10)
OPERATIONS = {
    "calibrate": ("Subtract and apply gain", "ccd.subtract(sky).multiply(gain)"),
    "multiply": ("ccd.multiply(gain)", "ccd.multiply(gain)"),
    "subtract": ("ccd.subtract(sky)", "ccd.subtract(sky)"),
    "copy": ("ccd.copy()", "ccd.copy()"),
    "reduction": ("Full CCDProc guide", None),
}
SIZES = {"medium": "512 × 544", "large": "1,536 × 1,568", "super": "4,128 × 2,080"}
ROUNDS = {"guide": 32, "medium": 16, "large": 12, "super": 8}
SEED = 2842026
CALL = "ccdproc.cosmicray_lacosmic(ccd, sigclip=5, gain=1.1, readnoise=5.0)"
SCOPE = "accelerate_ccdproc"


def measure(doc, case, *, fused=False, arithmetic=False, tiled=False):
    tier = doc["tier"]
    rounds = doc["samples"]
    n = 3 if case == "reduction" else 1
    if case == "filter7" or (arithmetic and tier != "guide"):
        n = {"medium": 5, "large": 3, "super": 1}[tier]
    count = 17 if case == "clean" else 1
    if len(rounds) != (TILED_ROUNDS if tiled else ROUNDS)[tier]:
        raise ValueError("Incomplete detector run")

    def times(arm):
        values = []
        for row in rounds:
            group = row["arms"][arm][case]
            token = count if arm == "current" else 0 if arm == "previous" else None
            if fused:
                token = {
                    "current": [1, 1 if tier == "guide" else 4, 0],
                    "previous": [0, 0, 5 if tier == "guide" else 17],
                }.get("current" if arm == "baseline" and tiled else arm)
                if tiled and tier == "guide" and token:
                    token.extend([14, 8, 15, 0, 0])
            if arithmetic:
                ops = {"calibrate": 2, "copy": 0, "reduction": 14}.get(case, 1)
                propagated = 8 if case == "reduction" else ops
                copies = 15 if case == "reduction" else int(case == "copy")
                token = {
                    "previous": [0, 0, 0, propagated, 0],
                    "current": [ops, propagated, copies, 0, 0],
                    "baseline": [ops, propagated, copies, 0, 0],
                }.get(arm)
            if len(group) != n or any(x["route"] != token or x["wall"] <= 0 for x in group):
                raise ValueError("Changed detector dispatch or batch")
            values.append(mean(x["wall"] for x in group))
        return np.array(values)

    stock, repeat, previous, current = map(times, ("stock", "control", "previous", "current"))
    m = summarize(stock, current, repeat, SEED)
    m.update(scope=SCOPE, call=CALL, rounds=len(rounds), previous=float(np.median(previous)) / 1e6)
    if fused:
        m.update(arguments="fused_lacosmic=True", scope_label="fused_lacosmic=True")
        # A separate paired estimate for the incremental change.
        change = summarize(previous, current, previous, SEED)
        m["change"] = (change["ratio"], change["low"], change["high"])
    if arithmetic:
        if m["high"] < 1:
            m["note"] = "Slower"
        m.update(
            scope="accelerate_uncertainties",
            arguments="ccd_arithmetic=True",
            scope_label="ccd_arithmetic=True",
            call=OPERATIONS[case][1],
        )
    if tiled:
        baseline = times("baseline")
        m["baseline"] = float(np.median(baseline)) / 1e6
        if m["stable"]:
            change = summarize(baseline, current, baseline, SEED)
            m["revision" if fused else "change"] = (change["ratio"], change["low"], change["high"])
    if not m["stable"]:
        m.update(note="Noisy repeat", ratio=None)
    return m


def arithmetic_rows(case, *, tiled=True):
    folder = TILED if tiled else ARITHMETIC
    for tier, shape in ({"guide": "31 statements"} if case == "reduction" else SIZES).items():
        doc = json.loads((folder / f"{tier}.json").read_bytes())
        if doc["tier"] != tier:
            raise ValueError("Wrong arithmetic input")
        yield (
            OPERATIONS[case][0],
            shape if tier == "guide" else f"Palomar · {shape}",
            measure(doc, case, arithmetic=True, tiled=tiled),
        )


def rows(case):
    if case in ("fused", "regions"):
        adaptive = case == "regions"
        folder = REGIONS if adaptive else FUSED
        for tier, shape in SIZES.items():
            doc = json.loads((folder / f"{tier}.json").read_bytes())
            if doc["tier"] != tier:
                raise ValueError("Wrong detector input")
            yield (
                "cosmicray_lacosmic",
                f"Palomar · {shape}",
                measure(doc, "clean", fused=True, tiled=adaptive),
            )
        guide = json.loads((folder / "guide.json").read_bytes())
        if guide["tier"] != "guide":
            raise ValueError("Wrong guide input")
        yield (
            "Full CCDProc guide",
            "31 statements · 100 × 232",
            measure(guide, "reduction", fused=True, tiled=adaptive),
        )
        return
    label = "cosmicray_lacosmic" if case == "clean" else "Internal median · 7 pixels"
    for tier, shape in SIZES.items():
        doc = json.loads((HERE / f"{tier}.json").read_bytes())
        if doc["tier"] != tier:
            raise ValueError("Wrong detector input")
        yield label, f"Palomar · {shape}", measure(doc, case)


def arithmetic_figures(check, *, tiled):
    study = TILED if tiled else ARITHMETIC
    for case in OPERATIONS:
        if case == "reduction":
            continue
        points = list(arithmetic_rows(case, tiled=tiled))
        for mobile in (False, True):
            path = study / (case + ("-mobile" if mobile else "") + ".svg")
            content = chart(
                "CCDData · sky and gain" if case == "calibrate" else "CCDData · " + case,
                points,
                mobile,
                previous_label="Errors",
                scoped_label="Current" if tiled else "CCD mode",
                baseline_label="Prior" if tiled else None,
            ).encode()
            if not check:
                path.write_bytes(content)
            elif path.read_bytes() != content:
                raise SystemExit(f"Refresh {path.name}")
        if check:
            pages = [study / "README.md"]
            if tiled and case == "calibrate":
                pages.append(GUIDES / "images.md")
            for path in pages:
                page = path.read_text()
                alt = re.search(rf'src="[^"]*{case}\.svg" alt="([^"]+)"', page)
                ratios = [f"{m['ratio']:.2f}×" for _, _, m in points if m["stable"]]
                if (
                    not alt
                    or re.findall(r"[\d.]+×", alt[1]) != ratios
                    or f"{case}-mobile.svg" not in page
                ):
                    raise SystemExit(f"Check {case} chart description in {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    check = parser.parse_args().check
    arithmetic_figures(check, tiled=False)
    arithmetic_figures(check, tiled=True)
    for case, name, title in (
        ("regions", "regions", "CCDProc vs. Rastropy"),
        ("fused", "detector", "Tiled cosmic-ray detection"),
        ("clean", "palomar", "Cosmic-ray cleaning"),
        ("filter7", "median", "Separable median"),
    ):
        folder = {"regions": REGIONS, "fused": FUSED}.get(case, HERE)
        points = list(rows(case))
        for mobile in (False, True):
            path = folder / (name + ("-mobile" if mobile else "") + ".svg")
            stock = "CCDProc" if case != "filter7" else "Original"
            options = (
                dict(
                    previous_label="Filters",
                    scoped_label="Fused",
                    show_saved=True,
                    seconds_at_ms=1000,
                )
                if case == "regions"
                else {}
            )
            content = chart(title, points, mobile, stock_label=stock, **options).encode()
            if not check:
                path.write_bytes(content)
            elif path.read_bytes() != content:
                raise SystemExit(f"Refresh {path.name}")
        if check:
            pages = [folder / "README.md"]
            if case == "regions":
                pages.append(GUIDES / "images.md")
            for path in pages:
                page = path.read_text()
                alt = re.search(rf'src="[^"]*{name}\.svg" alt="([^"]+)"', page)
                ratios = [f"{m['ratio']:.2f}×" for _, _, m in points if m["stable"]]
                if (
                    not alt
                    or SCOPE not in alt[1]
                    or (case in ("fused", "regions") and "fused_lacosmic=True" not in alt[1])
                    or re.findall(r"[\d.]+×", alt[1]) != ratios
                    or f"{name}-mobile.svg" not in page
                ):
                    raise SystemExit(f"Check {name} chart description in {path}")


if __name__ == "__main__":
    main()
