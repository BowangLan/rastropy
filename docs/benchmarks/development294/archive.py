"""Pin and unpack the H.E.S.S. DL3 DR1 public test archive for software checks."""

import hashlib
import re
import subprocess
import tarfile
from pathlib import Path

URL = "https://www.mpi-hd.mpg.de/hfm/HESS/pages/dl3-dr1/hess_dl3_dr1.tar"
SOURCE = "cb0439101300d072e084c255225a863c8dafe1fbf76814ab6188f9b112d7f354"


def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def acquire(folder):
    folder = Path(folder)
    folder.mkdir(exist_ok=True, parents=True)
    raw = folder / "hess.tar"
    if not raw.exists():
        subprocess.run(
            [
                "curl",
                "--proto",
                "=https",
                "-fsSL",
                "--retry",
                "3",
                "--max-filesize",
                "75000000",
                "--max-time",
                "180",
                "-o",
                str(raw),
                URL,
            ],
            check=True,
        )
    if digest(raw) != SOURCE:
        raise ValueError("H.E.S.S. DL3 DR1 checksum mismatch")
    # The distribution includes an absolute root entry. Read only ordinary
    # white-listed members by name, retaining its complete terms of use.
    with tarfile.open(raw, "r:") as archive:
        files = sorted(
            m.name
            for m in archive
            if m.isfile() and re.fullmatch(r"data/hess_dl3_dr1_obs_id_[0-9]{6}\.fits\.gz", m.name)
        )
        if len(files) != 105 or len(set(files)) != 105:
            raise ValueError("expected the complete archive of 105 observations")
        for item in ["README.txt", *files]:
            dest = folder / Path(item).name
            data = archive.extractfile(item).read()
            if dest.exists():
                if dest.read_bytes() != data:
                    raise ValueError(f"changed {item}")
            else:
                with dest.open("xb") as fp:
                    fp.write(data)
    return [folder / Path(path).name for path in files]
