"""Read pinned public notebook blobs without checking them out or running their code."""

import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
REVISIONS = HERE / "revisions.txt"
FILE = HERE / "notebooks.jsonl"
SOURCES = {
    "astropy-learn": "Learn Astropy",
    "spacetelescope/hst_notebooks": "HST",
    "spacetelescope/jwst-pipeline-notebooks": "JWST",
    "desihub/tutorials": "DESI",
    "lightkurve/lightkurve": "Lightkurve",
    "radio-astro-tools/tutorials": "Radio",
    "spacetelescope/mast_notebooks": "MAST",
}
GROUPS = tuple(SOURCES.values())


def collection(repo):
    return SOURCES["astropy-learn" if repo.startswith("astropy-learn/tutorial--") else repo]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def encoded(record):
    return json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def pins():
    repositories = {}
    for line in REVISIONS.read_text().splitlines():
        repo, rev, date, count = line.split()
        require(re.fullmatch(r"[\w-]+/[\w-]+", repo) and repo not in repositories, "repository")
        collection(repo)
        require(re.fullmatch("[0-9a-f]{40}", rev), "revision")
        require(re.fullmatch(r"\d{4}-\d{2}-\d{2}", date), "commit date")
        repositories[repo] = rev, int(count)
    return repositories


def git(folder, *args, payload=b""):
    env = dict(
        os.environ,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_NO_LAZY_FETCH="1",
        GIT_TERMINAL_PROMPT="0",
    )
    return subprocess.run(
        [
            "git",
            "-C",
            str(folder),
            "-c",
            "credential.helper=",
            "-c",
            "http.version=HTTP/1.1",
            *args,
        ],
        input=payload,
        stdout=subprocess.PIPE,
        env=env,
        check=True,
        timeout=180,
    ).stdout


def read_tree(root, repo, rev, count, online):
    folder = root / (repo.replace("/", "_") + ".git")
    url = f"https://github.com/{repo}.git"
    if online:
        folder.mkdir(parents=True, exist_ok=True)
        if not (folder / "HEAD").exists():
            git(folder, "init", "--bare", "-q")
            git(folder, "remote", "add", "origin", url)
            git(folder, "config", "remote.origin.promisor", "true")
            git(folder, "config", "remote.origin.partialclonefilter", "blob:none")
        require(git(folder, "remote", "get-url", "origin").decode().strip() == url, "origin")
        git(
            folder,
            "fetch",
            "--no-tags",
            "--quiet",
            "--depth=1",
            "--filter=blob:none",
            "origin",
            rev,
        )
    tree = git(folder, "ls-tree", "-r", "-z", rev)
    listing = []
    for entry in tree.split(b"\0"):
        if not entry.lower().endswith(b".ipynb"):
            continue
        meta, name = entry.split(b"\t", 1)
        mode, kind, oid = meta.split()
        require(mode in (b"100644", b"100755") and kind == b"blob", "regular file")
        listing.append((name.decode(), oid))
    require(len(listing) == count, f"notebook count for {repo}")
    requested = b"".join(oid + b"\n" for _, oid in listing)
    if online:
        git(
            folder,
            "fetch",
            "-q",
            "--no-tags",
            "--no-write-fetch-head",
            "--stdin",
            "origin",
            payload=requested,
        )
    batch = git(folder, "cat-file", "--batch", payload=requested)
    pos = 0
    for file, oid in listing:
        end = batch.index(b"\n", pos)
        actual, kind, size = batch[pos:end].split()
        require(actual == oid and kind == b"blob", "object identity")
        raw = batch[end + 1 : end + 1 + int(size)]
        require(hashlib.sha1(b"blob " + size + b"\0" + raw).hexdigest().encode() == oid, "blob")
        pos = end + 2 + len(raw)
        yield file, oid.decode(), raw
    require(pos == len(batch), "unexpected extra objects")


def inventory(folder, online=False):
    from docs.benchmarks.development368.scan import inspect_source

    for repo, (rev, count) in pins().items():
        for path, oid, raw in read_tree(folder, repo, rev, count, online):
            row = dict(repo=repo, path=path, blob=oid, bytes=len(raw))
            if (
                path.startswith(("archive/", "contributing/"))
                or ".ipynb_checkpoints" in Path(path).parts
            ):
                row["exclude"] = "archived" if path.startswith("archive/") else "template"
            else:
                row.update(inspect_source(json.loads(raw)))
            yield row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="local bare repository cache")
    parser.add_argument(
        "--fetch", action="store_true", help="fetch pinned public blobs from GitHub"
    )
    parser.add_argument(
        "--write", action="store_true", help="replace the offline observation table"
    )
    args = parser.parse_args()
    rows = list(inventory(args.directory, args.fetch))
    report = b"".join(encoded(r) + b"\n" for r in rows)
    if args.write:
        FILE.write_bytes(report)
    else:
        require(FILE.read_bytes() == report, "observations changed")
    print(
        len(rows),
        "notebook files,",
        sum(r["bytes"] for r in rows),
        "bytes,",
        hashlib.sha256(report).hexdigest(),
    )
