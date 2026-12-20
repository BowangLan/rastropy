"""Recompute stock Astropy limits on a second host using exactly the frozen input data."""

import json
import platform
import sys
import warnings
from pathlib import Path

import astropy
import numpy as np
import PIL

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development309.run import canonical, digest
from docs.benchmarks.development375.oracle import prepare
from docs.benchmarks.development375.study import VERSIONS
from docs.benchmarks.development375.tasks import HERE, MEMORY, SHEETS, TASKS
from docs.benchmarks.development375.verify import read


def compare(answers):
    require(set(answers) == set(TASKS), "task set")
    changed = []
    identical = []
    for tier in TASKS:
        other = answers[tier]
        host = read(tier)["answer"]
        require(set(host) == set(other), "result fields")
        if tier in SHEETS:
            require(host["png"] == other["png"], "pixels or PNG bytes")
            cuts = answers[SHEETS[tier]]["cuts"]
            require(
                other["cuts"] == (cuts if TASKS[tier].each else cuts * len(TASKS[tier].paths)),
                "same cuts in the complete job",
            )
        if canonical(host) == canonical(other):
            identical.append(tier)
        if tier in MEMORY:
            for i, (a, b) in enumerate(zip(host["cuts"], other["cuts"], strict=True)):
                for k, (left, right) in enumerate(zip(a, b, strict=True)):
                    if left == right:
                        continue
                    require(
                        left["dtype"] == right["dtype"] == "<f8"
                        and left["type"] == right["type"] == "float64",
                        "return type",
                    )

                    def bits(v):
                        raw = bytes.fromhex(v["bits"])
                        require(raw == np.asarray(v["value"], dtype="<f8").tobytes(), "value")
                        require(np.isfinite(v["value"]) and v["value"] > 0, "positive limits")
                        return int.from_bytes(raw, "little")

                    changed.append(
                        dict(
                            task=tier,
                            range_index=i,
                            endpoint=("lower", "upper")[k],
                            hosted=left,
                            local=right,
                            ulps=abs(bits(left) - bits(right)),
                        )
                    )
    return dict(identical=identical, differences=changed)


def main(folder):
    versions = [astropy.__version__, np.__version__, PIL.__version__]
    require(versions == VERSIONS and platform.python_version() == "3.12.16", "stack")
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        samples, answers = prepare(folder, False)
    require(samples == json.loads((HERE / "reference.json").read_bytes()), "same pixels and ranks")
    result = compare(answers)
    result.update(
        local_model=next(
            s.partition(":")[2].strip()
            for s in Path("/proc/cpuinfo").read_text().splitlines()
            if s.startswith("model name")
        ),
        python=platform.python_version(),
        versions=versions,
        hosted_model=read("horse")["host"]["model"],
        stock_digest=digest(canonical(answers)),
        pixels_digest=digest(canonical(samples)),
    )
    print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
