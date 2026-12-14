"""Count complete state changes with and without a guard. No pass threshold or retries."""

import gc
import hashlib
import json
import os
import resource
import sys
import time
from collections import Counter
from pathlib import Path

from rastropy import _native
from rastropy import _timeseries_scope as scope

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tests"))
from test_guard_ambient import admitted_owner, runtime  # noqa: E402

ROLES = ("immediate", "loop", "default_guard", "yield")
ROUNDS = 4096


def switches():
    usage = resource.getrusage(resource.RUSAGE_THREAD)
    return usage.ru_nvcsw, usage.ru_nivcsw


def measure(prepared, owner):
    capture = _native._pnm_capture_state
    restore = _native._pnm_restore_state
    key = _native._pnm_state_key
    expected = key(prepared)
    assert len(expected) == 46 and expected[22:26] != bytes(4) and not gc.isenabled()
    results = Counter()
    for i in range(ROUNDS):
        for j in range(len(ROLES)):
            role = ROLES[(i + j) % len(ROLES)]
            # Read scheduler counters outside the two state captures.
            v0, iv0 = switches()
            restore(prepared)
            before = capture()
            if role == "default_guard":
                assert scope._EXPECTED_GUARDS(owner) is True
            elif role == "loop":
                for _ in range(4096):
                    pass
            elif role == "yield":
                time.sleep(0)
            after = capture()
            v1, iv1 = switches()
            assert v0 <= v1 and iv0 <= iv1
            a, b = key(before), key(after)
            offsets = tuple(k for k, (x, y) in enumerate(zip(a, b, strict=True)) if x != y)
            results[role, a == expected, v1 > v0, iv1 > iv0, offsets] += 1
    assert all(sum(n for k, n in results.items() if k[0] == r) == ROUNDS for r in ROLES)
    return [
        dict(
            role=role,
            initial_match=initial,
            voluntary_switch=voluntary,
            involuntary_switch=involuntary,
            changed_offsets=offsets,
            count=total,
        )
        for (role, initial, voluntary, involuntary, offsets), total in sorted(results.items())
    ]


def main():
    if not __debug__ or not _native._pnm_state_supported() or len(os.sched_getaffinity(0)) != 1:
        raise RuntimeError("Use enabled assertions on the supported ABI, pinned to one CPU")
    fixture = runtime.__wrapped__()
    try:
        seed, _, _ = next(fixture)
        prepared = seed()
        with admitted_owner("default") as owner:
            start = owner.snapshot()
            results = measure(prepared, owner)
            assert owner.snapshot() == start
    finally:
        fixture.close()
    print(
        json.dumps(
            dict(
                trials_per_condition=ROUNDS,
                native=hashlib.sha256(Path(_native.__file__).read_bytes()).hexdigest(),
                python=sys.version.split()[0],
                cpu=next(iter(os.sched_getaffinity(0))),
                counts=results,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
