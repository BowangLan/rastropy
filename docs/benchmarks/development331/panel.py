"""Write the self-contained comparison from the archived wall clocks."""

import json
from pathlib import Path

from analysis import series

PAGE = Path(__file__).with_name("template.html").read_text().rstrip()

if __name__ == "__main__":
    records = {row["tier"]: row for row in series()}
    print(PAGE.replace("RECORDS", json.dumps(records, allow_nan=False, sort_keys=True)))
