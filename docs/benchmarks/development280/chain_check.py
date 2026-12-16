"""Independent scalar recomputation using only Python's standard library."""

import hashlib
import json
import math
import struct
import sys
from pathlib import Path

from design import CASES, DESI, DRAWS, N, require, sha


def summary(triples):
    weight = 0
    values = []
    matter = hashlib.sha256()
    critical = hashlib.sha256()
    inputs = hashlib.sha256()
    for count, h, omega in triples:
        require(count.is_integer() and count > 0, "positive sample weight")
        weight += int(count)
        rho = 3 * (h * h) / (8 * math.pi * 6.67430e-11) * float.fromhex("0x1.76bf41375a757p-140")
        critical.update(struct.pack("<d", rho))
        matter.update(struct.pack("<d", omega * rho))
        inputs.update(struct.pack("<ddd", count, h, omega))
        values.append((omega * rho, int(count)))
    values.sort(key=lambda x: x[0])
    quantiles = []
    for fraction in (0.16, 0.5, 0.84):
        current = 0
        for value, count in values:
            current += count
            if current >= weight * fraction:
                quantiles.append(value.hex())
                break
    return dict(
        weight=weight,
        draws=len(values),
        inputs=inputs.hexdigest(),
        critical=critical.hexdigest(),
        matter=matter.hexdigest(),
        quantiles=quantiles,
    )


def recompute(path):
    require(sha(path) == DESI, "raw file")
    with path.open("rb") as f:
        header = f.readline().split()
        indices = (0, 4, 26)
        require(
            header[0] == b"#" and [header[i + 1] for i in indices] == [b"weight", b"H0", b"omegam"],
            "DESI fields",
        )
        triples = []
        for line in f:
            row = line.split()
            require(len(row) == len(header) - 1, "row length")
            triples.append(tuple(float(row[i]) for i in indices))
    require(len(triples) == N and sha(path) == DESI, "input consistency")
    cases = {**CASES["desi"], **CASES["all"]}
    results = {key: summary(triples[:n]) for key, n in cases.items()}
    require(results["complete"]["inputs"] == DRAWS, "parsed input bytes")
    return results


if __name__ == "__main__":
    print(json.dumps(recompute(Path(sys.argv[1])), indent=2, sort_keys=True))
