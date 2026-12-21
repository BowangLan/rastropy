"""Review previously fitted WISE histories in small batches, preserving visit order."""

import argparse
from pathlib import Path

import numpy as np
from astropy.stats import bayesian_blocks

from examples import infrared_search as survey
from examples import wise_batch as batch
from examples import wise_history as original


def _chunks(v, histories):
    """Yield complete prefixes. A tile may end between two decisions on one source."""
    stream = iter(histories)
    offsets = v.offsets.tolist()
    tile = []
    for i, (a, b) in enumerate(zip(offsets[:-1], offsets[1:], strict=True)):
        for j in range(a + 2, b):
            record = next(stream, None)
            if record is None or record[:3] != (i, a, j):
                raise ValueError("missing or misplaced history")
            tile.append((i, a, j, record[3]))
            if len(tile) == batch.CHUNK:
                yield tile
                tile = []
    if any(True for _ in stream):
        raise ValueError("extra history")
    if tile:
        yield tile


def _gather(v, tile):
    sizes = np.fromiter((j - a for _, a, j, _ in tile), dtype=np.int64)
    starts = np.fromiter((a for _, a, _, _ in tile), dtype=np.int64)
    offsets = np.empty(len(tile) + 1, dtype=np.int64)
    offsets[0] = 0
    np.cumsum(sizes, out=offsets[1:])
    # Position offsets[h] + k in row h gathers the original index starts[h] + k.
    index = np.arange(offsets[-1]) + np.repeat(starts - offsets[:-1], sizes)
    return survey.Visits(
        np.array([v.parents[i] for i, *_ in tile]),
        offsets,
        v.times[index],
        np.take(v.flux, index, axis=1),
        np.take(v.errors, index, axis=1),
        v.counts[index],
    )


def _check(v):
    if any(type(x) is not np.ndarray for x in v):
        raise ValueError("expected plain WISE arrays")
    original.check(v)
    if len(v.times) and any(x.strides[-1] != 8 for x in (v.times, v.flux, v.errors)):
        raise ValueError("expected contiguous visits in each band")
    if np.any(np.diff(v.offsets) > 64):
        raise ValueError("expected at most 64 visits per WISE source")
    for values in (v.flux, v.errors):
        if np.any((values < 1e-12) | (values > 1e12)):
            raise ValueError("expected WISE fluxes and errors in [1e-12, 1e12]")


def compare(v, histories):
    """As in wise_history.compare, requiring one ordered pair of fits per decision.

    Inputs are short WISE curves with contiguous rows. The fits must cover
    every prefix of length 2 through n - 1, in source and then visit order.
    Each history ends before the observation that is being classified.
    """
    _check(v)
    bases, updates = [], []
    for tile in _chunks(v, histories):
        packed = _gather(v, tile)
        limits = packed.offsets.tolist()
        times = packed.times.tolist()
        edges = [pair for _, _, _, pair in tile]
        first, second = (batch._baselines(packed, edges, limits, times, k) for k in (0, 1))
        for (i, a, j, _), w1, w2 in zip(tile, first, second, strict=True):
            bases.append((w1, w2))
            updates.append(
                original.Update(
                    int(v.parents[i]),
                    j - a,
                    float(v.times[j]),
                    original.bright(v.flux[0, j], v.errors[0, j], w1),
                    original.bright(v.flux[1, j], v.errors[1, j], w2),
                )
            )
    return bases, updates


def run(visits, output, blocks=bayesian_blocks):
    _check(visits)
    histories = original.fit(visits, blocks)
    _, updates = compare(visits, histories)
    original.save(output, updates)
    return len(updates), sum(u.alert for u in updates), len({u.parent for u in updates if u.alert})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rust", action="store_true", help="Use Rastropy for Bayesian Blocks")
    parser.add_argument("output", type=Path, help="New CSV with all decisions")
    args = parser.parse_args()
    from docs.benchmarks.infrared_alerts.search import visits

    blocks = bayesian_blocks
    if args.rust:
        from rastropy.stats import bayesian_blocks as blocks
    n, alerts, sources = run(visits(), args.output, blocks)
    print(f"{n:,} updates, {alerts:,} alerts on {sources:,} sources")


if __name__ == "__main__":
    main()
