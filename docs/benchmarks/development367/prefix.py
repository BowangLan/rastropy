"""Take the first 16,384 records of the fixed DR12 file without rewriting its fields."""

import argparse
import hashlib
from pathlib import Path

ROWS = 16384
WIDTH = 212
START = 17280
HEADER = 8640


def subset(source, destination):
    with source.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != (
            "199776ca1f3778deb87d0c7d3ac65ce816ce9dc5836c31d9becbfe81b4f46a84"
        ):
            raise ValueError("use the unmodified DR12 superset")
        stream.seek(0)
        header = stream.read(START)
        records = stream.read(ROWS * WIDTH)
    table = header[HEADER:]
    card = b"NAXIS2  = " + b"546856".rjust(20)
    if table.count(card) != 1 or b"CHECKSUM" in table or b"DATASUM" in table:
        raise ValueError("unexpected DR12 header")
    table = table.replace(card, b"NAXIS2  = " + str(ROWS).encode().rjust(20))
    with destination.open("xb") as result:
        result.write(header[:HEADER] + table)
        result.write(records)
        result.write(bytes(-len(records) % 2880))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    subset(args.source, args.destination)
