"""Verify source identities from a measured commit and resample complete paired rounds."""

import hashlib
import re
import subprocess

import numpy as np

from docs.benchmarks.development275.schedule import ROOT, require


def git_sources(revision, inputs, package):
    """Read a frozen tree, allowing the current checkout to contain subsequent changes."""
    require(re.fullmatch(r"[0-9a-f]{40}", revision), "revision")
    files = subprocess.check_output(
        ["git", "ls-tree", "--name-only", "-r", revision, "rust/src", "src/rastropy"],
        cwd=ROOT,
        text=True,
    ).splitlines()
    expected = [name for name in files if name.endswith((".py", ".rs"))]
    require(expected == list(package), "package source list")
    names = (*inputs, *package)
    require(len(set(names)) == len(names), "duplicate inputs")
    require(all(re.fullmatch(r"[A-Za-z0-9._/-]+", p) for p in names), "source paths")
    output = subprocess.check_output(
        ["git", "cat-file", "--batch"],
        cwd=ROOT,
        input="".join(f"{revision}:{p}\n" for p in names).encode(),
    )
    pos = 0
    hashes = {}
    for name in names:
        end = output.index(b"\n", pos)
        _, kind, size = output[pos:end].split()
        require(kind == b"blob", name)
        pos = end + 1
        hashes[name] = hashlib.sha256(output[pos : pos + int(size)]).hexdigest()
        pos += int(size)
        require(output[pos : pos + 1] == b"\n", "truncated source")
        pos += 1
    require(pos == len(output), "trailing bytes")
    return hashes


def estimate(values, indices):
    sample = np.median(values[indices], axis=1)
    low, high = np.percentile(sample, [2.5, 97.5], method="linear")
    return tuple(map(float, (np.median(values), low, high)))


def qualify(speed, controls):
    require(len(controls) >= 2, "need matched controls")
    if not all(lo >= 0.95 and hi <= 1.05 for _, lo, hi in controls):
        return "Withheld"
    mid, lo, hi = speed
    if mid > 1.05 and lo > 1:
        return "Faster"
    if mid < 0.95 and hi < 1:
        return "Slower"
    return "Inconclusive"


def paired(rounds, seed, arms, clock, divisor=1e9):
    """Compare two methods with an independent repeat of each, excluding warm-ups."""
    a, ac, b, bc = arms
    values = {k: np.array([r[k][clock] for r in rounds], dtype=np.int64) for k in arms}
    n = len(rounds)
    require(n > 1 and all(np.all(v > 0) for v in values.values()), "positive samples")
    idx = np.random.default_rng(seed).integers(n, size=(10000, n))
    controls = {k: estimate(values[k] / values[c], idx) for k, c in ((a, ac), (b, bc))}
    ratio = estimate(values[a] / values[b], idx)
    status = qualify(ratio, controls.values())
    return {
        "median": {k: float(np.median(v)) / divisor for k, v in values.items()},
        "checks": controls,
        "ratio": ratio,
        "saving": estimate((values[a] - values[b]) / divisor, idx),
        "decision": status,
        "hundred": status == "Faster" and ratio[1] >= 100,
    }
