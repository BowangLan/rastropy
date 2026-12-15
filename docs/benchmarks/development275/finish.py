"""Complete exactly the last two workers after the three-hour command interruption."""

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from measure import DIAGNOSTIC, NOTEBOOK, ORDER, WORKER, check_meta, validate
from schedule import HERE, ROOT, host, require, sha


def finish(folder):
    out = folder / "jobs"
    meta = json.loads((out / "plan.json").read_text())
    require(meta == json.loads((HERE / "plan.json").read_text()), "published plan")
    check_meta(meta)
    current = host()
    start = meta["host"]["revision"]
    print("Continuing at", current["revision"], "from", start, flush=True)
    current["revision"] = start
    require(current == meta["host"], "runtime")
    subprocess.run(
        [
            "git",
            "diff",
            "--exit-code",
            start,
            "--",
            "src",
            "rust",
            "Cargo.lock",
            "Cargo.toml",
            "pyproject.toml",
            str(HERE / "consumer"),
        ],
        cwd=ROOT,
        check=True,
    )
    notebook = folder / "lens.ipynb"
    wheel = (folder / "final").resolve()
    (binary,) = (wheel / "rastropy").glob("_native*.so")
    require(sha(notebook) == NOTEBOOK and sha(binary) == meta["binary"], "source")
    for file in (ROOT / "src/rastropy").rglob("*.py"):
        require(sha(file) == sha(wheel / file.relative_to(ROOT / "src")), "wheel source")
    order = [arm for row in ORDER for arm in row]
    names = [f"{i:02}-{arm}" for i, arm in enumerate(order)]
    require(names[22:] == ["22-stock", "23-density"], "scheduled suffix")
    require(
        {p.name for p in out.iterdir()}
        == {"plan.json"} | {a + ext for a in names[:22] for ext in (".json", ".log")},
        "complete prefix",
    )
    for dest, arm in zip(names[:22], order[:22], strict=True):
        require((out / (dest + ".log")).read_text().strip() == DIAGNOSTIC, dest)
        validate(json.loads((out / (dest + ".json")).read_text()), arm, meta)
    print("22 prior records verified", flush=True)
    for stem, arm in zip(names[22:], order[22:], strict=True):
        dest = out / (stem + ".json")
        paths = [str(ROOT)] if arm == "stock" else [str(ROOT), str(wheel)]
        print(datetime.now(timezone.utc).isoformat(), dest.name, "started", flush=True)
        cmd = [sys.executable, "-B", str(WORKER), str(notebook), str(dest), arm]
        proc = subprocess.run(
            cmd,
            env=dict(os.environ, PYTHONPATH=os.pathsep.join(paths)),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        dest.with_suffix(".log").write_bytes(proc.stdout)
        proc.check_returncode()
        require(proc.stdout.decode().strip() == DIAGNOSTIC, "unexpected console output")
        row = json.loads(dest.read_text())
        validate(row, arm, meta)
        print(dest.name, row["total_ns"] / 1e9, "s, verified", flush=True)


if __name__ == "__main__":
    finish(Path(sys.argv[1]))
