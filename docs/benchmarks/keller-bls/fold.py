"""Plot the winning fold and refit nearby trials with stock Astropy."""

import hashlib
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from astropy.timeseries import BoxLeastSquares

from benchmarks.keller_bls import j1637_curve

HERE = Path(__file__).resolve().parent


def main():
    record = json.loads((HERE / "rust-j1637.json").read_text())
    t, y = j1637_curve(HERE / "j1637.csv")
    model = BoxLeastSquares(t, y)
    step = record["spacing_per_day"]
    relative = np.arange(-8, 10)
    frequencies = 10 + (record["best_index"] + relative) * step
    fits = model.power(1 / frequencies, record["durations_days"])
    i = int(np.argmax(fits.power))
    period, center = fits.period[i], fits.transit_time[i]
    mask = model.transit_mask(t, period, fits.duration[i], center)
    assert period == record["best_days"]
    assert hashlib.sha256(mask).hexdigest() == record["sha256"]["mask"]
    phase = ((t - center) / period + 0.5) % 1 - 0.5

    ink, blue, red = "#192f40", "#22648b", "#af3c20"
    fig, (fold, peak) = plt.subplots(2, 1, figsize=(8, 6), layout="constrained")
    for ax in (fold, peak):
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#dde4ea")
        ax.spines[["right", "top", "left"]].set_visible(False)
        ax.spines["bottom"].set_color("#98a8b5")
        ax.tick_params(colors=ink, length=0, pad=6)
    fold.scatter(phase[~mask], -y[~mask], s=9, alpha=0.45, color=blue, lw=0)
    fold.scatter(phase[mask], -y[mask], s=22, color=red, lw=0, label=f"{mask.sum()} in window")
    fold.invert_yaxis()
    fold.set(xlim=(-0.5, 0.5), ylabel="Aligned magnitude", xlabel="Orbital phase")
    fold.set_title("ZTF J1637+4917  /  First year of photometry", loc="left", color=ink)
    fold.legend(frameon=False, loc="lower left")
    offsets = (frequencies - 1 / record["published_days"]) / step
    peak.axvline(0, color=ink, ls="--", label="Published frequency")
    peak.plot(offsets, fits.power, ".-", color=blue, lw=1.5, ms=10)
    top = fits.power == fits.power.max()
    peak.scatter(offsets[top], fits.power[top], s=44, color=red, zorder=3)
    peak.set(xlabel="Frequency offset from Table 1 (grid steps)", ylabel="BLS power")
    peak.set_title("Two adjacent trials share the maximum", loc="left", color=ink)
    peak.legend(frameon=False, loc="lower left")
    fig.savefig(HERE / "j1637.png", dpi=160)


if __name__ == "__main__":
    main()
