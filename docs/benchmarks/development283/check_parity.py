"""Verify the two stock populations, trial changes and independent checks offline."""

import math
from collections import Counter
from pathlib import Path

from report import HERE as PREVIOUS
from report import VERSIONS, read, require, sha

from benchmarks import transit_survey as survey

HERE = Path(__file__).resolve().parent
NATIVE = "b44b14a7f080d3507511edfc641e440e967baf5ae7ba1e41317e14005cc4c4c9"
PROBE = "9019b0c1464f9bc511fb63a5f602e19e066ca3c4fcc0ef1c75c066ba8e251657"
ROUNDING = "abf94a564e88abfe03062e2d1d8e05793fab172e6c8bac3c3d68b7accbee3c3f"
EPOCHS = "6db1bbc0474c85af134c64df46c6ec13d9c105331b434a0526f5aa4bb5722cef"


def real_inputs():
    stock = read(HERE / "stock.json")
    candidate = read(HERE / "current.json")
    require(stock.items() <= candidate.items(), "upstream mismatch")
    require(
        len(stock["outcomes"]) == 56
        and set(stock["outcomes"].values()) == {"passed"}
        and stock["version"] == VERSIONS[1]
        and stock["sha256"] == "51d5819660a5784c5b0c97f772f062483b32c3361b2217b153791617a10e323d"
        and candidate["native_sha256"] == NATIVE
        and candidate["scope"] == dict(accepted=17, declined=28, restored=True)
        and candidate["dispatch"]
        == [
            ["BoxLeastSquares.power", "astropy", "reference BLS", 28],
            ["BoxLeastSquares.power", "rust", "fast likelihood grid", 14],
            ["BoxLeastSquares.power", "rust", "fast snr grid", 3],
        ],
        "upstream results",
    )
    for name in ("kepler-real.json", "ztf-real.json"):
        data = read(HERE / name)
        earlier = read(PREVIOUS / name)
        require(data == dict(earlier, native=NATIVE), "changed real input or result")
        require(data["driver"] == sha(PREVIOUS / "real.py"), "real driver")


def check():
    real_inputs()
    for name, expected in [("stock_probe", PROBE), ("rounding", ROUNDING), ("epochs", EPOCHS)]:
        require(sha(HERE / f"{name}.json") == expected, name)
    probe = read(HERE / "stock_probe.json")["stock_probe"]
    repeat = read(HERE / "rounding.json")["rounding"]
    epochs = read(HERE / "epochs.json")
    require(probe["driver"] == sha(HERE / "stock_probe.py"), "stock driver")
    require(probe["versions"] == VERSIONS, "versions")
    require(probe["reference"] == read(HERE / "ztf-real.json")["kernel"], "reference")
    require(probe["survey"] == sha(Path(survey.__file__)), "survey")
    require(epochs["driver"] == sha(HERE / "epochs.py") and epochs["native"] == NATIVE, "replay")
    require(repeat == dict(probe, host=repeat["host"], rounding=repeat["rounding"]), "repeat")
    rows = probe["rows"]
    require(rows["default"]["power"]["current"] == "X86_V4", "ordinary power")
    for name in ("limited", "replay"):
        require(rows[name]["power"]["current"] == "baseline(X86_V2)", "restricted power")
    for label, path in (
        ("default", HERE / "ztf.json"),
        ("limited", PREVIOUS / "measurements.json"),
    ):
        for tier, samples in read(path)["ztf"]["series"].items():
            row = samples[0]
            obs = rows[label]["observations"][tier]
            require(obs == dict(input=row["input"], **row["output"]), "wrong survey population")
            require(obs["peaks"] == rows["default"]["observations"][tier]["peaks"], "peak")
    require(rows["default"]["observations"] == rows["replay"]["observations"], "frozen flux")
    require(all(r[1:] == [0, 0] for r in probe["differences"]["replay"].values()), "changed field")
    stats = probe["differences"]["limited"]
    changes = repeat["rounding"]["changes"]
    require(Counter(r[1] for r in changes) == {"flux": 240, "error": 200}, "changes")
    require(len({tuple(r[:3]) for r in changes}) == 440, "duplicate offset")
    for name, count in (("flux", 240), ("error", 200), ("out_model", 688), ("out_mask", 0)):
        require(stats[name][:2] == [4144, count], name)
    require(stats["out_transit_time"][:2] == [65536, 4], "epochs")
    trials = epochs["trials"]
    require(len(trials) == 4, "trial count")
    for disputed, trial in zip(repeat["rounding"]["epochs"], trials, strict=True):
        i, index, new, old = disputed
        require(i == 24 and index == trial["trial"], "trial identity")
        require(trial["source"] == 247204400004093, "source")
        a, b = trial["default"], trial["limited"]
        require(a["epoch"] == new and b["epoch"] == old and new != old, "epoch")
        require(a["visits"] == b["visits"] and len(a["visits"]) == 2, "membership")
        require((a["start"] == 0) != (b["start"] == 0), "wrap")
        for win in (a, b):
            gap = (win["score"] - win["other_score"]) / math.ulp(win["score"])
            require(2 <= gap == win["gap_ulps"] <= 8, "score gap")


if __name__ == "__main__":
    check()
    print("Verified 56 upstream tests, real inputs, two stock populations and four phase changes")
