"""Check one stock and accelerated run per case and print the timing table."""

import argparse
import json
from pathlib import Path


def verify(folder, case):
    stock, rust = (
        json.loads((folder / f"{backend}-{case}.json").read_text())
        for backend in ("astropy", "rust")
    )
    if case == "j1637":
        if stock["source"] != "ZTF J1637+4917" or stock["band"] != "long":
            raise ValueError("Wrong target or band for J1637")
    elif stock["band"] != case or "injected_days" not in stock:
        raise ValueError(f"{case}: wrong injection")
    if (stock["backend"], rust["backend"]) != ("astropy", "rust"):
        raise ValueError(f"{case}: incorrect backend labels")
    if (stock["accepted"], rust["accepted"], rust["workers"]) != (0, 1, 1):
        raise ValueError(f"{case}: incorrect dispatch")
    if set(stock["sha256"]) != {
        "period",
        "power",
        "depth",
        "depth_err",
        "duration",
        "transit_time",
        "depth_snr",
        "log_likelihood",
        "mask",
    }:
        raise ValueError(f"{case}: missing periodogram or mask digest")
    excluded = {"backend", "accepted", "workers", "wall_seconds", "cpu_seconds", "peak_rss_kib"}
    different = sorted(
        k
        for k in (stock.keys() | rust.keys()) - excluded
        if k not in rust or k not in stock or stock[k] != rust[k]
    )
    if different:
        raise ValueError(f"{case}: differences in {different}")
    if stock["recovered"] != (stock["frequency_error_steps"] <= 1):
        raise ValueError(f"{case}: inconsistent recovery classification")
    return stock, rust


def report(folder):
    lines = [
        "| Case | Periods | Backend | Wall (s) | CPU (s) | Peak RSS (MiB) |",
        "|---|---:|---|---:|---:|---:|",
    ]
    for case in ("short", "long", "j1637"):
        for row in verify(folder, case):
            filename = f"{row['backend']}-{case}.json"
            name = "Astropy" if row["backend"] == "astropy" else "Rastropy"
            lines.append(
                f"| {case} | {row['periods']:,} | [{name}]({filename}) | "
                f"{row['wall_seconds']:.2f} | {row['cpu_seconds']:.2f} | "
                f"{row['peak_rss_kib'] / 1024:.1f} |"
            )
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", nargs="?", type=Path, default=Path(__file__).parent)
    print(report(parser.parse_args().folder))
