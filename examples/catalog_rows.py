"""Create a redshift-ordered FITS table using only Astropy and Python."""

import sys
from operator import itemgetter

from astropy.table import Table


def export(path):
    # The three representations have the same values and field order.
    records = [
        {"object_id": i, "redshift": (i * 37 % 501) / 100.0, "mag": 17.0 + i % 12 / 4}
        for i in range(10_000)
    ]
    source = Table(rows=records)
    selected = sorted(source, key=itemgetter("redshift"))
    table = Table(rows=selected)
    tuples = [tuple(row.values()) for row in sorted(records, key=itemgetter("redshift"))]
    check = Table(rows=tuples, names=source.colnames)
    if table.as_array().tobytes() != check.as_array().tobytes():
        raise ValueError("The record forms disagree")
    table.write(path, format="fits")


if __name__ == "__main__":
    export(sys.argv[1])
