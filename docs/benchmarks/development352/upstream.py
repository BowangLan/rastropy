"""Use the archived installed-suite observer with mapping retention enabled."""

import json
import sys
from pathlib import Path
from unittest.mock import patch

from docs.benchmarks.development275.schedule import require
from docs.benchmarks.development285 import upstream


def main(role, folder):
    folder.mkdir(exist_ok=True, parents=True)
    if role == "stock":
        upstream.run("stock", folder / "stock.json")
    elif role == "compare":
        expected = json.loads((folder / "stock.json").read_bytes())
        actual = json.loads((folder / "current.json").read_bytes())
        counters = actual.pop("scope")
        require(actual == expected, "stock/scoped outcomes, versions or warnings")
        require(actual["counts"]["passed"] > 0 and actual["exit_code"] == 0, "empty or failed")
        require(counters["restored"] and counters["retained_bytes"] == 0, "teardown")
        print(json.dumps(dict(**actual, scope=counters), sort_keys=True))
    else:
        import rastropy

        require(role == "current", "unknown role")
        from reproject.interpolation import _high_level

        original = _high_level._reproject_full
        ctx = rastropy.accelerate_pixel_mappings(
            reproject=True, max_bytes=256 * 2**20, workers=1, bounded_roundtrip=True
        )
        path = folder / "current.json"
        # Only the scope factory used by this observer changes.
        with patch.object(rastropy, "reuse_pixel_mappings", return_value=ctx):
            try:
                upstream.run("scoped", path)
            except SystemExit as exc:
                require(exc.code == 0, "pytest failed")
        require(
            ctx.restored and original is _high_level._reproject_full and ctx.retained_bytes == 0,
            "scope restoration",
        )
        actual = json.loads(path.read_bytes())
        actual["scope"].update(
            grid_samples=ctx.grid_samples,
            sampled=ctx.sampled,
            projected=ctx.projected,
            bounded=ctx.bounded_pixels,
        )
        path.write_text(json.dumps(actual, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))
