"""Try single-byte mutations in structural, passive and Hubble image metadata."""

from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import rastropy as rt
from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development370.screen import BLOCK, IMAGE, PRIMARY, VALUES
from docs.benchmarks.development372.screen import DQ, NAMED
from docs.benchmarks.development373.screen import BODY, HUBBLE, SENSOR, STANDALONE
from docs.benchmarks.development374.observations import compare
from rastropy import _native

LAYOUTS = (
    ("primary", SENSOR, 0, BODY),
    ("empty", NAMED, 0, IMAGE + BODY),
    ("standalone", STANDALONE, 0, BODY),
    ("extension", IMAGE, 1, BODY),
    ("hubble", HUBBLE, 1, BODY),
    ("quality", DQ, 1, BODY),
)


def probe(path):
    totals = Counter()
    for key, original, index, suffix in LAYOUTS:
        end = next(i for i in range(0, BLOCK, 80) if original[i : i + 8] == b"END     ")
        entry = bytearray(original)
        prefix = PRIMARY if index else b""
        n = 0
        for i in (*range(end + 80), end + 80, BLOCK - 1):
            for value in VALUES:
                entry[i] = value
                plan = _native.fits_delayed_image(bytes(entry), len(entry) + len(suffix), not index)
                if plan is None:
                    totals["declined"] += 1
                    continue
                path.write_bytes(prefix + entry + suffix)
                with rt.capture_dispatch() as hits:
                    result, _ = compare(path, rt.accelerate_fits_open, index=index, access="full")
                context = (key, i, value)
                require(result[0] == "ok", context)
                kind = "image" if index else "primary"
                require(hits["fits.open", "rust", kind] == 1, context)
                n += 1
            entry[i] = original[i]
        require(n > 0, key)
        totals[key] = n
        print(key, n, flush=True)
    return totals


if __name__ == "__main__":
    with TemporaryDirectory() as d:
        results = probe(Path(d) / "image.fits")
    print(sum(results.values()), "position and byte pairs", dict(results))
