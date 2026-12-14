"""Diagnostic only. Compare the saved x87 metadata around a pipeline guard and controls.

Run this after measurements. There is no pass threshold, retry, or correction
to any prior failure. Report offsets and counts, never process addresses.
"""

import gc
import hashlib
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

from rastropy import _native
from rastropy import _timeseries_scope as p

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tests"))
from test_guard_ambient import admitted_owner, runtime  # noqa: E402

ROLES = ("immediate", "loop", "guard", "yield")
ROUNDS = 2048


def main():
    assert _native._pnm_state_supported()
    assert len(os.sched_getaffinity(0)) == 1
    # Use the exact installed-wheel test's genuine nonzero initial state.
    fixture = runtime.__wrapped__()
    seed, _, _ = next(fixture)
    try:
        prepared = seed()
        capture = _native._pnm_capture_state
        restore = _native._pnm_restore_state
        key = _native._pnm_state_key
        expected = key(prepared)
        assert expected[22:26] != bytes(4) and not gc.isenabled()
        diffs = {r: Counter() for r in ROLES}
        initial = Counter()
        with admitted_owner("pipeline") as owner:
            start = owner.snapshot()
            for i in range(ROUNDS):
                for j in range(len(ROLES)):
                    role = ROLES[(i + j) % len(ROLES)]
                    restore(prepared)
                    before = capture()
                    if role == "guard":
                        assert p._EXPECTED_GUARDS(owner) is True
                    elif role == "loop":
                        # Spend time in the interpreter without calling the guard.
                        for _ in range(4096):
                            pass
                    elif role == "yield":
                        time.sleep(0)
                    after = capture()
                    a, b = key(before), key(after)
                    if a != expected:
                        initial[role] += 1
                    offsets = [str(j) for j, (x, y) in enumerate(zip(a, b, strict=True)) if x != y]
                    diffs[role][",".join(offsets) or "same"] += 1
            assert owner.snapshot() == start
    finally:
        fixture.close()
    assert all(sum(counts.values()) == ROUNDS for counts in diffs.values())
    print(
        json.dumps(
            dict(
                trials_per_condition=ROUNDS,
                native=hashlib.sha256(Path(_native.__file__).read_bytes()).hexdigest(),
                python=sys.version.split()[0],
                cpu=next(iter(os.sched_getaffinity(0))),
                different_before=initial,
                changed_byte_offsets=diffs,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
