"""Finite checks of the tile and rank recurrences in PROOF.md, without image data."""

import json


def require(condition):
    if not condition:
        raise AssertionError("spatial rank invariant failed")


def windows(size, rows, cols):
    halo = size - 1
    pitch = cols + halo
    # Give every padded position its own bit. A permutation to sorted-rank
    # labels commutes with both symmetric difference and union.
    require(1 <= pitch * (rows + halo) <= 1024)
    strips = [sum(1 << (y * pitch + x) for y in range(size)) for x in range(pitch)]
    row = (1 << size) - 1
    origin = sum(row << (i * pitch) for i in range(size))
    for y in range(rows):
        if y:
            leave = (y - 1) * pitch
            enter = leave + size * pitch
            for x in range(pitch):
                strips[x] ^= (1 << (leave + x)) | (1 << (enter + x))
        current = 0
        for column in strips[:size]:
            current ^= column
        for x in range(cols):
            if x:
                current ^= strips[x - 1] ^ strips[x + halo]
            expected = origin << (y * pitch + x)
            require(current == expected and current.bit_count() == size * size)
    return rows * cols


def branches():
    # Model the rank of a chosen set bit in an arbitrary binary split.
    # For a block of 2m bits, the two populations are each in [0,m].
    cases = 0
    for m in (32, 16, 8, 4, 2, 1):
        for low in range(m + 1):
            for high in range(m + 1):
                for k in range(low + high):
                    right = k >= low
                    residual = k - low if right else k
                    require(0 <= residual < (high if right else low))
                    require(residual + (low if right else 0) == k)
                    cases += 1
    # Each word has 0..64 bits and the initial rank is at most 112.
    scans = 0
    for pop in range(65):
        for k in range(113):
            if k < pop:
                require(0 <= k < 64)
            else:
                require(0 <= k - pop <= k)
            scans += 1
    return cases, scans


def check():
    geometries = positions = 0
    for side in range(3, 16, 2):
        for rows in range(1, 34 - side):
            for cols in range(1, 34 - side):
                positions += windows(side, rows, cols)
                geometries += 1

    reflected = 0
    # At most seven pixels of halo. For n >= 7 a single reflection
    # always suffices. Smaller n can wrap several times.
    for n in range(1, 8):
        for i in range(-7, n + 7):
            j = i
            while not 0 <= j < n:
                j = -1 - j if j < 0 else 2 * n - 1 - j
            phase = i % (2 * n)
            require(j == min(phase, 2 * n - 1 - phase))
            reflected += 1
    splits, scans = branches()
    return dict(
        tile_geometries=geometries,
        windows=positions,
        binary_splits=splits,
        word_scans=scans,
        short_axis_indices=reflected,
    )


if __name__ == "__main__":
    print(json.dumps(check(), sort_keys=True))
