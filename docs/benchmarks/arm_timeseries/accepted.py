"""Require the intended ARM64 routes in addition to the frozen same-host comparisons."""

import json
from pathlib import Path

from rastropy import _native, _profile


def accepted(doc):
    def require(ok, reason):
        if not ok:
            raise ValueError(reason)

    expected = {"arm64": "aarch64-apple-darwin", "aarch64": "aarch64-unknown-linux-gnu"}
    require(doc["machine"] in expected, "runner architecture")
    require(doc["build"]["target"] == expected[doc["machine"]], "wheel architecture")
    require(doc["build"]["profile"] == "release", "release build")
    require(not doc["warnings"], "unexpected warning")
    require(len(doc["curves"]) == 27 and len(doc["grids"]) == 48, "case count")
    native_blocks = native_grids = 0
    for row in doc["curves"]:
        native = row["mode"] != "events" or row["n"] >= 32
        events = row["direct_route"]
        require(len(events) == 1 and events == row["scope_route"], "Bayesian Blocks scope")
        name, backend, _, n = events[0]
        require(name == "stats.bayesian_blocks" and n == 1, "call count")
        require(backend == ("rust" if native else "astropy"), "Blocks backend")
        require(row["matched"] and row["direct"] == row["scope"] == row["stock"], "boundaries")
        native_blocks += native
    for i, row in enumerate(doc["grids"]):
        native = i not in (0, 24)
        require(row["case"] == i and row["trials"] == 67, "grid")
        require((row["missing"] == 0) == native, "no-fit")
        require((row["accepted"], row["declined"]) == (int(native), int(not native)), "scope")
        require(len(row["route"]) == 1, "grid dispatch")
        name, backend, _, n = row["route"][0]
        require(name == "BoxLeastSquares.power" and n == 1, "grid count")
        require(backend == ("rust" if native else "astropy"), "BLS backend")
        require(row["matched"] and not row["different"], "fitted fields")
        require(row["same_index"] and row["same_mask"], "winning windows")
        native_grids += native
    require((native_blocks, native_grids) == (24, 46), "native counts")


if __name__ == "__main__":
    if not _native.arm_timeseries_fp_supported() or _native.short_stack_fp_supported():
        raise ValueError("wrong floating-point controls")
    if any(_profile._environment()["issues"].values()):
        raise ValueError("unexpected doctor diagnostic")
    accepted(json.loads(Path("probe.json").read_bytes()))
    print("24 native Blocks calls per interface, 46 native BLS grids, all exact on this host")
