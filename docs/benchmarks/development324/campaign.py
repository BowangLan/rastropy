"""Five-way ZTF comparison using the unchanged decimal-position worker."""

import hashlib
import json
import os
import random
import subprocess
import sys
import tempfile
from pathlib import Path

from docs.benchmarks.development275.schedule import ROOT, host, require, sha

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "development323"
sys.path.insert(0, str(BASE))
from measure import INPUT, TEXT, TIERS, prepare, validate  # noqa: E402

PRIOR = "1dc442a798b26817f370bb1b00c931adf617a2bf"
ARMS = ("stock", "control", "previous", "current", "numeric")
ROUNDS = {"medium": 20, "large": 10, "super": 10}
SEED = 3242026
KERNEL = (
    "rust/src/angle_parse.rs",
    "rust/src/lib.rs",
    "src/rastropy/_coordinate_text.py",
    "src/rastropy/_angle_scope.py",
    "uv.lock",
    "Cargo.lock",
)
FILES = (
    BASE / "worker.py",
    BASE / "measure.py",
    HERE / "campaign.py",
    HERE / "METHOD.md",
    ROOT / ".github/workflows/ztf-sequences.yml",
)


def schedule(tier):
    """Each arm occupies every slot and follows every other arm twice per block."""
    rng = random.Random(SEED)
    arms = list(ARMS)
    orders = [arms.copy()]
    for _ in range(ROUNDS[tier] // 10):
        rng.shuffle(arms)
        rows = [[arms[(j + i) % 5] for i in (0, 1, 4, 2, 3)] for j in range(5)]
        block = rows + [r[::-1] for r in rows]
        rng.shuffle(block)
        orders.extend(block)
    return orders


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def sources(previous):
    return dict(
        inputs={str(p.relative_to(ROOT)): sha(p) for p in FILES},
        previous={p: sha(previous / p) for p in KERNEL},
        current={p: sha(ROOT / p) for p in KERNEL},
    )


def binary(root):
    (path,) = (root / "src/rastropy").glob("_native*.so")
    return sha(path)


def check(row, stock, arm, binaries, warm):
    role = "current" if arm == "previous" else arm
    validate(row, stock, role, binaries.get(arm), warm)
    if arm in binaries:
        require(row["binary"] == binaries[arm], "wrong native module")


def visit(lines, tier, work, arm, previous, warm):
    dest = work / "out.txt"
    root = previous if arm == "previous" else ROOT
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(root / "src"), str(ROOT)]))
    cmd = [
        sys.executable,
        "-sB",
        str(BASE / "worker.py"),
        str(lines),
        tier,
        "current" if arm == "previous" else arm,
        str(dest),
        "warm" if warm else "timed",
    ]
    row = json.loads(subprocess.check_output(cmd, env=env, cwd=work))
    require(sha(dest) == row["observed"]["file"] and sha(lines) == TEXT[tier], "input or output")
    dest.unlink()
    return row


def run(path, tier, previous, output):
    require(digest(path) == INPUT, "input SHA-256")
    binaries = dict(previous=binary(previous), current=binary(ROOT))
    require(len(set(binaries.values())) == 2, "independent binaries")
    doc = dict(
        host=host(),
        run=os.getenv("GITHUB_RUN_ID"),
        tier=tier,
        prior=PRIOR,
        inputs=dict(parquet=INPUT, text=TEXT[tier]),
        binaries=binaries,
        sources=sources(previous),
        records=[],
    )
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        lines = work / "targets.txt"
        # Parquet preparation in its own process prevents a large launcher RSS floor.
        subprocess.run(
            [sys.executable, "-sB", __file__, "prepare", str(path), tier, str(lines)], check=True
        )
        stock = None
        for i, order in enumerate(schedule(tier)):
            arms = {}
            for arm in order:
                row = visit(lines, tier, work, arm, previous, i == 0)
                if stock is None:
                    stock = row
                check(row, stock, arm, binaries, i == 0)
                arms[arm] = row
            doc["records"].append(dict(order=order, arms=arms))
            output.write_text(json.dumps(doc, separators=(",", ":"), allow_nan=False) + "\n")
            print(tier, TIERS[tier][0], i, order, flush=True)
    require(
        doc["sources"] == sources(previous)
        and digest(path) == INPUT
        and binaries == dict(previous=binary(previous), current=binary(ROOT)),
        "source drift",
    )


if __name__ == "__main__":
    if sys.argv[1] == "prepare":
        prepare(Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4]))
    else:
        run(
            Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3]).resolve(), Path(sys.argv[4])
        )
