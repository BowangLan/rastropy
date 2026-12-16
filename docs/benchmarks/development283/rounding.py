"""Record integer changes to positive photometry and the affected trial indices."""

import json
import sys
from pathlib import Path

import numpy as np


def changes(folder):
    fields = ("flux", "error")
    rows = []
    affected = []
    with np.load(folder / "default.npz") as new, np.load(folder / "limited.npz") as old:
        for i in range(32):
            for field in fields:
                key = f"{field}{i}"
                a, b = new[key], old[key]
                if not (np.all(a > 0) and np.all(b > 0)):
                    raise ValueError("expected positive photometry")
                diff = a.view("i8") - b.view("i8")
                rows.extend([i, field, int(k), int(diff[k])] for k in np.flatnonzero(diff))
            key = f"out_transit_time{i}"
            for k in np.flatnonzero(new[key] != old[key]):
                affected.append([i, int(k), float(new[key][k]), float(old[key][k])])
    return dict(changes=rows, epochs=affected)


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    path = folder / "stock_probe.json"
    data = json.loads(path.read_bytes())
    data["rounding"] = changes(folder)
    path.with_name("rounding.json").write_text(json.dumps(data, allow_nan=False))
