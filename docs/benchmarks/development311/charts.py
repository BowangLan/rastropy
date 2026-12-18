"""Render the measured M17 wall times with the same scales as the main README."""

import argparse
import re

from analysis import TIERS, results
from run import HERE

from scripts.benchmark_charts import chart


def entries(measurements, field):
    for t, n in zip(TIERS, (2, 4, 8), strict=True):
        row = measurements[t][field]
        times = row["seconds"]
        speed, lo, hi = row["ratios"][1]
        verdict = row["decisions"][0]
        label = "Complete guide" if n == 8 else "Two-pass reduction"
        if field == "final":
            label = "Background matching"
        details = f"{n} tiles · " + (
            "final pass" if field == "final" else "3 passes and plots" if n == 8 else "both passes"
        )
        note = {
            "Unstable repeat": "Unstable",
            "Inconclusive": "No clear gain",
            "Slower": "Slower",
        }.get(verdict, "")
        yield (
            label,
            details,
            dict(
                stock=times["stock"] * 1000,
                scoped=times["current"] * 1000,
                ratio=None if verdict == "Unstable repeat" else speed,
                low=lo,
                high=hi,
                note=note,
            ),
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = results()
    wall, final = (list(entries(data, field)) for field in ("wall", "final"))
    for field, title, rows in (
        ("wall", "M17 · full elapsed time", wall),
        ("final", "M17 · final pass only", final),
        ("guide", "M17 · eight tiles", [wall[-1], final[-1]]),
    ):
        for mobile, name in [(False, field + ".svg"), (True, field + "-mobile.svg")]:
            svg = chart(title, rows, mobile, seconds_at_ms=1000).encode()
            if args.check:
                if (HERE / name).read_bytes() != svg:
                    raise SystemExit(f"Stale chart {name}")
            else:
                (HERE / name).write_bytes(svg)
        if args.check:
            home = HERE.parents[2] if field == "guide" else HERE
            stem = (HERE / field).relative_to(home).as_posix()
            readme = (home / "README.md").read_text()
            match = re.search(rf'src="{stem}\.svg" alt="([^"]+)"', readme)
            expected = [f"{m['ratio']:.2f}×" for _, _, m in rows if m["ratio"] is not None]
            if (
                not match
                or re.findall(r"[\d.]+×", match[1]) != expected
                or f'srcset="{stem}-mobile.svg"' not in readme
            ):
                raise SystemExit(f"Stale figure or alt text for {field}")


if __name__ == "__main__":
    main()
